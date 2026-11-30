"""Canonical pixel grids for the KARUSU raven. Every mascot asset is generated from these.

Original artwork drawn for KARUSU (see docs/product/DESIGN_SYSTEM.md). One character is one
pixel; `LEGEND` maps it to a palette token. Both candidates await owner visual acceptance.
"""

from dataclasses import dataclass
from types import MappingProxyType

EMPTY = "."
EYE = "e"
LEGEND = MappingProxyType(
    {
        "b": "border",  # Plumage.
        "s": "elevated",  # Folded feathers and shadow.
        "r": "text-muted",  # Rim light, beak and feet.
        EYE: "accent",
    }
)
# Pixels left unlit when there is no color, so eyes and feather lines remain visible.
MONOCHROME_GAPS = frozenset({EMPTY, "s", EYE})

Grid = tuple[str, ...]


@dataclass(frozen=True)
class Sprite:
    candidate: str
    title: str
    full: Grid  # 16 by 16 pixels: 16 columns by 8 terminal rows.
    compact: Grid  # 10 by 8 pixels: 10 columns by 4 terminal rows.


PERCH = Sprite(
    candidate="perch",
    title="Perch: side profile on a branch",
    full=(
        "................",
        ".....rrrr.......",
        "....rbbbbr......",
        "...rbbebbbr.....",
        ".rrrbbbbbbb.....",
        "rrrsbbbbbbbr....",
        "....bbbbbbbbr...",
        "....bbbssssbbr..",
        "....bbbbsssssr..",
        "....bbbbbssssbb.",
        ".....bbbbbssbbb.",
        "......bbbbbbsbbb",
        ".......bbbb..sbb",
        ".......r..r..sbb",
        "......rr.rr...sb",
        "..bbbbbbbbbbbb..",
    ),
    compact=(
        "..rrr.....",
        ".rbebr....",
        "rrbbbbr...",
        "...bbbbr..",
        "...bbssbr.",
        "....bbssbb",
        ".....bbbsb",
        "....rr.r..",
    ),
)

CREST = Sprite(
    candidate="crest",
    title="Crest: front-facing head and shoulders",
    full=(
        "................",
        "......rrrr......",
        "....rrbbbbrr....",
        "...rbbbbbbbbr...",
        "..rbssbbbbssbr..",
        "..rbeebbbbeebr..",
        "..rbbbrrrrbbbr..",
        "..bbbbrrrrbbbb..",
        "..bbbbsrrsbbbb..",
        "...bbbsrrsbbb...",
        "...sbbbssbbbs...",
        "..bbsbbbbbbsbb..",
        ".bbbbsbbbbsbbbb.",
        "bbsbbbsbbsbbbsbb",
        "bbbsbbbssbbbsbbb",
        "................",
    ),
    compact=(
        "..rrrrrr..",
        ".rbbbbbbr.",
        ".bebbbbeb.",
        ".bbrrrrbb.",
        "..bsrrsb..",
        "..bbssbb..",
        ".bbsbbsbb.",
        "bbsbbbbsbb",
    ),
)

SPRITES = MappingProxyType({sprite.candidate: sprite for sprite in (PERCH, CREST)})
DEFAULT_CANDIDATE = PERCH.candidate
