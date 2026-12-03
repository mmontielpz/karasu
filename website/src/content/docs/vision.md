---
title: Vision
description: Long-term product direction for KARASU — clearly separated from current pre-alpha capabilities.
---

> **Your terminal. Your agents. Your workspace.**

KARASU aims to become a local-first, provider-agnostic **Agentic Engineering Workspace** where engineers plan, authorize, observe, and verify work performed with native AI coding agents — achieving maximum reliable autonomy with minimum necessary human intervention.

:::note[Direction, Not Demonstrated Capability]
The vision and autonomy levels below describe long-term direction. Today (`0.1.0.dev0`), execution in the workspace is **simulated** and **no autonomy level (`L1`–`L5`) has been demonstrated**.
:::

## Design Pillars

- **Terminal-first & local-first:** No mandatory cloud control plane, database, or proprietary IDE lock-in.
- **Provider-agnostic by design:** Native CLI providers (`Claude Code`, `Codex`, `Antigravity`, `GitHub Copilot CLI`) behind explicit capability qualification rather than opaque API wrappers.
- **Human-governed by default:** Explicit scope authorization (`Gate 1`) and exact-SHA evidence acceptance (`Gate 2`) remain first-class controls.
- **Deterministic verification:** Pair agent execution with offline post-execution verification ([KUWAKEN](https://github.com/mmontielpz/kuwaken)) rather than trusting model self-reports.

Full vision document: [docs/product/PRODUCT_VISION.md](https://github.com/mmontielpz/karasu/blob/main/docs/product/PRODUCT_VISION.md).
