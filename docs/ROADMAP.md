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
| KARUSU-007 | Obsidian Rose tokens, Textual theme, raven candidates and brand assets ([ADR-005](architecture/ADR-005-VISUAL-IDENTITY.md)) | Accepted as technical PASS; its artwork candidates superseded |
| KARUSU-007A | Canonical branding integrated and workspace requirements recorded ([ADR-006](architecture/ADR-006-CANONICAL-BRANDING.md)) | Pending visual acceptance |

## Proposed sequence

| Step | Outcome |
| --- | --- |
| KARUSU-008 | Textual workspace shell over local state and the fake provider, following the [layout requirements](product/WORKSPACE_REQUIREMENTS.md) and the accepted identity |
| Later | Qualify the planning policy with a bounded, explicitly authorized live probe in a disposable repository; decide on OS sandboxing |
| Later | Claude Code execution with enforced permissions and result verification |
| Later | End-to-end mission flow under AI-SDLC Lite |
| After MVP | Codex and KERN integration |

## Open items

- Owner decision: authorize Apache-2.0, or choose another license.
- Owner decision: authorize paid live qualification, with a budget.
- Owner decision: visual acceptance of the adapted raven and the state mapping.
- Record the creator and license of the reference artwork; obtain vector originals.
- Review reuse manifest entries before any publication.
- Owner decision: authorize extraction of specific candidates, or require reimplementation.
- Design: how `allowed_paths` is enforced or verified.
- Design: default location of workspace databases, and how a repository maps to one.
- Design: how a human actor is established at the interface.
