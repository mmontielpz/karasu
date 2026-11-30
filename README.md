# KARUSU

![KARUSU: Your Agentic Development Workspace.](assets/canonical/brand/readme-header.png)

**Your Agentic Development Workspace.**

An open-source, local-first, provider-agnostic Agentic Development Environment focused on
efficient engineering workflows and minimal cognitive load.

> **Status: pre-alpha.** The package, a minimal CLI, domain contracts, local persistence, a
> provider contract, a Claude Code planning adapter and the visual identity exist. The adapter
> is tested offline only and **live dispatch is disabled**. There is no workspace UI yet.
>
> **License: none granted yet.** Apache-2.0 is proposed and awaits owner authorization. The
> repository is private; "open-source" describes the intended product, not its current terms.

## Requirements

- [uv](https://docs.astral.sh/uv/)
- Python 3.11 or newer (development default: 3.12)

## Quick start

```sh
uv sync
uv run karusu --version
uv run karusu --help
```

## Visual identity

The owner's branding reference is the visual authority. The terminal raven adapted from it
awaits visual acceptance: see the [asset gallery](assets/README.md), or run:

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
| [Design system](docs/product/DESIGN_SYSTEM.md) | How it looks and behaves |
| [Asset provenance](docs/product/ASSET_PROVENANCE.md) | Where artwork comes from |
| [Workspace requirements](docs/product/WORKSPACE_REQUIREMENTS.md) | Dual, Quad and Focus layouts to come |
| [Architecture](docs/architecture/ARCHITECTURE.md) | How it is structured |
| [ADR-001](docs/architecture/ADR-001-MVP-FOUNDATION.md) | Why the MVP is built this way |
| [ADR-002](docs/architecture/ADR-002-DOMAIN-AND-PERSISTENCE.md) | Domain contracts, persistence and limits |
| [ADR-003](docs/architecture/ADR-003-PROVIDER-FOUNDATION.md) | Provider contract, dispatch and refinements |
| [ADR-004](docs/architecture/ADR-004-CLAUDE-CODE-PLANNING.md) | Claude Code adapter, safety and live readiness |
| [ADR-005](docs/architecture/ADR-005-VISUAL-IDENTITY.md) | Visual identity and presentation layers |
| [ADR-006](docs/architecture/ADR-006-CANONICAL-BRANDING.md) | Canonical artwork and state mapping |
| [Reuse assessment](docs/architecture/REUSE_ASSESSMENT.md) | What earlier implementations offer |
| [Reuse manifest](docs/architecture/REUSE_MANIFEST.md) | Where external code may come from |
| [Roadmap](docs/ROADMAP.md) | What happens next |
| [AGENTS.md](AGENTS.md) | Rules for contributors and coding agents |
