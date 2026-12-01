# Provider Operation

KARUSU integrates providers only through their native command-line tools, with the sign-in
those tools manage. Decisions are in
[ADR-004](../architecture/ADR-004-CLAUDE-CODE-PLANNING.md).

## Compatibility

This table covers **runtime providers** that KARUSU orchestrates. Agents used to build KARUSU
are a [separate qualification](../ROADMAP.md#engineering-continuity-priority-owner-2026-12-01).

| Provider | Use | Qualified build | State |
| --- | --- | --- | --- |
| Claude Code | Planning, without tools | `2.1.333`, Linux x86-64, binary SHA-256 `d8b4eb85b7df544a72d690779048ec5eff60c1475f00cdd4f73d0c473634967b` | Qualified in an external harness; narrowly validated in the product (KARUSU-010) |
| Claude Code | Reading a repository, writing, running commands | none | Not qualified |
| Codex | Planning, without tools | none (`0.172.0` offline only) | Offline adapter implemented; disabled by default pending live qualification |
| AGY, local runtimes | none | none | Not implemented |

A CLI update changes the binary, and KARUSU then refuses it. Keep a copy of the qualified
build and point `KARUSU_CLAUDE_EXECUTABLE` at its absolute path. Support is widened only by
a new qualification.

## Sign-in

KARUSU never reads, copies or asks for a credential. Sign in once, yourself, with the CLI,
into the dedicated directory. With `--live-planning`, the planning pane shows the exact command for a qualified
executable; it has this form:

```sh
mkdir -p -m 700 DIR && env CLAUDE_CONFIG_DIR=DIR /path/to/claude auth login --claudeai
```

`DIR` is `$XDG_DATA_HOME/karusu/claude-config` (by default under `~/.local/share`), or
`KARUSU_CLAUDE_CONFIG_DIR`. It must be yours, mode 0700, outside the repository and not the
personal `~/.claude`. Only a `claude.ai` subscription sign-in is accepted. To sign out, run
the same command with `auth logout`.

## Use

Live planning is off by default. It was validated in the product within a narrow scope
(KARUSU-010, see the [roadmap](../ROADMAP.md#completed)).

1. Start `karusu --live-planning`, go to Planning and press `Ctrl+O` to choose Claude Code.
   This checks readiness without a model request. The executable and the sign-in directory
   must be outside the repository.
2. Write the request and press `Enter` (`Ctrl+J` adds a line). Read to the end (`PgDn` if
   needed), mark it reviewed and choose Send. Each confirmation sends once. Sent through the
   CLI's own subscription sign-in: your text, a fixed reply-format instruction added by
   KARUSU, and the instructions and context the CLI adds itself, which KARUSU does not see or
   control in full. KARUSU attaches no file, record or earlier message, and the repository is
   not mounted in the sandbox. The CLI may retry a request.
3. `Esc` or `Ctrl+T` cancels. A valid plan is shown and saved; anything else saves nothing and
   its card says why. Saved plans return when the workspace is reopened.

## Operating limits

- One request at a time, 120 seconds. Each request stands alone: earlier messages and
  records are not sent.
- Uses your subscription. No monetary or usage cap is guaranteed.
- One reply only: at most 10 steps and 5 risks, each one line of at most 240 characters. A
  reply outside these bounds, or one the CLI tries to continue, is rejected whole; its text
  is not kept, only the reason and size.
- Every request stays in the conversation with its outcome and duration, also after reopening
  without the live option. Identity and usage are under Details; cleanup is mentioned on a
  card only when it is unconfirmed or unknown. `F5` shows the activity pane; `v` switches it
  between planning and the selected mission.
- If cleanup cannot be confirmed, live requests are blocked, also after a restart. End the
  listed processes yourself, then press `Ctrl+T` in Planning to check. Abandoning a request
  does not lift the block.
- One KARUSU at a time may use the live planner (per user and network namespace).
- Everything you type in a live request reaches the provider.
- A plan is unverified model output.
- Needs `/usr/bin/bwrap` with unprivileged user namespaces and `/usr/bin/python3`.
- Protection limits are listed in ADR-004.

## Qualification evidence

KARUSU-009-CLI, 2026-12-01 UTC: four live subscription runs without tools (planning, tool
attempt, cancellation, timeout) and a signed-out check, all passing. Held outside the
repository; checksum manifest SHA-256
`ca8a2018d9a86c95f0b469154836875f46bd695c63cee90a70181c39cf3fc4f5`. A sanitized copy of the
planning stream is replayed by the tests.
