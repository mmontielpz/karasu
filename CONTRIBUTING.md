# Contributing

KARUSU is experimental, with one maintainer. Contributions are welcome through **pull
requests**, reviewed by the maintainer, with CI passing. There is no promised response time.

## Before you start

Open an issue for anything beyond a small fix, so scope can be agreed first. Report
vulnerabilities [privately](SECURITY.md), not in an issue.

## Set up

```sh
git clone https://github.com/mmontielpz/karusu.git && cd karusu
uv sync --locked
git config core.hooksPath .githooks
uv run pytest -m "not slow"
uv run ruff check . && uv run ruff format --check .
sh .github/screen.sh
```

The full suite (`uv run pytest`) takes a few minutes and needs Linux with `bubblewrap` and
unprivileged user namespaces; without them some tests are skipped locally. CI, which allows no
skip, is authoritative. The website has [its own instructions](website/README.md).

## Pull requests

- One bounded change; tests with behaviour changes.
- No new dependency without prior agreement.
- State what you ran, what you did not and what remains unknown.
- Disclose substantial AI assistance. You remain responsible for what you submit.
- Include no secrets, personal data or material you have no right to share.

[AGENTS.md](AGENTS.md) holds the working rules for maintainers and coding agents. You do
**not** need the AI-SDLC Lite verifier it describes; the maintainer runs it.

## Licensing of contributions

Unless you state otherwise, a contribution you submit is licensed under
[Apache-2.0](LICENSE), as section 5 of that license describes, and you confirm you have the
right to submit it. The [brand assets](BRANDING.md) are not open to outside changes.
