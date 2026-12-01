"""Deterministic, self-contained SVG: mascot states, marks and preview sheets.

Nothing is loaded from outside the file. The canonical wordmark and README header are the
owner's raster artwork and are not generated here. Sheet captions name JetBrains Mono and
fall back to the viewer's monospace font.
"""

from xml.sax.saxutils import escape

from karusu.design.mascot import STATE_STYLES, MascotState, Pixels, compose
from karusu.design.sprites import SpriteSize
from karusu.design.tokens import ART_COLORS, BRAND_FONT, COLORS, NAME, PIXEL_COLORS, contrast

_FONT = ", ".join(f"'{name}'" if " " in name else name for name in BRAND_FONT)


def _rect(x: int, y: int, width: int, height: int, token: str) -> str:
    return f'<rect x="{x}" y="{y}" width="{width}" height="{height}" fill="{PIXEL_COLORS[token]}"/>'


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


def _text(value: str, x: int, y: int, size: int, token: str, *, bold: bool = False) -> str:
    # Monospace glyphs advance 0.6 em; the fixed length keeps layout stable across fonts.
    length = len(value) * (size * 6 // 10)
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


def mascot(state: MascotState, size: SpriteSize) -> str:
    """One state on a transparent background, indicator included."""
    pixels = compose(state, size=size)
    scale = 8
    return _document(
        len(pixels[0]) * scale,
        len(pixels) * scale,
        f"{NAME} raven, {size}, {state}",
        [_pixels(pixels, 0, 0, scale)],
        backed=False,
    )


def mark(size: SpriteSize) -> str:
    """The raven alone, centered on a square of the brand background."""
    pixels = compose(MascotState.IDLE, size=size, badge=False)
    scale = 8
    width, height = len(pixels[0]) * scale, len(pixels) * scale
    side = max(width, height) + 4 * scale
    art = _pixels(pixels, (side - width) // 2, (side - height) // 2, scale)
    return _document(side, side, f"{NAME} mark, {size}", [art])


def mascot_sheet() -> str:
    """Every state at every size, for visual review."""
    column, scale = 304, 8
    body, top = [], 0
    for size in SpriteSize:
        rows = len(compose(MascotState.IDLE, size=size))
        body.append(_text(str(size), 24, top + 32, 18, "text", bold=True))
        for position, state in enumerate(MascotState):
            x = 24 + position * column
            style = STATE_STYLES[state]
            body.append(_rect(x - 8, top + 44, column - 16, rows * scale + 48, "surface"))
            body.append(_pixels(compose(state, size=size), x + 4, top + 56, scale))
            label = f"{style.symbol} {state}"
            body.append(_text(label, x + 4, top + rows * scale + 80, 14, style.color))
        top += rows * scale + 108
    return _document(24 + len(MascotState) * column, top, f"{NAME} mascot states", body)


def palette_sheet() -> str:
    body = [_text("Obsidian Rose", 24, 40, 20, "text", bold=True)]
    y = 60
    for title, palette in (("", COLORS), ("Raven artwork only", ART_COLORS)):
        if title:
            body.append(_text(title, 24, y + 28, 20, "text", bold=True))
            y += 48
        for token, value in palette.items():
            ratio = contrast(value, COLORS["background"])
            body += [
                _rect(24, y, 96, 36, "border"),
                _rect(26, y + 2, 92, 32, token),
                _text(token, 144, y + 23, 16, "text"),
                _text(value, 352, y + 23, 16, "text-muted"),
                _text(f"{ratio:5.2f}:1 on background", 464, y + 23, 16, "text-muted"),
            ]
            y += 48
    return _document(720, y + 12, "Obsidian Rose palette", body)
