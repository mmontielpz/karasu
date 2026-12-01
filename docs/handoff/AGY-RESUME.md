# Resume here with AGY

2026-12-01. Engineering execution moves from Claude Code to AGY. **This page authorizes
nothing**, and AGY has not been run on this repository. No earlier chat is needed.

## State

- Canonical repository: <https://github.com/mmontielpz/karusu>, **public**. Protected `main` at closure:
  `a688fba8f8950d719f7f1a666f43b9185531166b` (pull request #6). Check the current head.
- Experimental / Pre-alpha. [Pre-release](https://github.com/mmontielpz/karusu/releases/tag/v0.1.0.dev0)
  `v0.1.0.dev0` at `0654996`; [website](https://mmontielpz.github.io/karusu/). Foundation,
  launch and post-launch reconciliation are closed; the roadmap row for the last one still
  says pending and should be corrected.
- Capabilities: [README](../../README.md). Plan: [roadmap](../ROADMAP.md) and backlog.

## Next mission

**KARUSU-CODEX-NATIVE-ADAPTER-001**, not started, no Gate 1. Its
[handoff](KARUSU-CODEX-ADAPTER.md) holds the architecture, contracts, Codex evidence,
unknowns and proposed acceptance criteria; its baseline note predates pull request #6.

## Read first

1. [AGENTS.md](../../AGENTS.md): gates, GitHub Flow, test tiers, authorizations.
2. [AGY qualification and startup](ENGINEERING-PROVIDERS.md).
3. [Architecture](../architecture/ARCHITECTURE.md) and
   [provider operation](../product/PROVIDERS.md).

## Before the first AGY request (owner)

AGY is **PARTIAL**: one disposable-repository mission, non-interactive. Control over paid
usage is unverified.

- Turn paid usage off and confirm it; review which tool calls are approved automatically.
- Run it sandboxed, on a fresh clone, following the
  [startup steps](ENGINEERING-PROVIDERS.md#before-starting-either-provider). Install the
  `.agents` Skill and capture the baseline before any tracked change.
- Commit with your GitHub noreply address.

## Boundaries

- Native command-line interfaces and subscription sign-in only: no API keys, direct
  commercial APIs, paid usage or credential reading.
- Using AGY to build KARUSU grants no provider request for the adapter: Codex qualification
  and live requests need their own authorization.
- Commit and ordinary push to `work/*` only inside an approved mission. Merge needs Gate 2 on
  an exact SHA. Releases, deployment, settings and branch deletion need authorization.
- The repository is public: screen every commit, pull request and log for private details.

## Blockers and risks

- Codex tool-free operation is UNKNOWN; the proposed criteria say stop if it cannot be
  guaranteed.
- AGY behaviour on KARUSU is untested, including `uv`, nested `bwrap`, tests, pushing and
  continuing from AGY to another agent. If local tests cannot run, CI is authoritative; report
  what was not run.
- AI-SDLC Lite `2.0.0.dev2` is installed outside the repository
  ([pin](../architecture/REUSE_MANIFEST.md)); without it, verification is BLOCKED.
- [Remaining risks](../engineering/OSS_READINESS.md#remaining-risks); B-48, B-58, B-59; the
  repository audit is PARTIAL.
