"""Visual identity: tokens, sprites, mascot states, terminal and SVG rendering.

Standard library only, with no knowledge of application state or any UI toolkit.
"""

from karusu.design.mascot import STATE_STYLES, MascotState, StateStyle, compose
from karusu.design.sprites import RAVEN, SpriteSize
from karusu.design.terminal import (
    Cell,
    ColorDepth,
    detect,
    half_blocks,
    render_mascot,
    to_ansi,
)
from karusu.design.tokens import (
    ART_COLORS,
    BRAND_FONT,
    COLORS,
    INTERFACE_FONT,
    MIN_TEXT_CONTRAST,
    NAME,
    PIXEL_COLORS,
    SURFACES,
    TAGLINE,
    TEXT_ON,
    contrast,
)

__all__ = [
    "ART_COLORS",
    "BRAND_FONT",
    "COLORS",
    "INTERFACE_FONT",
    "MIN_TEXT_CONTRAST",
    "NAME",
    "PIXEL_COLORS",
    "RAVEN",
    "STATE_STYLES",
    "SURFACES",
    "TAGLINE",
    "TEXT_ON",
    "Cell",
    "ColorDepth",
    "MascotState",
    "SpriteSize",
    "StateStyle",
    "compose",
    "contrast",
    "detect",
    "half_blocks",
    "render_mascot",
    "to_ansi",
]
