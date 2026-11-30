# Asset Provenance

Record of where KARUSU's visual assets come from. Code reuse is tracked separately in the
[reuse manifest](../architecture/REUSE_MANIFEST.md).

## Register

| ID | Asset | Source of truth | Origin | Status |
| --- | --- | --- | --- | --- |
| A-001 | Raven sprites `perch` and `crest`, full and compact | `src/karusu/design/sprites.py` | Drawn as text pixel grids for KARUSU | Candidate |
| A-002 | State badges and eye variants | `src/karusu/design/mascot.py` | Drawn for KARUSU | Candidate |
| A-003 | Pixel wordmark letters K, A, R, U, S | `src/karusu/design/svg.py` | Drawn for KARUSU as 5×7 pixel letters | Candidate |
| A-004 | Marks, logos, headers, mascot and preview files | `assets/` | Generated from A-001 to A-003 and the tokens | Candidate |
| A-005 | Palette, name, tagline and typeface choices | `src/karusu/design/tokens.py` | Supplied by the owner in the KARUSU-007 brief | Canonical |

## Authorship

A-001 to A-004 were created on 2026-11-30 in mission KARUSU-007 by an AI coding agent (Claude
Code) at the owner's direction. They were typed as pixel grids and revised by rendering them
and looking at the result.

- No image, vector file, font file or third-party artwork was imported or traced.
- TAKO's pixel-grid approach was named by the brief as **conceptual inspiration only**. No
  TAKO source code or artwork was opened, copied or adapted for this work.
- Visual originality has **not** been checked by a similarity or trademark search. Compact
  pixel art and 5×7 letterforms can resemble other work by convention.

## Third-party material

| Item | How it is used |
| --- | --- |
| JetBrains Mono, Inter | Named in font stacks only; no font file is stored, embedded or fetched |

## Terms and review

No license has been granted for the repository or its assets. Before publication, review:
ownership of AI-assisted artwork, trademark use of the name and raven, and the license of any
font that is later bundled or converted to outlines.
