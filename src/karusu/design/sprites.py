"""Pixel grids of the KARUSU raven, from which every generated mascot asset is built.

The visual authority is the owner's branding reference, `assets/canonical/reference/`. These
grids are an adaptation of its idle raven (see docs/product/ASSET_PROVENANCE.md), approved by
the owner: change them only with new approval. One character is one pixel; `LEGEND` maps it to
a color token.
"""

from enum import StrEnum
from types import MappingProxyType

EMPTY = "."
EYE = "E"
LEGEND = MappingProxyType(
    {
        "K": "raven-ink",  # The dark patch around the eye.
        "S": "raven-ink",  # Shadow under the wing; stays part of a silhouette.
        "D": "raven-plumage",
        "M": "raven-feather",  # Lit feather edges.
        "L": "raven-steel",  # Crest, wing rim, beak and feet.
        "B": "raven-glint",  # Highlight on the beak and feet.
        "R": "accent",  # Rose wing stripe.
        "P": "raven-rose-shadow",
        EYE: "accent",
    }
)
# Pixels left unlit when there is no color: the eye stays lit inside its dark patch, and the
# wing stripe reads as a cut through the body.
MONOCHROME_GAPS = frozenset({EMPTY, "K", "R", "P"})

Grid = tuple[str, ...]


class SpriteSize(StrEnum):
    LARGE = "large"  # 24 by 22 pixels: 11 terminal rows. Closest to the reference.
    STANDARD = "standard"  # 16 by 16 pixels, the size named by the reference.
    COMPACT = "compact"  # 12 by 8 pixels: the head, after the reference icon.


RAVEN: MappingProxyType[SpriteSize, Grid] = MappingProxyType(
    {
        SpriteSize.LARGE: (
            "............LLLLL.......",
            "..........LLLMMMMLL.....",
            "........LLLMMDDDDMML....",
            ".........MMDDDDDDDDML...",
            "........LLDDDDKKKDDDL...",
            ".......LLMDDDKKKKKKDL...",
            "......LLMDDDKKKEKKKKLB..",
            "........DDDDKKKKKKLLLBB.",
            ".........DDDDDKKKLLLLLBB",
            "........MLLLLDDDKMMMMLLB",
            "......MMLDDDDMDDDDKK....",
            ".....MMMDDDDDDMDDDDL....",
            "....MMDDDDDDRDMDDDDL....",
            "...MMDDDDDRRRSMDDDDL....",
            "..MMDDDDRRRPSSDDDDDL....",
            "..MDDDRRRPSSSDDDDDD.....",
            "...DRRRPSSSSDDDDDD......",
            "..RRPPSSSSDDDDDD........",
            "LLLSSSS..SDDDDDS........",
            ".........MM...MM........",
            ".........ML...ML........",
            "........LLLB..LLLB......",
        ),
        SpriteSize.STANDARD: (
            "........LLLL....",
            "......LLMMMML...",
            ".....LLMDDDDDL..",
            "....LLMDKKKDDL..",
            "...LLDDKKEKKLB..",
            ".....DDKKKKLLLBB",
            "......DDDDKMMLLB",
            "....MLLLDDDKK...",
            "...MDDDDMDDDL...",
            "..MDDDDRMDDDL...",
            ".MDDDRRRSDDDL...",
            ".MDRRRSSDDDD....",
            "LRRSSSDDDDD.....",
            "L.....SDDDS.....",
            "......M...M.....",
            ".....LLB..LLB...",
        ),
        SpriteSize.COMPACT: (
            "....LLLL....",
            "..LLMMMML...",
            "..LDDKKKDL..",
            ".LLDKKEKDL..",
            ".LDDKKKKLLB.",
            "..DDDDKKLLLB",
            ".DRRRDDDKK..",
            "LDDDDDDD....",
        ),
    }
)
