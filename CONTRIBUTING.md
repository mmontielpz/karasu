# Contributing

KARUSU is a **private, pre-alpha** project. No license has been granted, so outside
contributions cannot be accepted yet. These rules apply to everyone with access.

[AGENTS.md](AGENTS.md) holds the working rules for people and coding agents: the two gates,
GitHub Flow, test tiers and what needs explicit authorization. They are not repeated here.

## Set up

```sh
uv sync --locked
git config core.hooksPath .githooks
uv run pytest -m "not slow"
uv run ruff check . && uv run ruff format --check .
sh .github/screen.sh
```

The full suite (`uv run pytest`) takes a few minutes and needs Linux with `bubblewrap` and
unprivileged user namespaces; without them some tests are skipped locally and CI, which allows
no skip, is authoritative. The website preview has [its own instructions](website/README.md).

## Pull requests

Draft first, one bounded change, tests with behaviour changes, no new dependency without
authorization. State what was run, what was not and what remains unknown.
