# Agent and Contributor Rules

Canonical working rules for people and coding agents. Product and design intent live in
[docs/](docs/); do not restate them elsewhere.

## AI-SDLC Lite

One bounded task at a time. The owner owns approvals; the agent owns accurate execution and
reporting. These rules summarize AI-SDLC Lite at the revision recorded in the
[reuse manifest](docs/architecture/REUSE_MANIFEST.md); update both together.

### Bound

- Inspect read-only first: baseline revision, existing changes and applicable instructions.
  Preserve existing work. Report instruction conflicts instead of picking one silently.
- Agree on scope, exclusions, acceptance criteria, exact checks, risks and stop conditions.
- **Gate 1:** implement only after explicit owner approval. An explicit mission brief can be
  both the task contract and the approval; cite it and do not ask again for what it covers.

### Observe

- Work autonomously inside the approved scope. Make changes reviewable.
- Stop the affected work, and ask, on scope growth, a material change of approach,
  conflicting instructions, unexpected edits to files you need, a required action that is not
  authorized, or a check that cannot be completed.
- Stop after two unsuccessful retries of the same failure.
- Never weaken a check to obtain PASS.

### Verify

- Run the agreed checks against the final state. Record commands, exit codes and results.
  Distinguish what was run, reused and not run. Inspect the final diff and status.
- Report `PASS` (completed and verified), `PARTIAL` (incomplete work or verification) or
  `BLOCKED` (cannot safely proceed). Use `UNKNOWN` for unavailable facts and measurements.
- **Gate 2:** acceptance is a separate owner decision about an identified revision. Leave it
  pending; never infer it from silence, a commit or a PASS.

Priority when trading off: outcome, then time, then tokens.

### Verifier

Use the `ai-sdlc` command from the distribution pinned in the
[reuse manifest](docs/architecture/REUSE_MANIFEST.md). Its location is machine-local.

1. Check the installed Skill (`ai-sdlc init --repo . --target claude-code --check`) and keep
   it excluded in `.git/info/exclude`.
2. Capture `ai-sdlc baseline` once, before the first tracked change, into a file outside
   every work tree. Record its SHA-256. Never recapture after work has started.
3. In the result file, set `execution_state` to `in_progress` first and `complete` last. List
   approved governance or test files in `allowed_sensitive_paths`, and expected caches in
   `ignorable_paths`.
4. Run the checks yourself; `ai-sdlc verify` runs none. Its exit codes 0, 1 and 2 mean
   `PASS`, `PARTIAL` and `BLOCKED`. A missing tool or report is `BLOCKED`.
5. State the limits: a baseline the working agent can modify is unauthenticated, and an agent
   verifying its own work is not independent verification.

### Mission budget

- One bounded behavior per mission, aiming under about 1,000 changed lines.
- The brief states an active-time budget. Stop and ask when it is reached.
- Report time, tokens and cost only when measured; otherwise `UNKNOWN`.

## Requires explicit authorization

Neither a PASS nor acceptance grants these:

- Commit, push, merge, tag, release, deploy or publish; creating a remote.
- Adding a dependency or a license; using a paid service.
- Destructive operations.
- Copying or adapting code from any other repository
  (see the [reuse manifest](docs/architecture/REUSE_MANIFEST.md)).
- Modifying other repositories or system configuration.
- Starting nested AI agents.

Tool permission prompts are a separate control: granting one does not widen scope, and a
blocked action is never bypassed.

## Engineering rules

- Python 3.11+, managed with uv. Commit `uv.lock`.
- Respect the module boundaries in [ARCHITECTURE.md](docs/architecture/ARCHITECTURE.md).
- Create a module when a mission needs it, not in anticipation.
- Behavior changes ship with tests. Tests are bounded: no network, no live provider calls,
  explicit timeouts on subprocesses. Never execute a vendor CLI from a test, and never touch
  the real user state directory.
- The interface reaches storage and providers only through the application layer.
- Live provider dispatch stays disabled until a mission explicitly authorizes it.
- Never edit a released schema migration; append a new one.
- Keep one source of truth per concern. Git is authoritative for repository state.
- Never commit credentials, local state or private paths.
- Significant architecture decisions get a new ADR in `docs/architecture/`.

## Test tiers

| When | Run |
| --- | --- |
| While working on behavior | Tests for the touched modules, `ruff check`, `ruff format --check` |
| Documentation-only change | `git diff --check`, link review and any test that reads a changed file |
| Before committing | The full block below |
| Final handoff | The checks agreed at Gate 1 |

Reused earlier results are labelled as historical, never as a new run.

## Verify before committing

```sh
uv sync --locked
uv run pytest
uv run ruff check .
uv run ruff format --check .
```
