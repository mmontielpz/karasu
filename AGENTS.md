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
  pending; never infer it from silence, a commit or a PASS. Ordinary acceptance requires
  `PASS`. Accepting an exact SHA authorizes its guarded merge
  (`gh pr merge --match-head-commit`) and closure unless the owner withholds merge.

Priority when trading off: outcome, then time, then tokens.

### Verifier

Maintainers run this; outside contributors need only CI. Use the `ai-sdlc` command from the distribution pinned in the
[reuse manifest](docs/architecture/REUSE_MANIFEST.md). Its location is machine-local.

1. Check the installed Skill and keep it excluded in `.git/info/exclude`. Claude Code:
   `ai-sdlc init --repo . --target claude-code --check`. Codex CLI and AGY use the default
   `.agents` target: `ai-sdlc init --repo . --check`
   ([provider limits](docs/handoff/ENGINEERING-PROVIDERS.md)).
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

## Simplicity

KISS, YAGNI, DRY. Deterministic first: use a script or existing tool before model reasoning.
Choose the cheapest check that covers the risk, add no abstraction without a present need, and
report briefly, linking evidence instead of copying it.

## GitHub Flow, checkpoints and preservation

- `main` changes only through a pull request whose exact head SHA the owner accepted; merge
  with a head-match guard and a merge commit. Branch protection requires a pull request and
  passing checks; it cannot require the owner's acceptance, so this rule still binds. A local
  guard is available: `git config core.hooksPath .githooks`.
- The repository is **public**: everything pushed or written on GitHub is published. Screen it
  for secrets and private information first.
- Work on `work/<mission>` branches; open the pull request as a draft.
- Zero local-only work at checkpoints: commit and push every checkpoint, whether PASS,
  PARTIAL, BLOCKED or rejected, after each verified step and before any interruption. End the
  message with `Acceptance: none`. **Preservation is not acceptance.**
- `preserve/<name>` branches keep unaccepted or historical revisions.
- Before pushing, screen staged changes ([screen](.github/screen.sh)).

## Requires explicit authorization

Neither a PASS nor acceptance grants these:

- Merge before Gate 2; tag, release, deploy or publish; creating a remote; changing visibility.
- Force push, branch deletion, or a push anywhere other than `work/*` and `preserve/*`.
  Standing authority (owner, 2026-12-01) covers commit and ordinary push to those two, inside
  an authorized mission, after screening for secrets and confidential material.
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
| Fast local check | `uv run pytest -m "not slow"`, `ruff check`, `ruff format --check` |
| Impact | Fast check plus the `slow` modules covering what changed (table below) |
| Every pull request and `main` | CI: the whole suite, no test skipped ([workflow](.github/workflows/ci.yml)) |
| Qualification | When a mission requires it: 20-repeat lifecycle, negative controls, live checks |
| Documentation-only change | `git diff --check`, link review; CI covers the rest |

| Changed | Add |
| --- | --- |
| `providers/`, `dispatch.py`, `storage/runs.py` | `test_claude_code`, `test_cleanup_truth`, `test_authorization`, `test_live_planning`, `test_lifecycle` |
| `ui/`, `app/controller.py`, `app/timeline.py` | `test_workspace_ui`, `test_planning_experience`, `test_interface`, `test_live_planning` |
| `app/governed.py` | `test_governed` |
| `conftest.py`, test helpers, `pyproject.toml`, `uv.lock`, migrations, unsure | `uv run pytest` |

Never remove or skip a test to save time. Report the final handoff against the pushed SHA and
its CI result; label reused results as historical.
