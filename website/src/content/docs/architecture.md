---
title: Architecture
description: Local-first, provider-neutral architecture of the KARASU Agentic Engineering Workspace.
---

KARASU is structured as a local-first Python (`3.11+`) + Textual (`8.x`) terminal application with strict separation between UI presentation, domain contracts, local persistence, and native CLI provider adapters.

## Core Layers

- **Workspace UI (`ui/`):** Keyboard-first Textual application supporting **Dual**, **Quad**, and **Focus** layouts across Execution, Planning, Workspace, and Environment panes, with truthful 6-state crow indicators.
- **Application & Domain (`app/`, `domain/`):** Mission proposals, scope revisions, explicit Gate 1 (authorization) and Gate 2 (acceptance) transitions, and restart-safe local JSON state outside the target repository (`$XDG_STATE_HOME/karusu`).
- **Provider Adapters (`providers/`):** Provider-neutral planning/execution interfaces isolating native CLI execution behind `bubblewrap` sandboxing and strict output validation (`Claude Code` narrowly qualified for tool-less live planning; `Codex` offline adapter implemented and disabled by default).
- **Governed Attempt Foundation (`ADR-008`):** Offline verification bridge designed to pair with deterministic post-execution verification ([KUWAKEN](https://github.com/mmontielpz/kuwaken)) — currently offline-validated with test providers only.

## Architecture Decision Records

Full architectural rationale is preserved in the repository under [`docs/architecture/`](https://github.com/mmontielpz/karasu/tree/main/docs/architecture):

- `ADR-001` — MVP Foundation
- `ADR-002` — Domain Contracts & Persistence
- `ADR-003` — Provider Foundation
- `ADR-004` — Claude Code Planning & Sandbox Limits
- `ADR-005` & `ADR-006` — Visual Identity & Canonical Branding
- `ADR-007` — Interactive Workspace
- `ADR-008` — Governed Attempt Foundation
- `ADR-009` — Provider-Agnostic Resource Management
