# Handoff: KARUSU-PROFESSIONAL-FOUNDATION-001, continuing with Codex CLI

State on 2026-12-01 UTC. **Not a mission brief: it authorizes nothing.** The mission's
remaining work has no Gate 1 yet. Git and GitHub are authoritative if they differ.

## Revisions

- Repository `mmontielpz/karusu`, private. `main`:
  `1eeb784b6333f46221f22eeec1540ac0ca289c16`.
- Continue on `work/professional-foundation-handoff`. It is ahead of `main`, with no pull
  request and no merge.
- Accepted checkpoint: `7689c0b6ff479a61aba7ec87f61c8642b5cbdd42`, as qualification evidence
  and roadmap record only. CI passed there (run `46672668000`). Later commits on the branch
  are not covered by that acceptance.

## Qualification

Overall **PARTIAL**: Codex CLI **PASS** within the demonstrated scope; AGY **PARTIAL**.
[Details and limits](ENGINEERING-PROVIDERS.md). The checkpoint acceptance waives nothing:
ordinary mission acceptance still requires PASS.

## Foundation scope

Repository governance, GitHub Flow, engineering quality, OSS readiness, branding, official
website, product documentation and architecture. Nothing authorizes publication or a
visibility change; publication is
[Milestone D](../ROADMAP.md#milestone-d-professional-open-source-publication).

Done: roadmap, vision and backlog updates on this branch. Everything else is not started.

## Start Codex

1. Owner, outside the sandbox (`ai-sdlc` is the pinned distribution, a machine-local path):

   ```sh
   git clone --branch work/professional-foundation-handoff \
     https://github.com/mmontielpz/karusu.git "$REPO" && cd "$REPO"
   git config core.hooksPath .githooks
   uv sync --locked
   ai-sdlc init --repo . --apply && ai-sdlc init --repo . --check
   echo .agents/ >> .git/info/exclude
   ai-sdlc baseline --repo . --out "$OUT/baseline.json"   # $OUT: new, outside every work tree
   ```

2. Run the [tested command](ENGINEERING-PROVIDERS.md#codex-cli) with the first prompt there,
   then approve a written brief at an exact revision.

The tested form ignores your user configuration, never asks for approval and has no network
access. Pushing, `gh` and CI are therefore the owner's steps unless separately set up.
Whether commits, `uv` or the test suite work inside the sandbox is UNKNOWN. AGENTS.md names
the Claude Code Skill check; for Codex use the `.agents` check above until it is amended.

## Repository facts

- Rules: [AGENTS.md](../../AGENTS.md); pin:
  [reuse manifest](../architecture/REUSE_MANIFEST.md).
- [Vision](../product/PRODUCT_VISION.md), [roadmap](../ROADMAP.md),
  [architecture](../architecture/ARCHITECTURE.md),
  [providers](../product/PROVIDERS.md).
- CI: one [workflow](../../.github/workflows/ci.yml), full suite, no skips, 4-6 minutes. Fast
  tier: `pytest -m "not slow"`.
- `main` has no server-side protection; `.githooks/pre-push` is a local guard. No tags,
  releases, license, contributing or security files, website or Pages.
- Draft PR #1 is superseded but open. Branches are retained; deletion needs authorization.
- The owner's older local clones hold uncommitted work preserved in `preserve/karusu-010`.
  Discard nothing.

## Outstanding

- **AGY paid credits:** the user configuration enables them. Whether the session override
  worked, or credits were used, is UNKNOWN. Owner: disable, check the balance, then recheck.
- **AGY sandbox:** all tool calls are auto-approved; it needs external confinement, tested
  only on a disposable repository, with network open. It also loads a user-level plugin rule.
- Neither provider has worked on KARUSU itself; reverse handoff from AGY is untested.
- Product limits: [KARUSU-010 evidence](../ROADMAP.md#completed), B-48, B-59; KARUSU-008 is
  not accepted.
- Art distribution rights are undetermined
  ([provenance](../product/ASSET_PROVENANCE.md)); screen history before any publication.
- Roadmap *Owner decisions pending* still lists some settled items.
- Evidence exists only on the owner's machine (accepted risk). A temporary private AI-SDLC
  Lite test repository awaits manual deletion.
