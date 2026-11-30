# Roadmap

Only completed missions are commitments. Later entries are **proposed**; each needs its own
authorized scope.

## Completed

| Mission | Outcome | Owner acceptance |
| --- | --- | --- |
| KARUSU-002B | Local preservation of T-Platform source | Reported PASS |
| KARUSU-003 | Repository, package, minimal CLI and foundation documents | Accepted |
| KARUSU-003A | Private GitHub repository created and `main` verified | Accepted |
| KARUSU-004 | Domain contracts and local persistence ([ADR-002](architecture/ADR-002-DOMAIN-AND-PERSISTENCE.md)) | Pending |

## Proposed sequence

| Step | Outcome |
| --- | --- |
| KARUSU-005 | Provider contract and Claude Code adapter design, with safety controls, tested against a fake provider. No UI. |
| Later | Live Claude Code integration |
| Later | Textual two-pane shell and Obsidian Rose tokens |
| Later | End-to-end mission flow under AI-SDLC Lite |
| After MVP | Codex and KERN integration |

## Open items

- Owner decision: authorize Apache-2.0, or choose another license.
- Owner decision: authorize provenance review before any T-Platform or TAKO reuse.
- Design: default location of workspace databases, and how a repository maps to one.
- Design: how a human actor is established at the interface.
