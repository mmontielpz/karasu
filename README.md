# KARASU

![KARASU — Your terminal. Your agents. Your workspace.](docs/engineering/karasu-readme-header.png)

[![CI](https://github.com/mmontielpz/karasu/actions/workflows/ci.yml/badge.svg)](https://github.com/mmontielpz/karasu/actions/workflows/ci.yml)
[![License: Apache-2.0](https://img.shields.io/badge/License-Apache--2.0-blue.svg)](LICENSE)

**Your terminal. Your agents. Your workspace.**

A local-first **Agentic Engineering Workspace** for engineering with native AI coding agents. Provider-agnostic by design.

> [!WARNING]
> **Experimental / Pre-Alpha (`0.1.0.dev0`).** Not production ready. Execution in the workspace is **simulated** and no autonomy level (`L1`–`L5`) has been demonstrated. Source distribution only (no PyPI package published).

[Website](https://mmontielpz.github.io/karasu/) · [Quickstart](https://mmontielpz.github.io/karasu/getting-started/) · [Capabilities & Status](https://mmontielpz.github.io/karasu/status/) · [Providers](https://mmontielpz.github.io/karasu/providers/) · [Architecture](https://mmontielpz.github.io/karasu/architecture/) · [Roadmap](docs/ROADMAP.md) · [Brand Assets](https://mmontielpz.github.io/karasu/brand/)

---

## Why KARASU

Working with native AI coding agents across terminal sessions often fragments planning, scope boundaries, execution status, and human review across disconnected shells.

KARASU brings those concerns into one keyboard-first, local-first terminal workspace:

- **Terminal-first, multi-pane workspace:** Switch seamlessly between **Dual** (`F2`), **Quad** (`F3`), and **Focus** (`F4`) layouts across Execution, Planning, Workspace, and Environment panes.
- **Explicit human gates:** Scope authorization (`Gate 1`) and result acceptance (`Gate 2`) are first-class workspace actions — simulated partial results can never be accepted as `PASS`.
- **Native CLI providers only:** Designed around your installed native coding-agent CLIs with their own sign-in — no direct model APIs, API keys, or commercial inference SDKs.
- **Local persistent state outside your repo:** Conversations, proposals, and workspace state are stored under `$XDG_STATE_HOME/karusu` (or `--state-dir`), keeping target repositories clean.

## How KARASU Works

```text
1. Inspect    → Read-only repository, branch, commit, and file preview inside the terminal workspace
2. Plan       → Simulated planner by default, or optional narrowly qualified live Claude Code planning (--live-planning)
3. Authorize  → Human reviews bounded mission proposal and explicitly authorizes scope (Gate 1)
4. Review     → Observe execution events, inspect evidence references, and accept or reject results (Gate 2)
```

## Verified Engineering Evidence

Capabilities are classified honestly by what has actually been demonstrated vs. simulated or planned:

| Capability | Classification | Observed Evidence & Limits |
| --- | --- | --- |
| Local Textual TUI workspace (`Dual`, `Quad`, `Focus` layouts) | **`DEMONSTRATED`** | Headless Textual screenshots (`docs/product/reviews/karusu-008/`) and automated UI tests on Linux |
| Read-only repository inspection & local persistent state | **`DEMONSTRATED`** | Automated domain, persistence, and restart-recovery tests on Linux |
| Planning & execution loop (default mode) | **`SIMULATED`** | Simulated planner and executor; simulated results are partial and cannot be accepted |
| Live planning with Claude Code (`--live-planning`, no tools) | **`EXPERIMENTAL`** | Off by default; narrowly validated once on Linux x86-64 (`Claude Code 2.1.333`, `KARUSU-009-CLI` / `KARUSU-010`) |
| Offline governed mission attempt foundation (`ADR-008`) | **`OFFLINE_VALIDATED`** | Verified offline with test providers only; not wired to interactive workspace execution |
| Codex CLI planning adapter (`0.172.0`) | **`OFFLINE_VALIDATED`** | Offline adapter implemented; disabled by default pending live qualification |
| macOS & Windows support | **`NOT_TESTED`** | Linux is the only tested platform (`bubblewrap` required for live planning sandbox) |
| Governed live write execution, Antigravity/Copilot adapters, autonomy `L3`–`L5` | **`PLANNED`** | Roadmap direction only; not implemented |

## Install from Source

Requires [uv](https://docs.astral.sh/uv/) and Python `3.11+` (development default: `3.12`) on Linux. There is no PyPI package.

```sh
git clone https://github.com/mmontielpz/karasu.git && cd karasu
uv sync --locked
uv run karasu --version
```

*(The legacy CLI alias `karusu` and internal Python package `karusu` remain available for backward compatibility with existing scripts and local state.)*

## Minimal Usage Example

Launch the local workspace against the current Git repository or any target directory:

```sh
uv run karasu                      # open workspace for the current Git repository
uv run karasu --workspace DIR      # open workspace for another repository
uv run karasu --live-planning      # enable optional narrowly validated live Claude Code planning
uv run karasu --help
```

| Keys | Action |
| --- | --- |
| `F2` `F3` `F4` | Switch layout: Dual, Quad, Focus |
| `F5` `F6` `F7` `F8` | Focus pane: Execution, Planning, Workspace, Environment |
| `Enter`, `Ctrl+J`, `Esc` | In Planning: send, newline, cancel request |
| `Ctrl+N` | In Planning: propose a bounded mission |
| `a`, `r`, `x`, `y`, `n` | In Execution: authorize, run, stop, accept, reject |
| `Ctrl+T`, `v` | Check processes after unconfirmed cleanup; switch activity pane |
| `F1`, `Ctrl+Q` | All keyboard shortcuts, quit |

State is stored outside your repository under `$XDG_STATE_HOME/karusu` or `~/.local/state/karusu` (`--state-dir` overrides it).

## Honest Limitations & Non-Goals

- **Not production ready (`0.1.0.dev0`):** Execution is simulated; no autonomous engineering level is claimed.
- **No direct model APIs or API keys:** KARASU integrates exclusively with native CLI providers; sign-in and billing belong to each provider's native tool.
- **No live write execution:** Live Claude Code planning runs without tools inside a `bubblewrap` sandbox without mounting the repository.
- **Linux only today:** macOS and Windows are untested.
- **Pre-release provenance:** Historical pre-release `v0.1.0.dev0` remains preserved under [docs/releases/v0.1.0.dev0.md](docs/releases/v0.1.0.dev0.md).

## Provider Compatibility & Qualification

| Provider | Scope | Qualified Build | Status |
| --- | --- | --- | --- |
| **Claude Code** | Live planning without tools (`--live-planning`) | `2.1.333` (Linux x86-64, SHA-256 pinned) | **`EXPERIMENTAL`** — Narrowly validated (`KARUSU-009-CLI` / `KARUSU-010`) |
| **Claude Code** | Repo read/write or command execution | None | **`NOT_TESTED`** / Not qualified |
| **Codex CLI** | Planning without tools | `0.172.0` (offline only) | **`OFFLINE_VALIDATED`** — Disabled by default pending live qualification |
| **Antigravity / GitHub Copilot CLI** | Runtime adapter | None | **`PLANNED`** — Not implemented |

Full details and sandbox limits: [docs/product/PROVIDERS.md](docs/product/PROVIDERS.md).

## Documentation Map

- **Product & Design:** [Product Vision](docs/product/PRODUCT_VISION.md) · [Provider Operation](docs/product/PROVIDERS.md) · [Design System](docs/product/DESIGN_SYSTEM.md) · [Workspace Screenshots](docs/product/reviews/karusu-008/README.md) · [Workspace Requirements](docs/product/WORKSPACE_REQUIREMENTS.md) · [Asset Provenance](docs/product/ASSET_PROVENANCE.md) · [Brand Gallery](assets/README.md)
- **Architecture & Decisions:** [Architecture Overview](docs/architecture/ARCHITECTURE.md) · [ADRs (001–009)](docs/architecture/) · [Reuse Assessment](docs/architecture/REUSE_ASSESSMENT.md) · [Reuse Manifest](docs/architecture/REUSE_MANIFEST.md)
- **Engineering & Releases:** [Roadmap](docs/ROADMAP.md) · [OSS Readiness](docs/engineering/OSS_READINESS.md) · [Publication Record](docs/engineering/PUBLICATION.md) · [Release Notes (`v0.1.0.dev0`)](docs/releases/v0.1.0.dev0.md) · [Website Sources](website/README.md)
- **Development Checks:** `uv run pytest` · `uv run ruff check .` · `uv run ruff format --check .` · `sh .github/screen.sh`

## Contributing, Security, Citation & License

- **Contributing:** [CONTRIBUTING.md](CONTRIBUTING.md) · [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) · [AGENTS.md](AGENTS.md) · [CHANGELOG.md](CHANGELOG.md)
- **Security:** Report vulnerabilities privately via [SECURITY.md](SECURITY.md)
- **Citation:** Cite exact commit/version via [CITATION.cff](CITATION.cff)
- **License & Branding:** Code and documentation are licensed under [Apache-2.0](LICENSE) ([NOTICE](NOTICE)). The KARASU / legacy KARUSU names, logos, pixel-art crow mascot, and brand artwork are **not** Apache-2.0; see [BRANDING.md](BRANDING.md). Third-party product names belong to their respective owners; no affiliation or endorsement is implied.
