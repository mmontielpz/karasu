---
title: Getting started
description: Run the pre-alpha from a source checkout.
---

You need Linux, Python 3.11 or newer and [uv](https://docs.astral.sh/uv/). KARUSU is
experimental and installed from source; there is no PyPI package.

```sh
git clone https://github.com/mmontielpz/karusu.git && cd karusu
# or the released revision: add --branch v0.1.0.dev0 to git clone
uv sync --locked
uv run karusu
```

Execution is simulated and your repository is only read.

Report problems through
[issues](https://github.com/mmontielpz/karusu/issues), and vulnerabilities
[privately](https://github.com/mmontielpz/karusu/blob/main/SECURITY.md).
