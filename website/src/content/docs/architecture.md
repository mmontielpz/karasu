---
title: Architecture
description: A modular monolith with explicit boundaries.
---

KARUSU is one local Python process with layered boundaries enforced by tests.

```text
CLI ──> UI ──> App ──> Dispatch ──> Storage ──> Domain
                         └──────> Providers ──> Domain
```

- The interface reaches storage and providers only through the application layer.
- Providers sit behind one contract and are reached only through dispatch.
- Vendor tools are used through their own command-line interface and sign-in. KARUSU holds no
  API key.
- State stays on your machine. A provider you choose still calls its own service.
