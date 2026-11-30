# ADR-005: Visual Identity and Presentation Layers

- Date: 2026-11-30
- Mission: KARUSU-007
- Status: **Accepted for implementation** under the mission brief; owner acceptance of the
  result, including the artwork, is a separate decision
- Amended by: [ADR-006](ADR-006-CANONICAL-BRANDING.md), which supersedes the artwork
  candidates and drawn wordmark

## Context

The terminal UI and graphical brand assets need one identity. The mascot must reflect real
application state and stay legible in limited terminals. No new dependency is authorized.

## Decision

- **Two layers.** `karusu.design` is standard library only and knows nothing about
  application state: tokens, sprites, state definitions, terminal and SVG rendering.
  `karusu.ui` maps domain facts to a state and adapts the design to Textual. Only `ui`
  imports Textual, and it reaches providers and storage only through dispatch.
- **Text is the source.** Sprites are character grids in Python, mapped to palette tokens.
  Reviewable diffs, no image toolchain.
- **Generated assets are committed** so they can be viewed without running anything. A test
  fails when they differ from a fresh build, which depends on no clock, randomness,
  environment or network.
- **States are a pure function** of run, mission, liveness and latest event. Persisted
  `running` alone never implies activity.
- **Color is redundant.** Badge shape, symbol and caption carry the state.
- **No bundled fonts.** Typeset SVG names JetBrains Mono with a fallback and a fixed text
  length; a drawn pixel wordmark offers a font-independent candidate.
- **Exact theme values** are restated as theme variables because Textual's color conversion
  shifts some by one step.

## Consequences

- Candidate raven and wordmark selection remains open. Unchosen candidates can be removed.
- Typeset logos vary with the viewer's fonts until the owner approves bundling or outlining.
- Committed previews cover the generated SVG and text output. The Textual appearance is
  reviewed by running the preview, because screenshot output depends on the Textual version.
- Rendering was checked headlessly and with local SVG renderers, not across real terminal
  emulators and fonts.
- A UI that observes a run must supply `live` and the latest event honestly; after a restart
  an unfinished run shows as an error until a person abandons it.
