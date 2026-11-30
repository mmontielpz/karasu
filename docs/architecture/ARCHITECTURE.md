# Architecture

A **modular monolith**: one installable Python package, one local process, explicit internal
boundaries. Rationale is in [ADR-001](ADR-001-MVP-FOUNDATION.md),
[ADR-002](ADR-002-DOMAIN-AND-PERSISTENCE.md), [ADR-003](ADR-003-PROVIDER-FOUNDATION.md),
[ADR-004](ADR-004-CLAUDE-CODE-PLANNING.md), [ADR-005](ADR-005-VISUAL-IDENTITY.md) and
[ADR-006](ADR-006-CANONICAL-BRANDING.md).

## Implemented

| Path | Responsibility | May import |
| --- | --- | --- |
| `src/karusu/domain/` | Contracts and rules: workspace, planning, context, missions, sessions, runs, events | Standard library |
| `src/karusu/storage/` | SQLite workspace store, runs, migrations, document fingerprints | Domain, standard library |
| `src/karusu/providers/` | Provider contract, offline fake, process-tree handling | Domain, standard library |
| `src/karusu/providers/claude_code/` | Read-only planning adapter; the only vendor-aware code. Live dispatch disabled | Domain, providers, standard library |
| `src/karusu/dispatch.py` | Authorized, bounded provider calls and event streaming | Domain, storage, providers |
| `src/karusu/design/` | Tokens, sprites, mascot states, terminal and SVG rendering, asset build | Standard library |
| `src/karusu/ui/` | Textual theme, mascot widget, state mapping and a design preview | Textual, design, dispatch, domain |
| `src/karusu/cli.py`, `__main__.py` | `karusu --help` and `--version` | Package version |

Import tests enforce the domain, storage, provider, design and UI boundaries. The workspace
UI does not exist: `ui` holds only presentation building blocks and a design preview. No
provider can be dispatched live, and the CLI does not open a store.

## Planned boundaries

Names and interfaces are decided by the mission that creates them.

| Area | Owns | Must not |
| --- | --- | --- |
| More adapters | Other vendor tools behind the provider contract | Leak vendor types outward |
| Workspace UI | Screens, panes and keybindings in `ui` | Call providers or SQL directly |
| CLI | Startup and composition | Hold domain logic |

```text
CLI ──composes──> UI, Dispatch, Storage, Providers
UI ──> Design
UI ──> Dispatch ──> Storage ──> Domain
              └───> Providers ──> Domain
```

## Invariants

- Planning and execution sessions are independent: neither reads the other's internal state.
  Context crosses between them only through explicit transfers.
- Lifecycle rules live in the domain; the store applies them atomically.
- Providers are reached only through dispatch, and nothing is dispatched implicitly.
- Safety controls belong to domain, dispatch and adapters, never only to the UI.
- Provider permission mechanisms are not bypassed.
- State stays local; credentials remain owned by the provider's own tooling.
