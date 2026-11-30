# ADR-004: Claude Code Planning Adapter

- Date: 2026-11-29
- Mission: KARUSU-006
- Status: **Accepted for implementation** under the mission brief; owner acceptance of the
  result is a separate decision
- **Live dispatch: disabled**
- Amends: [ADR-003](ADR-003-PROVIDER-FOUNDATION.md)

## Context

The first real adapter must offer read-only planning without credentials passing through
KARUSU, and without assuming that a vendor flag enforces what its description says.

## What was verified, and how

Evidence is the installed CLI 2.1.332 (`--version`, `--help`, `auth --help`, and
`auth status` in an empty home) and the public documentation at `code.claude.com/docs`
(CLI reference, headless, permissions, permission modes, tools, managed settings, mods,
environment variables, TypeScript Agent SDK), read on 2026-11-29. **No model request and no
`--print` run was made.** The adapter's own discovery, run against that CLI in an empty
home, found every required option, reported dispatch disabled and refused a run.

| Control | Documented effect |
| --- | --- |
| `--tools Read,Grep,Glob` | Only these built-in tools; does not govern MCP tools |
| `--disallowedTools …,mcp__*` | Removes commands, writes, delegation, web and MCP tools |
| `--restricted` | Ignores user, project and local settings; confines file tools to working directories and some of the CLI's own files |
| `--safe-mode` | Disables hooks, plugins, installed mods, MCP, skills, instructions and auto memory |
| `--strict-mcp-config` | No configured MCP servers (none are passed) |
| `--permission-mode dontAsk`, `--permission-prompts none` | Anything needing approval is denied |
| `--disable-slash-commands`, `--no-chrome` | No commands, skills or browser |
| `--settings` | Disables hooks, blocks reads outside the workspace, denies `.env` and key files |

## Decision

- **Planning only.** Execution requests and any granted permission are refused.
- **Live gate.** `LIVE_DISPATCH_QUALIFIED` is `False`. The adapter launches only files that
  carry an offline-double marker. This prevents accidents; it is not a security boundary.
- **Fail closed.** The version must be one that was verified and its help must list every flag
  used, rechecked at launch. Administrator policy files cause refusal.
- **Attestation.** The run's initialization message must report no tool beyond the three (plus
  the unremovable `EndConversation`), no MCP server, no plugin and `dontAsk`. Any other tool
  request, delegated agent, or activity before that report stops the run as
  `policy_violation`. Malformed lines, a missing result or a bad exit never succeed.
- **Invocation.** Argument vector without a shell; prompt on stdin; working directory is the
  repository; executables inside it are refused.
- **Environment.** Allowlist only. API keys, tokens, endpoint overrides, cloud provider
  switches and proxies are not inherited, so there is no fallback to another billing path.
- **Authentication.** From `auth status`, only `loggedIn` is read; identity fields are
  discarded.
- **Continuation.** `--resume` with an identifier recorded for the same session, validated as
  a UUID; a different identifier coming back fails the run.
- **Usage.** Supplied fields only. Documented cost is cumulative across resumed sessions, so
  resumed runs record no cost.
- **Cleanup.** Own process session; SIGTERM then SIGKILL over the group, session and traced
  descendants; the outcome is delivered only afterwards. Survivors leave the run unfinished.

## Domain refinement: continuation and retries

This replaces ADR-003's rule that every dispatch counts. A run that **continues a completed
run** and itself completes does not spend an attempt. Every other execution run does,
including a continuation after a failure and any follow-up that fails or is stopped. A fixed
limit of 20 execution runs per scope revision keeps dispatch bounded. Schema version 3 adds
`runs.follow_up`; older runs keep counting.

## Limitations

- **The read-only policy is unproven.** The flags have never been run together, and the
  stream shapes come from documentation, exercised only with synthetic fixtures.
- **Not operating-system isolation.** The vendor process runs with the user's full rights.
  Attestation relies on its own report, and a violating tool may have started before the
  report is processed.
- Server-managed organization settings cannot be detected locally and override these flags.
- Built-in mods are documented as unaffected by safe mode. If one appears as a plugin or adds
  a tool, the run is refused.
- Anything readable in the workspace, beyond the denied patterns, can reach the provider.
- The CLI keeps its own state, including transcripts needed to resume, and may write its
  configuration even for `auth status`. KARUSU does not control its retention.
- A descendant that starts its own session and loses its parent before being traced escapes
  cleanup. A cgroup would close this gap.
- Only version 2.1.332 is accepted; every CLI update disables the adapter until re-verified.
- Linux only. The adapter is not registered with the command line.

## Before live dispatch

A mission with explicit authorization for a bounded, paid live probe in a disposable
repository must show that:

1. The flag set starts, and the initialization report matches the attestation.
2. Writing, command execution, network, delegation and MCP use are impossible.
3. Reads outside the workspace and of denied files are refused.
4. Result, denial, error, resume and usage messages match the parser.
5. The owner accepts the remaining isolation gap, or an OS sandbox is added.
