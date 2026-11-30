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
| KARUSU-006 | Claude Code read-only planning adapter, offline only ([ADR-004](architecture/ADR-004-CLAUDE-CODE-PLANNING.md)) | Accepted for offline implementation |
| KARUSU-007 | Obsidian Rose tokens, Textual theme, raven candidates and brand assets ([ADR-005](architecture/ADR-005-VISUAL-IDENTITY.md)) | Accepted; its artwork candidates superseded |
| KARUSU-007A | Canonical branding integrated and workspace requirements recorded ([ADR-006](architecture/ADR-006-CANONICAL-BRANDING.md)) | Accepted; visual identity approved |
| KARUSU-008 | Interactive workspace over local state and the simulated provider ([ADR-007](architecture/ADR-007-WORKSPACE.md)) | Pending |
| KARUSU-008A | Independent engineering audit: continue with targeted simplification (report held outside the repository) | Accepted |
| KARUSU-008B (local part) | Documentation alignment and use of the AI-SDLC Lite verifier (local commit `cd42033`) | Accepted |

## Current

| Mission | Scope | Status |
| --- | --- | --- |
| KARUSU-010, slice 1 | Offline verified attempt ([ADR-008](architecture/ADR-008-GOVERNED-ATTEMPT.md)) | Authorized 2026-11-30; owner acceptance pending |

## Proposed sequence

The order is deliberate: the first slice of 010 precedes 009 (owner decision, 2026-11-30).
Mission identifiers are unchanged.

| Order | Step | Outcome |
| --- | --- | --- |
| 1 | KARUSU-010, slice 1 | Offline, deterministic governance proof: baseline, a test-only writing provider, one declared check, `ai-sdlc verify` and a human decision. No live provider |
| 2 | KARUSU-009 | Qualify read-only planning on live Claude Code and Codex: bounded, explicitly authorized probes in a disposable repository, and a decision on OS sandboxing |
| 3 | KARUSU-010, remainder | Agent roles, persisted result handoff, independent review and results returned to planning |
| 4 | KARUSU-011 | Sandboxed execution and a real collaborative pilot |
| 5 | KARUSU-012 | Dogfooding and MVP qualification |
| 6 | KARUSU-013 | UX and visual refinement |
| Later | Not numbered | Connect a qualified provider to the Planning pane, with consent for paid use |
| Later | Not numbered | Integrated terminal, with its own safety design |
| Deferred | Not numbered | AGY, until Claude Code and Codex interoperability is established; KERN integration |

The rest of 008B (remote backup of unpushed commits, push, CI and GitHub governance) is
**not authorized**. It waits for decisions on artwork distribution rights and backup.

## Open items

- Owner decision: authorize Apache-2.0, or choose another license.
- Owner decision: authorize paid live qualification, with a budget.
- Determine rights and license for the generated artwork; obtain vector originals.
- Review reuse manifest entries before any publication.
- Owner decision: authorize extraction of specific candidates, or require reimplementation.
- Design: how `allowed_paths` is enforced or verified.
- Design: how a human actor is authenticated at the interface.
- Design: Windows support for the workspace lock and process handling.
- Owner decision: authorize a remote backup of the unpushed commits, and its destination.
