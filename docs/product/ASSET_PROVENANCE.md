# Asset Provenance

Record of where KARUSU's visual assets come from. Code reuse is tracked separately in the
[reuse manifest](../architecture/REUSE_MANIFEST.md).

## Source package

`karusu-branding-v1.zip`, supplied by the owner for mission KARUSU-007A on 2026-11-30.
SHA-256 `2c3b3ac1876e196215f751a21e831d222cfb643f79cee9da82174e346e48ae59`. All 29 files listed
in its `SHA256SUMS` verified, and it listed every file. That proves internal consistency, not
who created the content.

The package describes its two reference images as "user-supplied approved KARUSU concept
images" with original bytes retained, and states: "No license granted or publication clearance
inferred." It names no creator, tool, copyright holder or license.

### Origin of the visual references

Stated by the owner in the KARUSU-008 brief (2026-11-30): **the original visual references were
generated using ChatGPT ImageGen during owner-directed design sessions.** This covers
`reference/branding-board.png` and the dual-mode concept, and so the crops made from the board.
The package says its quad and focus wireframes were newly authored; it does not say by what.

This **establishes provenance. It is not a legal determination** of copyright, ownership,
license or distribution rights, all of which remain undetermined. Session dates, prompts and
the model version were not supplied.

### Visual acceptance

The owner approved the integrated artwork, including the adapted raven, in the KARUSU-008
brief. Approval of appearance grants no license or publication clearance.

## Imported artwork

Under [`assets/canonical/`](../../assets/canonical/), listed in its `SHA256SUMS` and checked by
tests. "Board" is `reference/branding-board.png`, the **visual authority**. Crops are given as
width×height+x+y on the board, made with ImageMagick 7.1.2 without metadata; tests confirm each
equals that region pixel for pixel.

| File | SHA-256 (start) | How it was obtained |
| --- | --- | --- |
| `reference/branding-board.png` | `b9618c7d7f31c580` | Package bytes (`references/branding-canonical.png`) |
| `reference/mascot-idle.png` | `88f0ede5085b62ae` | Crop 112×106+40+464 |
| `reference/pixel-grid.candidate.json` | `2f327a60ffd7b296` | Package bytes; candidate, superseded by the adapted grids |
| `reference/tokens.json` | `3fa8aeb52afde853` | Package bytes |
| `brand/readme-header.png` | `7b8c098dc387662a` | Package bytes (`branding/hero-dark.png`); equals 1254×363+0+0 |
| `brand/icon.png` | `f5c3d442c4e14a6c` | Package bytes; equals 116×80+24+680 |
| `brand/wordmark-horizontal.png` | `1ffd0e26cf9e68a7` | Crop 246×47+168+706 |
| `brand/logo-stacked.png` | `a7c5900261462ae3` | Crop 200×112+450+672 |
| `brand/app-icon.png` | `d6c37ab59b7fad33` | Crop 113×113+696+674 |
| `workspace/dual-mode-concept.png` | `f81673f1c8a5e5cd` | Package bytes (`references/workspace-canonical.png`) |
| `workspace/quad-mode-wireframe.png` | `62b1a25170f7093e` | Package bytes; schematic, newly authored per the package |
| `workspace/focus-mode-wireframe.png` | `e523efeacfa5c565` | Package bytes; schematic, newly authored per the package |

### Package files not imported

| File | Reason |
| --- | --- |
| `branding/logo-horizontal.png` | Truncated: the closing `>` is cut off. Re-cropped from the board |
| `branding/logo-stacked.png` | Truncated: the lower half of the wordmark is cut off. Re-cropped |
| `branding/app-icon.png` | Truncated at the right edge of its frame. Re-cropped |
| `branding/logo-horizontal.svg`, `logo-stacked.svg` | Raster wrappers of the truncated crops; not vector art |
| `mascot/thinking-reference.png`, `verified-reference.png` | Indicators cut off; the board shows them whole |
| Other `mascot/*.png`, `workspace/dual-mode.png` | Duplicate the board or the dual-mode concept |
| `tools/render_sprite.py` | Optional Pillow utility; not needed and not run |

## Adapted artwork

| ID | Asset | Source of truth | Origin | Status |
| --- | --- | --- | --- | --- |
| A-006 | Raven grids: large 24×22, standard 16×16, compact head 12×8 | `src/karusu/design/sprites.py` | Adapted from the board's idle raven and icon | Approved by the owner |
| A-007 | State indicators, 9×8 | `src/karusu/design/mascot.py` | Redrawn after the board's indicators; the waiting `?` is new | Approved by the owner |
| A-008 | Raven artwork colors | `src/karusu/design/tokens.py` | The package's candidate grid palette | Imported |
| A-009 | Marks, state SVGs, previews | `assets/brand`, `mascot`, `previews` | Generated from A-006 to A-008 and the tokens | Approved by the owner |
| A-010 | Review image comparing the above | `docs/product/reviews/karusu-007a-visual-comparison.png` | One-off render in a fallback font, with a headless Textual screenshot; not rebuilt | Review artifact |
| A-005 | Interface palette, name, tagline, typefaces | `src/karusu/design/tokens.py` | Owner briefs; matches `reference/tokens.json` | Canonical |

A-006 and A-007 were made by an AI coding agent (Claude Code) at the owner's direction. The
reference crop was sampled into character grids by a temporary script, then edited by hand and
checked visually. The package's candidate grid was compared but not used as the base: it has no
rose eye and does not hold the silhouette.

## Superseded

A-001 to A-004, the `perch` and `crest` ravens, drawn letters and generated logos of
KARUSU-007, were removed. They remain only in Git history.

## Third-party material

| Item | How it is used |
| --- | --- |
| JetBrains Mono, Inter | Named in font stacks only; no font file is stored, embedded or fetched |
| TAKO | Not opened, copied or adapted for any asset |

## Terms and review

The assets are brand assets under [brand terms](../../BRANDING.md), not Apache-2.0. On
2026-12-01 the owner [attested](../engineering/CLEARANCE.md) the artwork for distribution.
That is the owner's statement, **not independent legal verification**: no record of prompts,
dates, model or generator terms is held, the wireframes' author or tool is not recorded, and no
trademark search was made.

**Concept artwork.** The branding board and the dual-mode concept show features that do not
exist (agent teams, progress, `karusu repos`, `karusu mission review`) and sample project and
mission names.
