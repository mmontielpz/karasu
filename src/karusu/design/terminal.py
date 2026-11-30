"""Draw the mascot with terminal characters, degrading with the terminal's abilities.

Two pixels share one cell as half blocks. Without color the silhouette is drawn alone, without
Unicode ASCII is used, and when there is not room for art only the caption remains.
"""

import codecs
from collections.abc import Mapping
from dataclasses import dataclass
from enum import StrEnum
from functools import cache

from karusu.design.mascot import STATE_STYLES, MascotState, Pixels, compose
from karusu.design.sprites import DEFAULT_CANDIDATE
from karusu.design.tokens import COLORS, rgb


class ColorDepth(StrEnum):
    TRUECOLOR = "truecolor"
    INDEXED = "256"
    NONE = "none"


@dataclass(frozen=True)
class Cell:
    char: str
    fg: str | None = None  # Palette tokens; None keeps the terminal's own color.
    bg: str | None = None


Line = tuple[Cell, ...]

_UNICODE = {(True, True): "█", (True, False): "▀", (False, True): "▄", (False, False): " "}
_ASCII = {(True, True): "#", (True, False): '"', (False, True): "_", (False, False): " "}
_REQUIRED = "▀▄█·…\u203a✓"  # Every non-ASCII character this module may emit.


def half_blocks(pixels: Pixels, *, color: bool = True, unicode: bool = True) -> tuple[Line, ...]:
    """Pair pixel rows into cells. Without color or Unicode, only the silhouette is kept."""
    if len(pixels) % 2:
        pixels = (*pixels, (None,) * len(pixels[0]))
    lines = []
    for top_row, bottom_row in zip(pixels[::2], pixels[1::2], strict=True):
        cells = []
        for top, bottom in zip(top_row, bottom_row, strict=True):
            if color and unicode:
                cells.append(_colored(top, bottom))
            else:
                lit = (top is not None, bottom is not None)
                cells.append(Cell((_UNICODE if unicode else _ASCII)[lit]))
        lines.append(tuple(cells))
    return tuple(lines)


def _colored(top: str | None, bottom: str | None) -> Cell:
    if top is None and bottom is None:
        return Cell(" ")
    if top is None:
        return Cell("▄", fg=bottom)
    if bottom is None:
        return Cell("▀", fg=top)
    if top == bottom:
        return Cell("█", fg=top)
    return Cell("▀", fg=top, bg=bottom)


def _text(value: str, width: int, *, unicode: bool, fg: str | None) -> Line:
    value = "".join(char for char in value if char.isprintable())
    if not unicode:
        value = value.encode("ascii", "replace").decode()
    if len(value) > width:
        marker = "…" if unicode else "~"
        value = value[: width - 1] + marker
    return tuple(Cell(char, fg=fg) for char in value)


def render_mascot(
    state: MascotState,
    caption: str,
    *,
    width: int,
    height: int,
    depth: ColorDepth = ColorDepth.TRUECOLOR,
    unicode: bool = True,
    candidate: str = DEFAULT_CANDIDATE,
) -> tuple[Line, ...]:
    """The largest layout that fits: full art, compact art, or the caption line alone.

    Captions are plain single-width text. No line is wider than `width`.
    """
    if width < 1 or height < 1:
        return ()
    style = STATE_STYLES[state]
    color = depth != ColorDepth.NONE
    symbol = style.symbol if unicode else style.ascii_symbol
    label = _text(
        f"{symbol} {' '.join(caption.split())}",
        width,
        unicode=unicode,
        fg=style.color if color else None,
    )
    for compact in (False, True):
        pixels = compose(
            state, candidate=candidate, compact=compact, silhouette=not (color and unicode)
        )
        rows = (len(pixels) + 1) // 2
        if len(pixels[0]) > width or rows + 1 > height:
            continue
        return (*half_blocks(pixels, color=color, unicode=unicode), label)
    return (label,)


@cache
def _indexed(color: str) -> int:
    """Nearest entry of the xterm 256-color cube or gray ramp."""
    levels = (0, 95, 135, 175, 215, 255)
    entries = {
        16 + 36 * r + 6 * g + b: (levels[r], levels[g], levels[b])
        for r in range(6)
        for g in range(6)
        for b in range(6)
    }
    entries.update({232 + step: (8 + 10 * step,) * 3 for step in range(24)})
    target = rgb(color)
    return min(
        entries, key=lambda i: sum((a - b) ** 2 for a, b in zip(entries[i], target, strict=True))
    )


def _sgr(cell: Cell, depth: ColorDepth) -> str:
    codes = []
    for layer, token in ((38, cell.fg), (48, cell.bg)):
        if token is None or depth == ColorDepth.NONE:
            continue
        if depth == ColorDepth.TRUECOLOR:
            codes.append(f"{layer};2;{';'.join(map(str, rgb(COLORS[token])))}")
        else:
            codes.append(f"{layer};5;{_indexed(COLORS[token])}")
    return f"\x1b[{';'.join(codes)}m" if codes else ""


def to_ansi(lines: tuple[Line, ...], depth: ColorDepth) -> str:
    """Encode cells for direct printing. With no color the result holds no escape codes."""
    output = []
    for line in lines:
        parts, active = [], ""
        for cell in line:
            sgr = _sgr(cell, depth)
            if sgr != active:
                parts.append(("\x1b[0m" if active else "") + sgr)
                active = sgr
            parts.append(cell.char)
        output.append("".join(parts) + ("\x1b[0m" if active else ""))
    return "\n".join(output)


def detect(environment: Mapping[str, str], encoding: str) -> tuple[ColorDepth, bool]:
    """What a terminal can show, judged from its environment and output encoding."""
    term = environment.get("TERM", "")
    try:
        _REQUIRED.encode(codecs.lookup(encoding).name)
        unicode = term != "dumb"
    except (LookupError, UnicodeError):
        unicode = False
    if environment.get("NO_COLOR") or term == "dumb":  # An empty NO_COLOR is ignored.
        return ColorDepth.NONE, unicode
    if environment.get("COLORTERM", "").lower() in ("truecolor", "24bit"):
        return ColorDepth.TRUECOLOR, unicode
    if "256color" in term:
        return ColorDepth.INDEXED, unicode
    return ColorDepth.NONE, unicode  # Sixteen colors cannot carry this palette faithfully.
