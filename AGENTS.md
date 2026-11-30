# Agent and Contributor Rules

Canonical working rules for people and coding agents. Product and design intent live in
[docs/](docs/); do not restate them elsewhere.

## AI-SDLC Lite

1. **Bounded scope.** Work inside one mission with an objective, authorized actions and
   completion criteria. Stop at its boundary; do not start the next one.
2. **Observable execution.** Make changes reviewable. Report failures and skipped steps.
3. **Verified outcomes.** Report `PASS` only when every completion criterion was checked.
   Otherwise report `PARTIAL` or `BLOCKED` with the reason.

Routine in-scope work needs no approval. Scope expansion does.

## Always requires owner authorization

- Creating or pushing a remote, publishing a package, or adding or changing a license.
- Copying or adapting code from any other repository
  (see the [reuse manifest](docs/architecture/REUSE_MANIFEST.md)).
- Modifying other repositories or system configuration.
- Starting nested AI agents.

## Engineering rules

- Python 3.11+, managed with uv. Add dependencies with `uv add`; commit `uv.lock`.
- Respect the module boundaries in [ARCHITECTURE.md](docs/architecture/ARCHITECTURE.md).
- Create a module when a mission needs it, not in anticipation.
- Behavior changes ship with tests. Tests are bounded: no network, no live provider calls,
  explicit timeouts on subprocesses.
- Never commit credentials, local state or private paths.
- Significant architecture decisions get a new ADR in `docs/architecture/`.

## Verify before committing

```sh
uv sync --locked
uv run pytest
uv run ruff check .
uv run ruff format --check .
```
