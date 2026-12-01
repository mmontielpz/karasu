# KARUSU

![KARUSU: Your Agentic Development Workspace.](assets/canonical/brand/readme-header.png)

[![CI](https://github.com/mmontielpz/karusu/actions/workflows/ci.yml/badge.svg)](https://github.com/mmontielpz/karusu/actions/workflows/ci.yml)

**Your Agentic Development Workspace.**

Focus on what to build. KARUSU handles how. **Provider-Agnostic by Design.** Maximum reliable
autonomy, minimum necessary intervention.

> [!WARNING]
> **Experimental / Pre-alpha (`0.1.0.dev0`).** Not production ready. Execution is
> **simulated**. No autonomy level has been demonstrated. The lines above state the
> direction; the table below states what exists.

| Today | Roadmap, not implemented |
| --- | --- |
| Terminal workspace with local state | Codex, then AGY runtime adapters |
| Read-only inspection of your repository | Automatic context, quota and session management |
| Simulated planner and executor | Governed write execution and recovery |
| Optional live **planning** with Claude Code, without tools | Operational MVP: Autonomous Engineering (L3) |
| Verified mission attempt, offline with test providers only | Agent teams (L4, L5) |

Live planning is **off unless you start with `--live-planning`**, each request is confirmed,
and it supports one exact CLI build, validated once within a narrow scope
([provider operation](docs/product/PROVIDERS.md), [roadmap](docs/ROADMAP.md#completed)). A
verified mission attempt ([ADR-008](docs/architecture/ADR-008-GOVERNED-ATTEMPT.md)) cannot be
run from the workspace. More: [product vision](docs/product/PRODUCT_VISION.md),
[release notes](docs/releases/v0.1.0.dev0.md).

[Website](https://mmontielpz.github.io/karusu/) · [Pre-release `v0.1.0.dev0`](https://github.com/mmontielpz/karusu/releases/tag/v0.1.0.dev0)

## Requirements

- [uv](https://docs.astral.sh/uv/)
- Python 3.11 or newer (development default: 3.12)

## Quick start

From source; there is no PyPI package.

```sh
git clone https://github.com/mmontielpz/karusu.git && cd karusu
uv sync --locked
uv run karusu                      # the workspace of the current Git repository
uv run karusu --workspace DIR      # another repository
uv run karusu --live-planning      # offer the live planner (narrowly validated)
uv run karusu --help
```

| Keys | Do |
| --- | --- |
| `F2` `F3` `F4` | Dual, Quad, Focus |
| `F5` `F6` `F7` `F8` | Execution, Planning, Workspace, Environment |
| `Enter`, `Ctrl+J`, `Esc` | In Planning: send, new line, cancel the request |
| `Ctrl+T`, `v` | Check processes after an unconfirmed cleanup; switch the activity pane |
| `Ctrl+N` | In Planning: propose a mission |
| `a`, `r`, `x`, `y`, `n` | In Execution: authorize, run, stop, accept, reject |
| `F1`, `Ctrl+Q` | All keys, quit |

Only a passing result can be accepted. Simulated results are partial, so they can only be
rejected or cancelled.

State is kept outside the repository, under `$XDG_STATE_HOME/karusu` or
`~/.local/state/karusu` (`--state-dir` changes it). The planning conversation is saved there.
Linux is the only tested platform.

## Visual identity

The owner's branding reference is the visual authority: see the
[asset gallery](assets/README.md), or run:

```sh
uv run python -m karusu.design show
uv run python -m karusu.ui.preview
```

## Development

```sh
uv run pytest
uv run ruff check .
uv run ruff format --check .
```

## Documentation

| Document | Answers |
| --- | --- |
| [Product vision](docs/product/PRODUCT_VISION.md) | What KARUSU is and why |
| [Provider operation](docs/product/PROVIDERS.md) | Compatibility, sign-in and limits of live providers |
| [Design system](docs/product/DESIGN_SYSTEM.md) | How it looks and behaves |
| [Workspace screenshots](docs/product/reviews/karusu-008/README.md) | What the workspace looks like |
| [Asset provenance](docs/product/ASSET_PROVENANCE.md) | Where artwork comes from |
| [Workspace requirements](docs/product/WORKSPACE_REQUIREMENTS.md) | Dual, Quad and Focus layouts to come |
| [Architecture](docs/architecture/ARCHITECTURE.md) | How it is structured |
| [ADR-001](docs/architecture/ADR-001-MVP-FOUNDATION.md) | Why the MVP is built this way |
| [ADR-002](docs/architecture/ADR-002-DOMAIN-AND-PERSISTENCE.md) | Domain contracts, persistence and limits |
| [ADR-003](docs/architecture/ADR-003-PROVIDER-FOUNDATION.md) | Provider contract, dispatch and refinements |
| [ADR-004](docs/architecture/ADR-004-CLAUDE-CODE-PLANNING.md) | Claude Code adapter, safety and live readiness |
| [ADR-005](docs/architecture/ADR-005-VISUAL-IDENTITY.md) | Visual identity and presentation layers |
| [ADR-006](docs/architecture/ADR-006-CANONICAL-BRANDING.md) | Canonical artwork and state mapping |
| [ADR-007](docs/architecture/ADR-007-WORKSPACE.md) | The interactive workspace |
| [ADR-008](docs/architecture/ADR-008-GOVERNED-ATTEMPT.md) | Attempts verified by AI-SDLC Lite |
| [ADR-009](docs/architecture/ADR-009-PROVIDER-AGNOSTIC-RESOURCE-MANAGEMENT.md) | Provider-Agnostic direction and resource management |
| [Reuse assessment](docs/architecture/REUSE_ASSESSMENT.md) | What earlier implementations offer |
| [Reuse manifest](docs/architecture/REUSE_MANIFEST.md) | Where external code may come from |
| [Roadmap](docs/ROADMAP.md) | What happens next |
| [AGENTS.md](AGENTS.md) | Rules for contributors and coding agents |
| [Readiness](docs/engineering/OSS_READINESS.md) | Open-source readiness and remaining risks |
| [Publication record](docs/engineering/PUBLICATION.md), [clearance](docs/engineering/CLEARANCE.md) | The experimental release and owner decisions |
| [Contributing](CONTRIBUTING.md), [security](SECURITY.md) | Set-up, rules and security limits |
| [Website](https://mmontielpz.github.io/karusu/) | Public site; [sources and checks](website/README.md) |

## Contributing, security and license

[Contributing](CONTRIBUTING.md), [code of conduct](CODE_OF_CONDUCT.md),
[private vulnerability reporting](SECURITY.md), [changelog](CHANGELOG.md).

Code and documentation: [Apache-2.0](LICENSE) ([notice](NOTICE)). The name, logos, mascot,
artwork and sprites are **not** Apache-2.0; see [brand terms](BRANDING.md). Product names of
other companies belong to their owners; no affiliation or endorsement is implied.
