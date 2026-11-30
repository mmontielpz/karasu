# Architecture

A **modular monolith**: one installable Python package, one local process, explicit internal
boundaries. Rationale is in [ADR-001](ADR-001-MVP-FOUNDATION.md).

## Implemented

| Path | Responsibility |
| --- | --- |
| `src/karusu/cli.py` | `karusu --help` and `karusu --version` |
| `src/karusu/__main__.py` | `python -m karusu` |

Textual is a declared dependency with an import check only. No UI code exists.

## Planned boundaries

Responsibilities to respect when modules are introduced. Names and interfaces are decided by
the mission that creates them.

| Area | Owns | Must not |
| --- | --- | --- |
| Contracts | Shared engineering context and session data shapes | Depend on any other area |
| Core | Missions, sessions, governance rules | Import UI or vendor code |
| Providers | Adapters (Claude Code first) implementing contracts | Leak vendor types outward |
| Persistence | Local storage of engineering context | Require a network service |
| UI | Textual presentation and keybindings | Call providers directly |
| CLI | Startup and composition | Hold domain logic |

```text
CLI ──composes──> UI ──> Core ──> Contracts
 │                                    ^
 └──composes──> Providers, Persistence ┘
```

## Invariants

- Planning and execution sessions are independent: neither reads the other's internal state.
  Context crosses between them only through contracts.
- Safety controls belong to core and provider adapters, never only to the UI.
- Provider permission mechanisms are not bypassed.
- State stays local; credentials remain owned by the provider's own tooling.
