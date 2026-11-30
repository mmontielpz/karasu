# Product Vision

**KARUSU: Your Agentic Development Workspace.**

An open-source, local-first, provider-agnostic Agentic Development Environment focused on
efficient engineering workflows and minimal cognitive load.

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
| Local-first | KARUSU keeps its state on the user's machine and needs no KARUSU cloud service. A chosen provider may still call its own service. |
| Provider-agnostic | Core behavior does not depend on one vendor. Claude Code and Codex are in the MVP, Claude Code first. AGY is deferred until those two interoperate; KERN comes later. |
| Low cognitive load | Show what needs attention; keep the rest one keystroke away. |
| Governed | AI-SDLC Lite: bounded scope, observable execution, verified outcomes. |

## MVP non-goals

- Cloud infrastructure or microservices.
- A custom inference engine.
- Dependence on the complete T-Runtime.
- Providers other than Claude Code and Codex.
