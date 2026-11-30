# ADR-003: Provider Foundation and Domain Refinements

- Date: 2026-11-29
- Mission: KARUSU-005
- Status: **Accepted for implementation** under the mission brief; owner acceptance of the
  result is a separate decision
- Amends: [ADR-002](ADR-002-DOMAIN-AND-PERSISTENCE.md)
- Amended by [ADR-004](ADR-004-CLAUDE-CODE-PLANNING.md): attempt accounting and schema
  version 3

## Context

KARUSU must drive vendor agent tools without becoming an agent runtime, depending on one
vendor or letting a provider widen its own authority. Earlier implementations were
[assessed](REUSE_ASSESSMENT.md) first.

## Decision: contract

`karusu.providers` defines an async `Provider` protocol with two methods: `status()` and
`run(request)`. A run is a stream of `ProviderEvent` items ending in exactly one
`ProviderOutcome`. Stopping is task cancellation followed by `aclose()`.

- **Status:** availability, authentication state as reported by the provider's own tooling,
  capabilities and grantable permissions. `UNKNOWN` authentication is allowed; `UNKNOWN`
  availability is not.
- **Authentication:** owned by the provider's tooling. No type carries a credential.
- **Usage:** every figure optional. Unreported is absent, never zero.
- **Errors:** a closed set of codes. Unexpected adapter exceptions become
  `provider_failure` without their message.

Rejected: a synchronous call returning at the end (no live events or cancellation), and a
runtime that schedules tools or retries (the provider's job, or the owner's decision).

## Decision: dispatch

`karusu.dispatch.Dispatcher` is the only path from a store to a provider.

1. Check status and capabilities.
2. In one transaction: check session kind, authorization, requirements, attempts and that no
   earlier run is unfinished; build the request; record the run.
3. Stream with ordered sequence numbers, rechecking cancellation, authority and deadline
   before and after every wait. A late completion never overrides them.
4. Stop the stream and record the result.

- Execution requests are built only from the approved scope. Callers cannot add instructions.
  Planning requests are always read-only.
- Permissions (`write_files`, `run_commands`, `network_access`) are part of the scope, so
  Gate 1 approves them. The default is none. A provider that cannot grant exactly that set,
  or cannot enforce it, is refused.
- Context is delivered only for transfers the caller names. Retired records, changed
  documents and foreign transfers are refused.
- Continuation is explicit and uses only an identifier recorded for the same KARUSU session.
  An identifier already used by another session fails the run.
- From a provider, only run metadata and tool names are persisted. Its text is returned to
  the caller.
- If stopping cannot be confirmed, the run stays unfinished and blocks further dispatch.
- Nothing runs on opening a store. After a crash, a human abandons the orphaned run before
  anything else can be dispatched.
- A `completed` run is not a mission report, PASS or acceptance.

## Decision: domain refinements

| Topic | Rule |
| --- | --- |
| Attempts | `scope.max_attempts`, default 3 (first try and two retries), at most 10. Every execution dispatch counts, including continuations and cancelled runs. Nothing retries automatically. |
| Rework after rejection | A human may `retry` under the unchanged approval while attempts remain. This replaces ADR-002's requirement to revise first. |
| Requirement binding | Requirement identifiers name immutable wording. Retiring one revokes `authorized` and `running` missions that reference it, in the same transaction. Authorize, accept, retry and dispatch refuse retired references. Rejection stays possible. |
| Context limits | `ContextLimits`, default 32 items and 64 KiB, ceilings 128 and 256 KiB, applied per transfer and per run. |
| Schema | Version 2 adds `runs`. Version 1 stores migrate; their scopes load with no permissions. |

Revising a scope starts a new attempt count, and always needs a new human approval.

## Limitations

- No live adapter exists. The contract has only met the fake provider.
- **KARUSU does not confine a provider.** Adapters must enforce permissions. `allowed_paths`
  and exclusions are passed on but not enforced or verified.
- A confirmed stop means the adapter's stream closed, not that every child process died.
- An adapter that blocks the event loop cannot be timed out or cancelled.
- Revocation from another process is noticed at the next poll (0.1 s by default).
- After a crash KARUSU cannot tell whether provider processes survived.
- Actors remain declared, not authenticated, including for retry and abandon.
