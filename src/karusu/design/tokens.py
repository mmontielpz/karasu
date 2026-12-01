"""Obsidian Rose: the only place KARUSU defines a color or a typeface."""

from types import MappingProxyType

NAME = "KARUSU"
TAGLINE = "Your Agentic Development Workspace."

COLORS = MappingProxyType(
    {
        "background": "#0A0E14",
        "surface": "#111827",
        "elevated": "#1F2937",
        "border": "#334155",
        "text-muted": "#94A3B8",
        "text": "#E6EDF3",
        "accent": "#FF4D9A",
        "success": "#10B981",
        "warning": "#F59E0B",
        "error": "#EF4444",
    }
)

# Artwork only: the raven's plumage, taken from the branding package's candidate grid. Never
# use these for text or interface elements. Its rose is the interface `accent`.
ART_COLORS = MappingProxyType(
    {
        "raven-ink": "#151421",
        "raven-plumage": "#282638",
        "raven-feather": "#49445F",
        "raven-steel": "#817B9D",
        "raven-glint": "#B9B5CB",
        "raven-rose-shadow": "#A52C70",
    }
)
PIXEL_COLORS = MappingProxyType({**COLORS, **ART_COLORS})  # Everything a pixel may name.

SURFACES = ("background", "surface", "elevated")
MIN_TEXT_CONTRAST = 4.5

# Foreground tokens permitted for text on each surface. Error red falls below the minimum
# on the elevated surface, so it is not listed there.
TEXT_ON = MappingProxyType(
    {
        surface: tuple(
            name
            for name in ("text", "text-muted", "accent", "success", "warning", "error")
            if (surface, name) != ("elevated", "error")
        )
        for surface in SURFACES
    }
)

# Terminals use their own monospace font; these apply to graphical surfaces only.
BRAND_FONT = ("JetBrains Mono", "ui-monospace", "monospace")
INTERFACE_FONT = ("Inter", "system-ui", "sans-serif")  # Future graphical interfaces.


def rgb(color: str) -> tuple[int, int, int]:
    return int(color[1:3], 16), int(color[3:5], 16), int(color[5:7], 16)


def _luminance(color: str) -> float:
    channels = [value / 255 for value in rgb(color)]
    red, green, blue = (
        c / 12.92 if c <= 0.04045 else ((c + 0.055) / 1.055) ** 2.4 for c in channels
    )
    return 0.2126 * red + 0.7152 * green + 0.0722 * blue


def contrast(first: str, second: str) -> float:
    """WCAG contrast ratio of two hex colors, from 1 to 21."""
    low, high = sorted((_luminance(first), _luminance(second)))
    return (high + 0.05) / (low + 0.05)
