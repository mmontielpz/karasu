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

## Proposed sequence

| Step | Outcome |
| --- | --- |
| KARUSU-009 | Qualify read-only planning on a live provider: a bounded, explicitly authorized probe in a disposable repository, and a decision on OS sandboxing |
| Later | Connect the qualified provider to the Planning pane, with consent for paid use |
| Later | Claude Code execution with enforced permissions and result verification |
| Later | Canonical AI-SDLC Lite CLI integration |
| Later | Integrated terminal, with its own safety design |
| After MVP | Codex and KERN integration |

## Open items

- Owner decision: authorize Apache-2.0, or choose another license.
- Owner decision: authorize paid live qualification, with a budget.
- Determine rights and license for the generated artwork; obtain vector originals.
- Review reuse manifest entries before any publication.
- Owner decision: authorize extraction of specific candidates, or require reimplementation.
- Design: how `allowed_paths` is enforced or verified.
- Design: how a human actor is authenticated at the interface.
- Design: Windows support for the workspace lock and process handling.
