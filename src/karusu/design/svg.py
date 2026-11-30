"""Deterministic, self-contained SVG: logos, README headers, mascot states and preview sheets.

Nothing is loaded from outside the file. Typeset text names JetBrains Mono and falls back to
the viewer's monospace font; `textLength` keeps the layout the same either way. The pixel
wordmark needs no font at all.
"""

from types import MappingProxyType
from xml.sax.saxutils import escape

from karusu.design.mascot import STATE_STYLES, MascotState, Pixels, compose
from karusu.design.sprites import SPRITES
from karusu.design.tokens import BRAND_FONT, COLORS, NAME, TAGLINE, contrast

# Original 5 by 7 pixel letters, limited to those the name needs.
PIXEL_LETTERS = MappingProxyType(
    {
        "K": ("x...x", "x..x.", "x.x..", "xx...", "x.x..", "x..x.", "x...x"),
        "A": (".xxx.", "x...x", "x...x", "xxxxx", "x...x", "x...x", "x...x"),
        "R": ("xxxx.", "x...x", "x...x", "xxxx.", "x.x..", "x..x.", "x...x"),
        "U": ("x...x", "x...x", "x...x", "x...x", "x...x", "x...x", ".xxx."),
        "S": (".xxxx", "x....", "x....", ".xxx.", "....x", "....x", "xxxx."),
    }
)
WORDMARKS = ("pixel", "type")
_FONT = ", ".join(f"'{name}'" if " " in name else name for name in BRAND_FONT)


def _rect(x: int, y: int, width: int, height: int, token: str) -> str:
    return f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="{COLORS[token]}"/>'


def _pixels(pixels: Pixels, x: int, y: int, scale: int) -> str:
    """One rectangle per horizontal run of a color."""
    rects = []
    for row, line in enumerate(pixels):
        start = 0
        for column in range(1, len(line) + 1):
            if column == len(line) or line[column] != line[start]:
                if line[start] is not None:
                    width = (column - start) * scale
                    rects.append(
                        _rect(x + start * scale, y + row * scale, width, scale, line[start])
                    )
                start = column
    return f'<g shape-rendering="crispEdges">{"".join(rects)}</g>'


def _word(x: int, y: int, scale: int, token: str = "text") -> str:
    letters = [PIXEL_LETTERS[char] for char in NAME]
    rows = tuple(
        tuple(
            token if mark == "x" else None for mark in ".".join(letter[row] for letter in letters)
        )
        for row in range(7)
    )
    return _pixels(rows, x, y, scale)


def _text(
    value: str,
    x: int,
    y: int,
    size: int,
    token: str,
    *,
    bold: bool = False,
    tracking: int = 0,
) -> str:
    # Monospace glyphs advance 0.6 em.
    length = len(value) * (size * 6 // 10 + tracking)
    weight = ' font-weight="700"' if bold else ""
    return (
        f'<text x="{x}" y="{y}" font-family="{_FONT}" font-size="{size}"{weight} '
        f'fill="{COLORS[token]}" textLength="{length}" lengthAdjust="spacing">'
        f"{escape(value)}</text>"
    )


def _document(width: int, height: int, title: str, body: list[str], *, backed: bool = True) -> str:
    background = [_rect(0, 0, width, height, "background")] if backed else []
    return "\n".join(
        [
            f'<svg xmlns="http://www.w3.org/2000/svg" width="{width}" height="{height}" '
            f'viewBox="0 0 {width} {height}" role="img">',
            f"<title>{escape(title)}</title>",
            *background,
            *body,
            "</svg>",
            "",
        ]
    )


def mascot(candidate: str, state: MascotState) -> str:
    """One state on a transparent background, badge included."""
    pixels = compose(state, candidate=candidate)
    scale = 8
    return _document(
        len(pixels[0]) * scale,
        len(pixels) * scale,
        f"{NAME} raven, {candidate}, {state}",
        [_pixels(pixels, 0, 0, scale)],
        backed=False,
    )


def mark(candidate: str) -> str:
    """The raven alone on the brand background, for avatars and icons."""
    pixels = compose(MascotState.IDLE, candidate=candidate, badge=False)
    return _document(192, 192, f"{NAME} mark", [_pixels(pixels, 16, 16, 10)])


def logo(candidate: str, wordmark: str) -> str:
    pixels = compose(MascotState.IDLE, candidate=candidate, badge=False)
    name = {
        "pixel": _word(176, 45, 10),
        "type": _text(NAME, 176, 112, 88, "text", bold=True, tracking=6),
    }[wordmark]
    return _document(552, 160, f"{NAME} logo", [_pixels(pixels, 16, 16, 8), name])


def readme_header(candidate: str, wordmark: str) -> str:
    pixels = compose(MascotState.IDLE, candidate=candidate, badge=False)
    name = {
        "pixel": _word(456, 72, 14),
        "type": _text(NAME, 456, 168, 120, "text", bold=True, tracking=10),
    }[wordmark]
    return _document(
        1280,
        320,
        f"{NAME}: {TAGLINE}",
        [
            _pixels(pixels, 168, 64, 12),
            name,
            _rect(456, 200, 64, 4, "accent"),
            _text(TAGLINE, 456, 252, 28, "text-muted"),
        ],
    )


def mascot_sheet() -> str:
    """Every candidate in every state, at both sizes, for visual review."""
    column, band = 216, 320
    body = []
    for index, sprite in enumerate(SPRITES.values()):
        top = index * band
        body.append(_text(sprite.title, 24, top + 36, 18, "text", bold=True))
        for position, state in enumerate(MascotState):
            x = 24 + position * column
            style = STATE_STYLES[state]
            body.append(_rect(x - 8, top + 56, column - 16, 248, "surface"))
            body.append(_pixels(compose(state, candidate=sprite.candidate), x + 6, top + 68, 8))
            compact = compose(state, candidate=sprite.candidate, compact=True)
            body.append(_pixels(compact, x + 36, top + 208, 8))
            body.append(_text(f"{style.symbol} {state}", x + 6, top + 292, 14, style.color))
    return _document(
        24 + len(MascotState) * column, band * len(SPRITES), f"{NAME} mascot states", body
    )


def palette_sheet() -> str:
    body = [_text("Obsidian Rose", 24, 40, 20, "text", bold=True)]
    for index, (token, value) in enumerate(COLORS.items()):
        y = 60 + index * 48
        ratio = contrast(value, COLORS["background"])
        body += [
            _rect(24, y, 96, 36, "border"),
            _rect(26, y + 2, 92, 32, token),
            _text(token, 144, y + 23, 16, "text"),
            _text(value, 312, y + 23, 16, "text-muted"),
            _text(f"{ratio:5.2f}:1 on background", 424, y + 23, 16, "text-muted"),
        ]
    return _document(680, 60 + len(COLORS) * 48 + 12, "Obsidian Rose palette", body)
