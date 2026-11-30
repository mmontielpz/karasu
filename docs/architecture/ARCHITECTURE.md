# Architecture

A **modular monolith**: one installable Python package, one local process, explicit internal
boundaries. Rationale is in [ADR-001](ADR-001-MVP-FOUNDATION.md) and
[ADR-002](ADR-002-DOMAIN-AND-PERSISTENCE.md).

## Implemented

| Path | Responsibility | May import |
| --- | --- | --- |
| `src/karusu/domain/` | Contracts and rules: workspace, planning, context, missions, sessions, events | Standard library |
| `src/karusu/storage/` | SQLite workspace store, migrations, document fingerprints | Domain, standard library |
| `src/karusu/cli.py`, `__main__.py` | `karusu --help` and `--version` | Package version |

Import tests enforce the domain and storage boundaries. Textual is a declared dependency
with an import check only. No UI or provider code exists, and the CLI does not open a store.

## Planned boundaries

Names and interfaces are decided by the mission that creates them.

| Area | Owns | Must not |
| --- | --- | --- |
| Providers | Adapters (Claude Code first) translating to domain contracts | Leak vendor types outward |
| UI | Textual presentation and keybindings | Call providers or SQL directly |
| CLI | Startup and composition | Hold domain logic |

```text
CLI ──composes──> UI, Providers, Storage
                  UI ──> Domain <── Providers
                            ^
                         Storage
```

## Invariants

- Planning and execution sessions are independent: neither reads the other's internal state.
  Context crosses between them only through explicit transfers.
- Lifecycle rules live in the domain; the store applies them atomically.
- Safety controls belong to domain and provider adapters, never only to the UI.
- Provider permission mechanisms are not bypassed.
- State stays local; credentials remain owned by the provider's own tooling.
