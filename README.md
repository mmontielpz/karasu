# KARUSU

![KARUSU: Your Agentic Development Workspace.](assets/canonical/brand/readme-header.png)

**Your Agentic Development Workspace.**

Focus on what to build. KARUSU handles how.

KARUSU is an **Intelligent Engineering Workspace**: open-source and local-first by intent,
built for efficient, governed engineering with minimal cognitive load. The goal is maximum
reliable autonomy with minimum necessary intervention.

The architecture is **Provider-Agnostic** by direction, reached progressively. Today the only
live provider is Claude Code, for planning; a Codex adapter comes before write execution and
the Operational MVP ([roadmap](docs/ROADMAP.md),
[product vision](docs/product/PRODUCT_VISION.md)).

> **Status: pre-alpha.** Execution is **simulated** and your repository is only read. Planning
> is simulated by default. A **live Claude Code planner without tools** is **disabled unless
> you start with `--live-planning`**, and each request is confirmed ([provider operation](docs/product/PROVIDERS.md)). Its
> configuration was qualified outside the product, and the product path was validated once
> within a narrow scope ([roadmap](docs/ROADMAP.md#completed)). A verified
> mission attempt is proven offline with test providers
> ([ADR-008](docs/architecture/ADR-008-GOVERNED-ATTEMPT.md)); the workspace cannot run it.
> Autonomous engineering is a target, not a current capability.
>
> **License: none granted yet.** Apache-2.0 is proposed and awaits owner authorization. The
> repository is private; "open-source" describes the intended product, not its current terms.

## Requirements

- [uv](https://docs.astral.sh/uv/)
- Python 3.11 or newer (development default: 3.12)

## Quick start

```sh
uv sync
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
| [Readiness](docs/engineering/OSS_READINESS.md) | Open-source readiness and publication blockers |
| [Contributing](CONTRIBUTING.md), [security](SECURITY.md) | Set-up, rules and security limits |
| [Website preview](website/README.md) | Undeployed Astro/Starlight preview |
