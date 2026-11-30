"""Obsidian Rose as a Textual theme.

Textual derives further shades from these. Style with the named variables, such as
`$background`, `$panel`, `$text-muted` and `$accent`, and never with literal colors.
"""

from textual.theme import Theme

from karusu.design import COLORS

THEME_NAME = "obsidian-rose"

# Textual variable name to palette token.
_BASE = {
    "primary": "accent",
    "secondary": "text-muted",
    "accent": "accent",
    "foreground": "text",
    "background": "background",
    "surface": "surface",
    "panel": "elevated",
    "success": "success",
    "warning": "warning",
    "error": "error",
}

OBSIDIAN_ROSE = Theme(
    name=THEME_NAME,
    dark=True,
    **{name: COLORS[token] for name, token in _BASE.items()},
    text_alpha=1.0,
    variables={
        # Textual's color conversion can shift a value by one step; state them exactly.
        **{name: COLORS[token] for name, token in _BASE.items()},
        # Focus is rose; everything at rest stays quiet.
        "border": COLORS["accent"],
        "border-blurred": COLORS["border"],
        "foreground-muted": COLORS["text-muted"],
        "text-muted": COLORS["text-muted"],
        "block-cursor-background": COLORS["accent"],
        "block-cursor-foreground": COLORS["background"],
        "button-color-foreground": COLORS["background"],
        "footer-background": COLORS["surface"],
        "footer-foreground": COLORS["text-muted"],
        "footer-key-foreground": COLORS["accent"],
        "scrollbar": COLORS["border"],
        "scrollbar-hover": COLORS["text-muted"],
        "scrollbar-active": COLORS["accent"],
        "scrollbar-background": COLORS["background"],
    },
)
