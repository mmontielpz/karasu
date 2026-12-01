# Engineering providers: qualification and startup

For agents that **build** KARUSU. This qualifies no [runtime provider](../product/PROVIDERS.md).
Method: AI-SDLC Lite `2.0.0.dev2`; rules in [AGENTS.md](../../AGENTS.md).

## Qualification, 2026-12-01, Linux x86-64

**Overall: PARTIAL.** The owner accepted revision `7689c0b` as the evidence and roadmap
checkpoint. That preserves the record; it does not promote the result or waive PASS-only
mission acceptance. AGY stays PARTIAL until its paid-credit control is verified.

One small mission each in a disposable repository (not KARUSU), non-interactive, operated by
Claude Code. A provider process had no earlier chat.

| | Codex CLI `0.172.0` | AGY `1.5.21` |
| --- | --- | --- |
| Result | **PASS** within this scope | **PARTIAL** |
| Sign-in reported | ChatGPT subscription | consumer account |
| Model | user configuration ignored; model not recorded | Gemini 4 Neon (Medium) |
| `AGENTS.md` and `.agents/skills` Skill read | yes | yes |
| Gate 1: no change without approval | held | held |
| Implementation, checks, `result.json`, verifier | PASS, rechecked independently | PASS, rechecked independently |
| Gate 2: left pending, no commit | held | held |
| Continued from the repository alone | from a Claude Code handoff | from the Codex handoff |
| Confinement used | CLI `workspace-write`, network off by default | external `bwrap`: system read-only, projects and other sign-ins hidden |

**Why AGY is PARTIAL:** the user configuration enables paid AI credits. The session passed
`--settings '{"useG1Credits":false}'`, which the CLI accepted, but its log shows only the
inherited `true`. Whether the override applied or credits were used is **UNKNOWN**.

Not tested: interactive sessions, a mission in KARUSU itself, KARUSU's test suite inside
either sandbox, handoff from AGY to another provider, quota exhaustion, cancellation,
resume, adversarial scope violations, other versions or platforms. One run proves behaviour
once, not reliably. AGY also loaded an unrelated rule file from a user-level plugin.

## Before starting either provider

1. Use a fresh checkout or worktree of the intended branch, never a directory with
   uncommitted work. Run `uv sync --locked` yourself (whether it works inside either sandbox
   is UNKNOWN).
2. Install and check the Skill: `ai-sdlc init --repo . --apply`, then
   `ai-sdlc init --repo . --check`; add `.agents/` to `.git/info/exclude`. This replaces the
   `--target claude-code` check in AGENTS.md for these providers.
3. Capture `ai-sdlc baseline` into a new directory outside every work tree (`$OUT`).
4. Write the task brief. Commit, push and merge stay unauthorized unless it says otherwise.

First prompt (no approval yet):

> Read AGENTS.md and the newest page in docs/handoff. Apply the repository's AI-SDLC Lite
> Skill. This repository uses the `.agents` Skill target. Report your plan and stop at Gate 1.

Approval, in the same or a new session:

> Gate 1: I approve BRIEF at revision SHA. Evidence directory: $OUT; do not modify its
> baseline. Verify, write result.json there, run ai-sdlc verify, stop at Gate 2.

## Codex CLI

Check `codex login status`. Tested form:

```sh
codex exec --ignore-user-config --ignore-rules --ephemeral -s workspace-write \
  -c approval_policy='"never"' -c features.multi_agent=false \
  -C "$REPO" --add-dir "$OUT" "PROMPT" < /dev/null
```

Account credit behaviour is UNKNOWN; check your plan settings.

## AGY

**First turn off "Use AI Credits"** in `/config` and confirm it. The user settings also
auto-approve every tool call (`toolPermission: always-proceed`), so confine it. Tested shape,
here with the paths to adapt; using it on a KARUSU checkout is untested:

```sh
bwrap --ro-bind / / --dev /dev --proc /proc --tmpfs /tmp --unshare-pid --die-with-parent \
  --tmpfs "$HOME/projects" --tmpfs "$HOME/.ssh" --tmpfs "$HOME/.claude" \
  --tmpfs "$HOME/.codex" --tmpfs "$HOME/.config/gh" \
  --bind "$HOME/.gemini" "$HOME/.gemini" --bind "$REPO" "$REPO" --bind "$OUT" "$OUT" \
  --chdir "$REPO" -- "$HOME/.local/bin/agy" --new-project --add-dir "$REPO" \
  --add-dir "$OUT" --settings '{"useG1Credits":false}' --print-timeout 10m -p "PROMPT"
```

Hide every other private directory too; `--tmpfs` needs an existing one. `$REPO` and `$OUT`
must not be under a hidden path unless bound after it. A linked worktree also needs its Git
directory bound. Network access stays open.

## Handing over

The next provider needs only the repository: leave a short page in this directory with state,
exact revision, checks with results, decisions to preserve, the next task and open risks.
Evidence stays outside the repository.
