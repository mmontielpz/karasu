"""Mascot state definitions and how each one looks. What selects a state lives in the UI.

The raven itself never changes; a state adds an indicator, a text symbol and a caption, so it
never depends on color. States are still images: no animation, progress or measure of
activity. Indicators follow the branding reference where it defines one.
"""

from dataclasses import dataclass
from enum import StrEnum
from types import MappingProxyType

from karusu.design.sprites import (
    EMPTY,
    LEGEND,
    MONOCHROME_GAPS,
    RAVEN,
    Grid,
    SpriteSize,
)

BADGE_MARK = "x"
BADGE_GAP = 1
_NO_BADGE = (".........",) * 8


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
    color: str  # Palette token of the indicator.
    badge: Grid  # 9 by 8 pixels, placed to the right of the raven.


STATE_STYLES = MappingProxyType(
    {
        MascotState.IDLE: StateStyle(
            meaning="Nothing is running and no decision is pending.",
            symbol="·",
            ascii_symbol=".",
            color="text-muted",
            badge=_NO_BADGE,
        ),
        MascotState.THINKING: StateStyle(
            meaning="A live run is waiting for, or receiving, model output.",
            symbol="…",
            ascii_symbol="~",
            color="text",
            badge=(
                ".........",
                ".........",
                "xx.xx.xx.",
                "xx.xx.xx.",
                ".........",
                ".........",
                ".........",
                ".........",
            ),
        ),
        MascotState.WORKING: StateStyle(
            meaning="The latest activity of a live run is a tool use.",
            symbol="</>",
            ascii_symbol="</>",
            color="accent",
            badge=(
                ".........",
                ".....x...",
                ".x...x.x.",
                "x...x...x",
                "x...x...x",
                ".x.x...x.",
                "...x.....",
                ".........",
            ),
        ),
        MascotState.WAITING: StateStyle(
            meaning="A human decision is required: plan approval or acceptance.",
            symbol="?",
            ascii_symbol="?",
            color="warning",
            badge=(
                "..xxxxx..",
                ".xx...xx.",
                "......xx.",
                ".....xx..",
                "....xx...",
                ".........",
                "....xx...",
                "....xx...",
            ),
        ),
        MascotState.COMPLETED: StateStyle(
            meaning="The run finished, or the mission was accepted. The caption says which.",
            symbol="✓",
            ascii_symbol="+",
            color="success",
            badge=(
                "xxxxxxxxx",
                "x.......x",
                "x.....x.x",
                "x....x..x",
                "x.x.x...x",
                "x..x....x",
                "x.......x",
                "xxxxxxxxx",
            ),
        ),
        MascotState.ERROR: StateStyle(
            meaning="A run failed, timed out or was left unfinished.",
            symbol="!",
            ascii_symbol="!",
            color="error",
            badge=(
                "....x....",
                "...x.x...",
                "...x.x...",
                "..x.x.x..",
                "..x.x.x..",
                ".x.....x.",
                ".x..x..x.",
                "xxxxxxxxx",
            ),
        ),
    }
)

# A pixel is the name of a color token, or None where the terminal shows through.
Pixels = tuple[tuple[str | None, ...], ...]


def compose(
    state: MascotState,
    *,
    size: SpriteSize = SpriteSize.STANDARD,
    badge: bool = True,
    silhouette: bool = False,
) -> Pixels:
    """The raven as color tokens, optionally with the state's indicator beside it.

    A silhouette leaves outline and stripe unlit so the shape reads in a single color.
    """
    style = STATE_STYLES[state]
    unlit = MONOCHROME_GAPS if silhouette else {EMPTY}
    rows = []
    for index, line in enumerate(RAVEN[size]):
        row = [None if char in unlit else LEGEND[char] for char in line]
        if badge:
            mark = style.badge[index] if index < len(style.badge) else _NO_BADGE[0]
            row += [None] * BADGE_GAP
            row += [style.color if char == BADGE_MARK else None for char in mark]
        rows.append(tuple(row))
    return tuple(rows)
