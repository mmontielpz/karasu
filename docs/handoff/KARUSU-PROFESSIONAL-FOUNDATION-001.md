# Handoff: after KARUSU-PROFESSIONAL-FOUNDATION-001

State on 2026-12-01 UTC. **Not a mission brief: it authorizes nothing.** The candidate
revision, CI and verification results are on the mission's pull request; Git and GitHub are
authoritative.

## State

- The mission ran with Claude Code, under Gate 1 approval, on
  `work/professional-foundation-handoff` from checkpoint `010be35`. Gate 2 decides it.
- Delivered: [GitHub Flow and rules](../../AGENTS.md),
  [readiness checklist](../engineering/OSS_READINESS.md),
  [contributing](../../CONTRIBUTING.md), [security](../../SECURITY.md),
  [brand usage](../product/DESIGN_SYSTEM.md#brand-usage),
  [website preview](../../website/README.md),
  [ADR-009](../architecture/ADR-009-PROVIDER-AGNOSTIC-RESOURCE-MANAGEMENT.md),
  [roadmap](../ROADMAP.md).
- Not done by design: license, publication, GitHub settings, features, adapters.

## Outstanding

- **PR #1** (`work/ci-001` into `preserve/karusu-010`) is **superseded**: both its commits,
  `9db1be3` and `06391d2`, are ancestors of `main`. It stays open; branches are retained.
- Publication blockers: [readiness](../engineering/OSS_READINESS.md#checklist).
- Next product step on the roadmap: the Codex runtime adapter (B-34).
- Engineering providers: qualification overall **PARTIAL**
  ([details](ENGINEERING-PROVIDERS.md)). AGY paid-credit control is unverified and it
  auto-approves tool calls, so it needs external confinement.
- Product limits: [KARUSU-010 evidence](../ROADMAP.md#completed), B-48, B-59; KARUSU-008 is
  not accepted.
- The owner's older local clones hold uncommitted work preserved in `preserve/karusu-010`.
- Evidence exists only on the owner's machine (accepted risk). A temporary private AI-SDLC
  Lite test repository awaits manual deletion.

## Continuing with another agent

Use a fresh clone and the [startup steps](ENGINEERING-PROVIDERS.md#before-starting-either-provider).
