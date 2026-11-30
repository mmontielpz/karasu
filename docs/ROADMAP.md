# Roadmap

Only completed missions are commitments. Later entries are **proposed**; each needs its own
authorized scope.

## Completed

| Mission | Outcome | Owner acceptance |
| --- | --- | --- |
| KARUSU-002B | Local preservation of T-Platform source | Reported PASS |
| KARUSU-003 | Repository, package, minimal CLI and foundation documents | Accepted |
| KARUSU-003A | Private GitHub repository created and `main` verified | Accepted |
| KARUSU-004 | Domain contracts and local persistence ([ADR-002](architecture/ADR-002-DOMAIN-AND-PERSISTENCE.md)) | Accepted |
| KARUSU-005 | Reuse assessment, provider contract, fake provider and domain refinements ([ADR-003](architecture/ADR-003-PROVIDER-FOUNDATION.md)) | Accepted for offline development |
| KARUSU-006 | Claude Code read-only planning adapter, offline only ([ADR-004](architecture/ADR-004-CLAUDE-CODE-PLANNING.md)) | Pending |

## Proposed sequence

| Step | Outcome |
| --- | --- |
| KARUSU-007 | Qualify the planning policy with a bounded, explicitly authorized live probe in a disposable repository; decide on OS sandboxing. |
| Later | Claude Code execution with enforced permissions and result verification |
| Later | Textual two-pane shell and Obsidian Rose tokens |
| Later | End-to-end mission flow under AI-SDLC Lite |
| After MVP | Codex and KERN integration |

## Open items

- Owner decision: authorize Apache-2.0, or choose another license.
- Owner decision: authorize paid live qualification, with a budget.
- Review reuse manifest entries before any publication.
- Owner decision: authorize extraction of specific candidates, or require reimplementation.
- Design: how `allowed_paths` is enforced or verified.
- Design: default location of workspace databases, and how a repository maps to one.
- Design: how a human actor is established at the interface.
