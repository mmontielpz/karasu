# ADR-007: Interactive Workspace

- Date: 2026-11-30
- Mission: KARUSU-008
- Status: **Accepted for implementation** under the mission brief; owner acceptance of the
  workspace is a separate decision

## Context

The domain, store, dispatcher, fake provider and identity existed without a way to use them.
The first workspace must show the governed workflow end to end without live providers,
repository writes, command execution or new dependencies.

## Decision

### One governance engine

`karusu.app` is a thin application layer. Every transition goes through the existing store and
domain; dispatch is the only path to a provider. `app/status.py` only *describes* which actions
the domain would allow, and a test compares it with the store for every status.

### Simulation, honestly

- The only dispatchable provider, `simulated`, plays scripts through the fake provider. It
  calls no model and touches nothing. Four scenarios end a run: succeed, refused permission,
  failure, wait until stopped.
- A finished simulated run is reported **PARTIAL**, never PASS, and a refused permission
  **BLOCKED**. Its result revision is `simulated:<run id>`: there is no code revision.
- The one piece of evidence KARUSU gathers itself is a repository observation: whether HEAD
  and the changed-file list matched before and after. It does not detect further edits to
  files already listed as changed.
- No progress, usage, cost or agent count is shown unless recorded.

### State

- One directory per working tree under the state directory, outside the repository, holding
  the SQLite store, interface preferences (JSON) and a lock. No schema change.
- One process per workspace, so a run another window is driving is never mistaken for a dead
  one. A run left by a crash is shown as an error until a person abandons it.
- **The workspace saves the planning conversation**, both sides, in the local store. This is
  the explicit persistence ADR-003 requires. Execution provider text is not saved.
- The human actor is recorded as `local user`: declared, not authenticated.

### Interface

- The four panes are mounted once. Layouts only show and hide them, so state survives.
- Layouts degrade by showing fewer panes, keeping the requested layout.
- Gates open with Cancel focused, are not confirmable by shortcut, and decide only the scope
  or result revision shown.
- The command palette offers workspace commands only.

### Read-only inspection

Git runs from a fixed list of queries as argument vectors, with time and output bounds, its
own process group, a filtered environment and no optional locks. Because repository
configuration can name programs, fsmonitor, hooks, content filters, signature display,
submodule recursion and fetching are disabled, and a Git executable inside the repository is
refused. Tests prove that a hostile configuration runs nothing and that inspection changes no
file, `.git` included.

Vendor tools are discovered on `PATH` and never executed.

## Limitations

- Nothing real is planned, executed or verified.
- Inspection hardening covers known configuration hooks of the tested Git version. It is not a
  sandbox.
- `allowed_paths` and permissions are declarations; no process is confined by them.
- Linux only: the lock uses `fcntl`, and process handling relies on `/proc` in providers.
- A database failure such as a full disk during a session is not handled gracefully.
- No view or search of earlier conversations beyond the latest 200 messages, and activity
  shows the latest 300 events.
- Results do not flow back into planning context.
- Rendering was checked headlessly and on a pseudo-terminal, not across terminal emulators.
