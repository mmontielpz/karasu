# Handoff: Codex Native Adapter

2026-12-01. **Authorizes nothing; the mission has not started.**

## Baseline

`mmontielpz/karusu`, `main` at `1263db3caecd1e5fca84afb813d1c0fee5928298`. Foundation
accepted at `da57e81` and **CLOSED** (PR #4, including ADR-009 acceptance). Rules:
[AGENTS.md](../../AGENTS.md).

## Existing adapter architecture

- Contract: [`providers/contract.py`](../../src/karusu/providers/contract.py): `status()`,
  `run(RunRequest)` yielding events then one outcome; `CleanupLedger`, `StopUnconfirmed`.
- Shared: [`dispatch.py`](../../src/karusu/dispatch.py), plan reply bounds
  (`providers/planning.py`), process handling, leftover scan, single live instance.
- Reference: `providers/claude_code/` (adapter, `bwrap` sandbox, relay, stream parser),
  [ADR-004](../architecture/ADR-004-CLAUDE-CODE-PLANNING.md).
- Vendors are named only in adapters and
  [`app/providers.py`](../../src/karusu/app/providers.py), which today offers one live planner.
- Direction: [ADR-009](../architecture/ADR-009-PROVIDER-AGNOSTIC-RESOURCE-MANAGEMENT.md);
  [boundaries](../architecture/ARCHITECTURE.md).

## Codex evidence

CLI `0.172.0` **PASS** as an [engineering agent](ENGINEERING-PROVIDERS.md) in one disposable
mission. **This qualifies nothing for runtime use.** Observed: `codex exec`, `--json` events,
`--ephemeral`, `--ignore-user-config`, `workspace-write`; per-turn input, cached,
cache-write, output and reasoning token counts.

## Limitations and unknowns

- **Interface:** help also lists `--output-schema` and `read-only`, untested. A tool-free
  mode, cancellation, timeout, error and quota signals are UNKNOWN.
- **Authentication:** ChatGPT subscription sign-in observed. A dedicated sign-in directory
  and subscription-only enforcement are UNKNOWN.
- **Sandbox:** nesting its sandbox with KARUSU's `bwrap`, network confinement and exact binary
  identity are untested.
- **Resources:** model was not recorded; quota and paid-credit behaviour UNKNOWN.
- Product residuals B-48 and B-59 apply.

## Remaining requirements (B-34, B-45, B-54)

1. Gate 1 fixes scope; proposed: planning only. Provider requests need explicit authorization.
2. Qualify one exact build first, outside the product.
3. Native CLI and sign-in only; no API key, credential reading or paid usage.

## Proposed acceptance criteria

- Disabled by default; no vendor type or name leaks past the adapter and composition point.
- Cannot read the repository, write or run tools; otherwise **stop**.
- Per-request confirmation bound to payload, disclosure and provider identity.
- Cancellation, timeout and cleanup proven or live use blocked; no silent fallback.
- Provider, version, binary digest, model and measured usage recorded; else UNKNOWN.
- Offline tests with doubles, CI without skips, bounded live qualification, `ai-sdlc verify`
  PASS.

## Carried forward

- Mark ADR-009 accepted (its text still says proposed).
- [Publication blockers](../engineering/OSS_READINESS.md) (B-51, B-63) remain.
- AGY stays **PARTIAL**. PR #1 and branches are preserved.
