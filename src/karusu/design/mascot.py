"""Mascot state definitions and how each one looks. What selects a state lives in the UI.

A state is shown by a badge shape, a text symbol and a caption, so it never depends on color.
States are still images: there is no animation, progress or measure of activity.
"""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

from karusu.design.sprites import (
    DEFAULT_CANDIDATE,
    EMPTY,
    EYE,
    LEGEND,
    MONOCHROME_GAPS,
    SPRITES,
    Grid,
)

BADGE_MARK = "x"
BADGE_GAP = 1


class MascotState(StrEnum):
    IDLE = "idle"
    THINKING = "thinking"
    WORKING = "working"
    WAITING = "waiting"
    COMPLETED = "completed"
    ERROR = "error"


@dataclass(frozen=True)
class StateStyle:
    meaning: str
    symbol: str  # Unicode, beside the caption.
    ascii_symbol: str
    color: str  # Palette token of the badge.
    badge: Grid  # 5 by 6 pixels, placed to the right of the sprite.
    eye: str = "accent"  # Palette token of the eyes.


STATE_STYLES = MappingProxyType(
    {
        MascotState.IDLE: StateStyle(
            meaning="Nothing is running and no decision is pending.",
            symbol="·",
            ascii_symbol=".",
            color="text-muted",
            badge=(".....",) * 6,
        ),
        MascotState.THINKING: StateStyle(
            meaning="A live run is waiting for, or receiving, model output.",
            symbol="…",
            ascii_symbol="~",
            color="text-muted",
            badge=(".....", ".....", "x.x.x", "x.x.x", ".....", "....."),
        ),
        MascotState.WORKING: StateStyle(
            meaning="The latest activity of a live run is a tool use.",
            symbol="\u203a",  # Single right angle quote.
            ascii_symbol=">",
            color="accent",
            badge=("x....", ".x...", "..x..", ".x...", "x.xxx", "....."),
        ),
        MascotState.WAITING: StateStyle(
            meaning="A human decision is required: plan approval or acceptance.",
            symbol="?",
            ascii_symbol="?",
            color="warning",
            badge=(".xxx.", "x...x", "...x.", "..x..", ".....", "..x.."),
        ),
        MascotState.COMPLETED: StateStyle(
            meaning="The run finished, or the mission was accepted. The caption says which.",
            symbol="✓",
            ascii_symbol="+",
            color="success",
            badge=(".....", "....x", "...x.", "x.x..", ".x...", "....."),
        ),
        MascotState.ERROR: StateStyle(
            meaning="A run failed, timed out or was left unfinished.",
            symbol="!",
            ascii_symbol="!",
            color="error",
            badge=("..x..", "..x..", "..x..", "..x..", ".....", "..x.."),
            eye="error",
        ),
    }
)

# A pixel is the name of a palette token, or None where the terminal shows through.
Pixels = tuple[tuple[str | None, ...], ...]


def compose(
    state: MascotState,
    *,
    candidate: str = DEFAULT_CANDIDATE,
    compact: bool = False,
    badge: bool = True,
    silhouette: bool = False,
) -> Pixels:
    """The sprite as palette tokens, with the state's eyes and, optionally, its badge.

    A silhouette leaves shading and eyes unlit so the shape reads in a single color.
    """
    sprite = SPRITES[candidate]
    grid = sprite.compact if compact else sprite.full
    style = STATE_STYLES[state]
    unlit = MONOCHROME_GAPS if silhouette else {EMPTY}
    rows = []
    for index, line in enumerate(grid):
        row = [
            None if char in unlit else style.eye if char == EYE else LEGEND[char] for char in line
        ]
        if badge:
            mark = style.badge[index] if index < len(style.badge) else EMPTY * len(style.badge[0])
            row += [None] * BADGE_GAP
            row += [style.color if char == BADGE_MARK else None for char in mark]
        rows.append(tuple(row))
    return tuple(rows)
