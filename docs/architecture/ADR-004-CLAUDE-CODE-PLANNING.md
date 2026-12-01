# ADR-004: Claude Code Planning Adapter

- Date: 2026-11-29
- Mission: KARUSU-006
- Status: **Accepted for implementation** under the mission brief; owner acceptance of the
  result is a separate decision
- **Live dispatch:** disabled when written; see the
  [KARUSU-010 amendment](#amendment-karusu-010-live-planning), which replaces the policy,
  invocation and limitations below where they differ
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
- **Live gate (superseded by KARUSU-010-R1, below).** `LIVE_DISPATCH_QUALIFIED` is `False`. The adapter launches only files that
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

## Amendment (KARUSU-010, live planning)

- Date: 2026-11-30
- Basis: owner decisions of 2026-11-30 and the live qualification KARUSU-009-CLI, accepted by
  the owner within its demonstrated scope
- Status: **implemented and tested offline; live validation of the product is pending**

### Decisions

- **Native CLI only.** The CLI's own subscription sign-in. No API key, direct provider API,
  API billing, credential proxy or credential copying.
- **Tool-free planning.** `--tools ""`. Nothing in the repository is read or mounted.
- **One qualified build.** Version `2.1.333` and the SHA-256 of the binary that was
  qualified. Any other build is refused until it is qualified.
- **Permission mode `default`.** Credential scrubbing forces it and stays on.
  `--permission-prompts none` is passed, but safety does not rest on it: no tool exists to
  prompt for, and the start-up report is checked for that.
- **Plugins.** `agents-md`, `plugin-authoring` and `verbs` are disabled by setting.
  `cc-plugin-privacy`, a security plugin, stays and must be the only one reported.
- **Start-up report required:** tools, MCP servers and skills empty, mode `default`, key
  source `none`, the requested model and version.
- **Sign-in directory.** A dedicated directory (mode 0700, never the personal one), given to
  the CLI only. KARUSU reads `loggedIn`, `authMethod` and `apiProvider` and nothing else.
- **Sandbox.** bubblewrap with every namespace unshared, an empty read-only working
  directory, a HOME in memory, and a relay that tunnels to `api.anthropic.com`,
  `platform.claude.com` and `claude.ai` on port 443 at public addresses.
- **Process boundary.** `claude_code/relay.py` runs inside the sandbox, forks the forwarder
  and replaces itself with the CLI. It is the one addition to the modules that start
  processes.
- **Structured reply.** One JSON object with `steps`, `risks` and optionally `summary`
  (`providers/planning.py`, vendor neutral). Nothing is shown or saved until it validates.
- **No continuation.** Sessions are not persisted by the CLI; each request stands alone.
- **Governance.** The workspace starts on the simulation. The person chooses the live planner
  and confirms each request. A reply is not verified and authorizes nothing.

Compatibility, sign-in and operating limits are in
[provider operation](../product/PROVIDERS.md).

### Limitations

- The product path has **not** made a live request. The qualification used an external
  harness; its sandbox, prompt and reply keys differ in detail from the product.
- Not observed live: a rejected tool call, cancellation during reply text, sign-in renewal,
  hosts other than `api.anthropic.com`, repeated or longer use.
- The sandbox does not protect the sign-in from the CLI itself or from other programs of the
  same user. The relay cannot inspect what is sent.
- The output limit is set by environment variable and was not confirmed live. The cost flag
  is an estimate; subscription use has no guaranteed cap.
- Cancellation ends the local processes; whether the vendor stops work is unknown.
- Linux x86-64 with `/usr/bin/bwrap` and `/usr/bin/python3` only.
- The reply's origin is stored as a line in the message and in the run record; there is no
  structured column for model or version.

## Amendment (KARUSU-010-R1, executable identity and enablement)

- Date: 2026-11-30
- Basis: critical finding C1 in the KARUSU-010 candidate, and owner decisions of the same date
- Status: **implemented and tested offline**

### Finding

In the first candidate, any file carrying a test marker in its first bytes skipped the binary
check while keeping the real sandbox, sign-in directory and relay. Readiness also accepted an
executable inside the repository.

### Decisions

- **Off by default.** Nothing live is offered or executed unless the person starts KARUSU
  with `--live-planning`. This enables use; it does not validate the product path.
- **One admission gate** for readiness, the sign-in command and every run: enabled, known
  repository, executable outside it (the found path and its target), sign-in directory
  separate from it in both directions, sandbox present, binary digest qualified, sign-in
  directory hygiene. The digest is computed each time. Anything undeterminable refuses.
- **No exemption in production.** No file content and no constructor argument replaces the
  sandbox, the relay's dialing or the qualified digests. Test substitutes are a subclass
  that exists only under `tests/` and accepts only a temporary double.
- **Unlisted flags** are not passed: `--max-turns` is removed. No safety control rests on a
  flag whose effect is unverified. The enforced controls are KARUSU's own: the gate, the
  sandbox, the relay, the start-up report check, the stream parser and the process timeout
  and termination. Output, retry, tool-search and budget settings are advisory.

### The in-sandbox relay process

`relay.py` listens on loopback inside the sandbox, forwards bytes to the one mounted Unix
socket, forks that forwarder and replaces itself with the command it was given. It reads no
file, parses no content, imports only the standard library and starts nothing else. Which
hosts are reachable is decided outside the sandbox. A test pins these properties.

### Remaining limitations

- The digest is checked before launch, not bound to the executed file: another program of the
  same user could replace it in between (backlog B-48).
- `managed_paths` and `environ` remain constructor arguments; a caller inside the process
  could change what is checked.
- The earlier limitations stand, except the one about `--max-turns`.

## Amendment (KARUSU-010-R2, confirmation and residual risk)

- Date: 2026-11-30

- **Confirmation.** Before each live request the person sees the typed text, the instruction
  KARUSU adds, that the CLI adds its own instructions and context, the repository boundary and
  that the request goes through the CLI's subscription sign-in. The gate dialog keeps its
  buttons on screen however long the text is.
- **Residual risk (B-48).** For a limited, supervised validation the owner may rely on a
  single-user machine, an owner-only read-only copy of the qualified binary, digest checks
  before and after and no other agent running. None of this protects against a malicious
  process of the same user, and KARUSU claims no such protection.

## Amendment (KARUSU-010-R3, reliability and observability)

- Date: 2026-12-01 UTC
- Basis: the supervised live validation of KARUSU-010 (result **PARTIAL**, kept as recorded)
  and owner decisions of the same date
- Status: **implemented and verified offline only; no live request was made with it**

One live request returned output beyond the configured limit and no valid plan; automatic
continuation is the likely, unconfirmed cause. When its process inspection ran cannot be
established, and nothing here settles that.

### Decisions

- **Bounds.** `summary` optional, at most 400 characters; `steps` 1-10, `risks` 1-5,
  `constraints` and `acceptance_criteria` 0-5; one line and at most 240 characters per item.
  Stated in the instruction, checked as a whole.
- **No continuation.** A turn added by the CLI, a reply stopped at the output limit or a
  result of more than one turn ends the run (`output_limit` or `continuation`). Detection
  cannot undo a request the CLI has already sent.
- **Rejections** record a reason from a closed list and sizes. Rejected text is not stored.
- **Records,** in the existing run events: with the start, the confirmation (mode, time,
  digests of the disclosure and of the exact text); with the end, provider, model, CLI
  version, binary and configuration digests as far as established, reason, duration, cleanup
  state and time. A live run cannot be recorded without a matching confirmation.
- **Cleanup.** An ending is recorded as completed, failed, cancelled or timed out only if the
  processes are confirmed gone within 3 seconds of the decision to stop. Otherwise an
  explicit cleanup failure is recorded, the run stays unfinished, and live requests are
  blocked until a person abandons it and KARUSU restarts.
- **Independent check.** After the process tree is down, `providers/residents.py` looks for
  any process whose arguments, working directory or mounts name the run's own directory,
  without using parent or group tracking. It reads `/proc` and starts nothing.

### Limitations

- A confirmation and every record are self-declared local data, not authenticated evidence.
- The independent check sees only processes of this user that `/proc` exposes; one that left
  the sandbox with neither the mount, the directory nor the argument would not be seen.
- If the block was caused in this process, it lasts until restart even after abandoning.

## Amendment (KARUSU-010-R4, cleanup proof and confirmation)

- Date: 2026-12-01 UTC
- Basis: a separate-context review of R3 (CHANGES_REQUIRED) and owner decisions
- Status: **implemented and verified offline only; no live request; review pending**

The R3 amendment above is kept as written. Its cleanup guarantee **did not hold**: an
interruption during the independent check, or an unconfirmed sign-in probe, could be recorded
as confirmed. Its blocking rule is replaced by this one.

- **Proof.** Cleanup is `confirmed` only when every sandbox the run opened was then found
  empty by the independent check, within the limit. The check is synchronous, so no
  cancellation lands inside it. A finished or cancelled task proves nothing.
- **Blocks.** A live run without that proof, or a readiness probe recorded as unconfirmed,
  blocks live requests, across restarts and abandonment. Only a later look that finds no
  KARUSU sandbox process, with the current boot identified, lifts it. A restart alone does
  not. The original record is kept. Finished live runs saved without a confirmation read
  `unknown` and do not block; unfinished ones block.
- **One instance.** An abstract Unix socket claim admits one live user per **network
  namespace** and user. The process scan covers one **process namespace**, and processes of
  this user that `/proc` lets it read. Neither is a machine-wide guarantee. A process counts
  if it mounts or works in a run directory, or has an argument that is a path into one.
- **Confirmation** is used once and binds the SHA-256 of the bytes written to the CLI, the
  disclosure, provider, model, CLI version, binary and configuration digests. The adapter
  rechecks them before starting. Text that cannot be shown is refused.
- **Gate.** Send is enabled only after every line of the destination, boundaries and typed
  text has been in view and the person marks it reviewed. The exact added wording is
  available there, collapsed. This records an act, not comprehension.
