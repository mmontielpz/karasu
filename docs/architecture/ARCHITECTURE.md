# Architecture

A **modular monolith**: one installable Python package, one local process, explicit internal
boundaries. Rationale is in [ADR-001](ADR-001-MVP-FOUNDATION.md),
[ADR-002](ADR-002-DOMAIN-AND-PERSISTENCE.md), [ADR-003](ADR-003-PROVIDER-FOUNDATION.md),
[ADR-004](ADR-004-CLAUDE-CODE-PLANNING.md), [ADR-005](ADR-005-VISUAL-IDENTITY.md),
[ADR-006](ADR-006-CANONICAL-BRANDING.md),
[ADR-007](ADR-007-WORKSPACE.md), [ADR-008](ADR-008-GOVERNED-ATTEMPT.md) and
[ADR-009](ADR-009-PROVIDER-AGNOSTIC-RESOURCE-MANAGEMENT.md).

## Implemented

| Path | Responsibility | May import (besides the standard library) |
| --- | --- | --- |
| `src/karusu/domain/` | Contracts and rules: workspace, planning, context, missions, sessions, runs, events | Nothing |
| `src/karusu/storage/` | SQLite workspace store, runs, migrations, document fingerprints | Domain |
| `src/karusu/providers/` | Provider contract, fake and simulated providers, shared sandbox/relay, process-tree handling | Domain |
| `src/karusu/providers/claude_code/` | Claude Code tool-free planning adapter ([ADR-004](ADR-004-CLAUDE-CODE-PLANNING.md)) | Domain, providers |
| `src/karusu/providers/codex/` | Codex CLI tool-free planning adapter (offline; disabled pending live qualification) | Domain, providers |
| `src/karusu/dispatch.py` | Authorized, bounded provider calls and event streaming | Domain, storage, providers |
| `src/karusu/repository.py` | Read-only, bounded Git inspection | Nothing |
| `src/karusu/environment.py` | Read-only machine and project facts | Repository |
| `src/karusu/app/` | Workspace application layer: opening, state location, use cases, mission conditions, provider reports, [verified attempts](ADR-008-GOVERNED-ATTEMPT.md) | All of the above |
| `src/karusu/design/` | Tokens, sprites, mascot states, terminal and SVG rendering, asset build | Nothing |
| `src/karusu/ui/` | Textual workspace, panes, dialogs, theme and mascot | Textual, app, design, dispatch and domain types |
| `src/karusu/cli.py`, `__main__.py` | Arguments, startup errors, launching the workspace | App, UI |

Import tests enforce these boundaries: only `ui` imports Textual, it never imports storage or
providers, and only `repository.py` and `providers/process.py` start processes, never through
a shell. `app/governed.py` runs the approved check and the verifier through
`providers/process.py`. Vendor names appear only in `providers/claude_code/`, `providers/codex/` and the composition point
`app/providers.py`. The workspace dispatches to the simulation and, for planning only and by explicit choice,
to the qualified live adapter. `providers/relay.py` runs inside the sandbox and
is the one further module that starts a process. `providers/residents.py` only reads `/proc` to
confirm that nothing of a run remains, and `providers/instance.py` holds the one-live-user
claim as an abstract socket. The planning timeline (`app/timeline.py`) is built from
persisted messages, runs and run events.

```text
CLI ──> UI ──> App ──> Dispatch ──> Storage ──> Domain
         │      │          └──────> Providers ──> Domain
         │      ├──> Repository <── Environment
         └──> Design
```

## Planned boundaries

| Area | Owns | Must not |
| --- | --- | --- |
| Live adapters | Vendor tools behind the provider contract, registered only when qualified; Codex next, then AGY | Leak vendor types outward |
| Invisible Intelligence Management | Context, session, usage and quota handling, as extensions of the contract, run facts and dispatch | Become a second dispatch path, widen authority or report unmeasured values |
| Integrated terminal | Command execution with its own permission design | Share the read-only inspector's path |

## Outside the package

`website/` is an Astro/Starlight site with its own dependencies; the Python
package neither imports nor ships it. `.github/` holds CI and the secret screen.

## Invariants

- Planning and execution sessions are independent: neither reads the other's internal state.
  Context crosses between them only through explicit transfers.
- Lifecycle rules live in the domain; the store applies them atomically.
- Providers are reached only through dispatch, and nothing is dispatched implicitly.
- Inspecting a repository never writes to it.
- Safety controls belong to domain, dispatch and adapters, never only to the UI.
- Provider permission mechanisms are not bypassed.
- State stays local; credentials remain owned by the provider's own tooling.
