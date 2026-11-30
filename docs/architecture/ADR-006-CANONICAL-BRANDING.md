# ADR-006: Canonical Branding

- Date: 2026-11-30
- Mission: KARUSU-007A
- Status: **Accepted for implementation** under the mission brief; **visual acceptance is
  pending**
- Amends: [ADR-005](ADR-005-VISUAL-IDENTITY.md)

## Context

The owner supplied a branding package. Its reference board is the visual authority and replaces
the KARUSU-007 candidates. The package holds raster crops, a candidate 16×16 grid and tokens;
there are no vector originals, and several crops are truncated.

## Decision

- **Two kinds of asset.** Imported artwork under `assets/canonical/` is never regenerated;
  checksums and pixel comparisons guard it. Terminal art is a text-grid adaptation from which
  the other assets are generated.
- **Brand artwork is raster.** The README header, wordmark, logos and icons are the owner's
  pixels. In the terminal the wordmark is styled text, `< KARUSU >`.
- **One raven, three sizes.** 16×16 is the size the board names. A 24×22 grid is added because
  it holds the silhouette, wing and beak better; a head-only grid serves small spaces.
- **Artwork colors are separate** from the interface palette, which is unchanged.
- **The raven never changes by state.** KARUSU-007's red error eyes are dropped: the identity
  has a rose eye. The indicator, symbol and caption carry state.
- **State selection is unchanged.** Only appearance changed.

| Board sprite | Application state | Note |
| --- | --- | --- |
| Idle | `idle` | |
| Thinking | `thinking` | |
| Working | `working` | |
| Verified | `completed` | Never captioned "verified": a finished run is not verification |
| Blocked | `error` | Drawn in error red; the board shows amber, kept here for decisions |
| (none) | `waiting` | New `?` indicator in warning amber |
| Sleeping | (none) | No observable application state corresponds |

## Consequences

- Logos cannot scale cleanly until vector or high-resolution originals exist.
- The raven's dark plumage is low contrast on the background by design; rim, beak and the
  indicator carry legibility, and the caption always carries meaning.
- Publication needs the missing provenance recorded in
  [asset provenance](../product/ASSET_PROVENANCE.md).
