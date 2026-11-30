# Architecture

A **modular monolith**: one installable Python package, one local process, explicit internal
boundaries. Rationale is in [ADR-001](ADR-001-MVP-FOUNDATION.md),
[ADR-002](ADR-002-DOMAIN-AND-PERSISTENCE.md) and [ADR-003](ADR-003-PROVIDER-FOUNDATION.md).

## Implemented

| Path | Responsibility | May import |
| --- | --- | --- |
| `src/karusu/domain/` | Contracts and rules: workspace, planning, context, missions, sessions, runs, events | Standard library |
| `src/karusu/storage/` | SQLite workspace store, runs, migrations, document fingerprints | Domain, standard library |
| `src/karusu/providers/` | Provider contract and the offline fake provider | Domain, standard library |
| `src/karusu/dispatch.py` | Authorized, bounded provider calls and event streaming | Domain, storage, providers |
| `src/karusu/cli.py`, `__main__.py` | `karusu --help` and `--version` | Package version |

Import tests enforce the domain, storage and provider boundaries. Textual is a declared
dependency with an import check only. No UI or live provider adapter exists, and the CLI does
not open a store.

## Planned boundaries

Names and interfaces are decided by the mission that creates them.

| Area | Owns | Must not |
| --- | --- | --- |
| Live adapters | Vendor tools (Claude Code first) behind the provider contract | Leak vendor types outward |
| UI | Textual presentation and keybindings | Call providers or SQL directly |
| CLI | Startup and composition | Hold domain logic |

```text
CLI ──composes──> UI, Dispatch, Storage, Providers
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
