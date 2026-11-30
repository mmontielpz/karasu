# Design System

Status: principles set; visual values and assets not yet designed. Nothing here is
implemented.

## Interaction principles

- **Keyboard-first.** Every action is reachable without a mouse. Key hints are discoverable
  in context.
- **Progressive disclosure.** Summaries first; logs, diffs and detail on request.
- **Two-pane model.** Execution on the left, planning on the right. Focus is always
  unambiguous.
- **Calm by default.** Motion and color signal state changes, not decoration.

## Obsidian Rose

The visual identity: a dark, obsidian base with rose accents. Color values are **open** and
will be defined as semantic tokens, so that components never hard-code colors.

| Token role | Purpose | Value |
| --- | --- | --- |
| `surface` | Application background | TBD |
| `surface-raised` | Panels and overlays | TBD |
| `text` | Primary text | TBD |
| `text-muted` | Secondary text | TBD |
| `accent` | Focus and primary action (rose) | TBD |
| `success`, `warning`, `error` | Outcome states | TBD |

## Accessibility requirements

- Text meets a 4.5:1 contrast ratio against its surface.
- State is never conveyed by color alone.
- Usable with reduced color support in terminals.

## Mascot

An **original** pixel-art raven. No asset exists yet. It must be created for KARUSU, with
authorship recorded, and must not derive from third-party artwork. It never obstructs work.
