# Product Vision

**KARUSU: Your Agentic Development Workspace.**

**Focus on what to build. KARUSU handles how.**

**Provider-Agnostic by Design.** A direction, not yet a capability.

KARUSU is an **Intelligent Engineering Workspace**: open-source and local-first by intent,
built for efficient, governed engineering with minimal cognitive load.

Empower individuals and engineering teams to build, evolve and maintain software products
through efficient, governed, adaptive and increasingly autonomous AI engineering.

**North Star: maximum reliable autonomy, minimum necessary intervention.**

This page describes direction. What exists today is stated in the
[README](../../README.md) and the [roadmap](../ROADMAP.md).

## Strategic direction

1. **Claude Code first.** The Codex runtime adapter comes before write execution and the
   Operational MVP, whose qualifying mission still needs only Claude Code.
2. **Engineering continuity now.** Building KARUSU must not stop when one commercial provider
   runs out of quota: other coding agents are qualified to work on it under the same
   governance, and Codex, then AGY, follow as runtime providers
   ([roadmap](../ROADMAP.md#engineering-continuity-priority-owner-2026-12-01)).
3. **Product engineering.** TAKO is the first strategic product to be developed through
   KARUSU.
4. **Provider-Agnostic engineering**, reached progressively. Mission state and handoffs stay
   portable. Agents that *build* KARUSU and providers KARUSU *orchestrates* are qualified
   separately.
5. **Invisible Intelligence Management.** KARUSU progressively handles context, sessions,
   tokens and quota within authorized boundaries, so people need no provider commands
   ([roadmap](../ROADMAP.md#invisible-intelligence-management),
   [ADR-009](../architecture/ADR-009-PROVIDER-AGNOSTIC-RESOURCE-MANAGEMENT.md)).

KARUSU evolves through real product development and observed developer experience needs. Real
engineering work is the source of priorities: observations, quality outcomes, resource usage,
human interventions, failures and rework. Improvements are claimed only when measured.

## Core experience

One workspace, two complementary sides:

| Left: execution | Right: planning |
| --- | --- |
| Agent execution | Conversational planning |
| Missions | Analysis and requirements |
| Activity | Architecture |
| Results | Backlog and decisions |

- Planning and execution run in **independent sessions**.
- They share **persistent engineering context** only through **explicit contracts**.
- Interaction is **keyboard-first**, with **progressive disclosure** of detail.
- Layouts: Dual by default, Quad and Focus
  ([workspace requirements](WORKSPACE_REQUIREMENTS.md)).
- Identity: Obsidian Rose palette and the KARUSU pixel-art raven
  (see the [design system](DESIGN_SYSTEM.md)).

## Principles

| Principle | Meaning |
| --- | --- |
| Product-driven engineering | Real product needs decide what is built next. |
| Engineering excellence | AI-SDLC Lite: bounded scope, observable execution, verified outcomes. |
| Developer experience first | Show what needs attention; keep the rest one keystroke away. |
| Progressive autonomy | Autonomy widens only as evidence of reliability accumulates. |
| Minimum sufficient intelligence | Use no more model, context or process than the work needs. |
| Experience-driven improvement | Change KARUSU in response to what real use shows. |
| Provider-Agnostic | Reached progressively. Today the product depends on one provider; core contracts stay vendor-neutral and work can resume from the repository. |
| Local-first engineering | KARUSU keeps its state on the user's machine and needs no KARUSU cloud service. A chosen provider may still call its own service. |
| Human authority | People authorize scope and accept results. A passing check grants neither. |

## Capability generations

Strategic groups of capability. They are not release version numbers.

| Generation | Capability |
| --- | --- |
| G0 | Governance foundation |
| G1 | Claude Code native engineering |
| G2 | Product engineering and developer experience, starting with TAKO |
| G3 | Claude Code and Codex collaboration |
| G4 | Multi-provider engineering, including AGY |
| G5 | Hybrid cloud and local model execution |
| G6 | Provider-Agnostic engineering capabilities, with potential KERN interoperability |
| G7 | Adaptive autonomous engineering |

Existing missions are mapped to generations in the [roadmap](../ROADMAP.md).

## Autonomy levels

Autonomy is how much engineering work proceeds reliably without human intervention. It is
separate from the number of providers and from model independence.

| Level | Name |
| --- | --- |
| L0 | Manual engineering |
| L1 | AI-assisted engineering |
| L2 | Delegated engineering |
| L3 | Autonomous Engineering (governed): the Operational MVP target |
| L4 | Autonomous Engineering Teams: the long-term product vision |
| L5 | Adaptive Engineering Teams: an advanced horizon |
| L6 | Autonomous Organizational AI: **outside KARUSU's product scope** |

The owner set these targets on 2026-12-01. The immediate one is demonstrated **L3 with
Claude Code**.
**KARUSU has not achieved L3**: execution is simulated, and live use is limited to
narrowly validated tool-free planning. The first
operational confidence criteria for L3 are
[Milestone C](../ROADMAP.md#adoption-milestones).

## MVP non-goals

- Cloud infrastructure or microservices.
- A custom inference engine.
- Dependence on the complete T-Runtime.
- Providers other than Claude Code as a condition of the Operational MVP.
- Hybrid or local model execution.
