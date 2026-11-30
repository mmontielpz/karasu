"""Visual identity: tokens, sprites, mascot states, terminal and SVG rendering.

Standard library only, with no knowledge of application state or any UI toolkit.
"""

from karusu.design.mascot import STATE_STYLES, MascotState, StateStyle, compose
from karusu.design.sprites import DEFAULT_CANDIDATE, SPRITES, Sprite
from karusu.design.terminal import (
    Cell,
    ColorDepth,
    detect,
    half_blocks,
    render_mascot,
    to_ansi,
)
from karusu.design.tokens import (
    BRAND_FONT,
    COLORS,
    INTERFACE_FONT,
    MIN_TEXT_CONTRAST,
    NAME,
    SURFACES,
    TAGLINE,
    TEXT_ON,
    contrast,
)

__all__ = [
    "BRAND_FONT",
    "COLORS",
    "DEFAULT_CANDIDATE",
    "INTERFACE_FONT",
    "MIN_TEXT_CONTRAST",
    "NAME",
    "SPRITES",
    "STATE_STYLES",
    "SURFACES",
    "TAGLINE",
    "TEXT_ON",
    "Cell",
    "ColorDepth",
    "MascotState",
    "Sprite",
    "StateStyle",
    "compose",
    "contrast",
    "detect",
    "half_blocks",
    "render_mascot",
    "to_ansi",
]
