# ADR-001: MVP Foundation

- Date: 2026-11-29
- Mission: KARUSU-003
- Status: **Accepted**, except licensing, which is **Proposed**; decision 7 is
  [amended](#amendment-karusu-008b)

## Context

KARUSU needs a small, maintainable base for a terminal workspace that drives coding agents,
without inheriting the weight or provenance risk of earlier systems.

## Decisions set by the owner

1. KARUSU is an independent product with its own repository, initially private on GitHub.
2. The MVP uses Python and Textual, with uv for environments and dependencies.
3. It is a modular monolith: no cloud infrastructure, microservices or custom inference.
4. T-Platform components may be reused selectively, only after provenance authorization.
5. TAKO provider and safety patterns are adapted.
6. There is no dependency on the complete T-Runtime.
7. Claude Code is the first provider; Codex and KERN integration come later.

## Implementation choices (KARUSU-003)

| Choice | Reason |
| --- | --- |
| Python `>=3.11` | Textual 8.2.8 declares `>=3.9,<4.0`. The floor drops releases that are end-of-life (3.9, 3.10) and includes `tomllib`. Verified on 3.11 to 3.14. |
| Development default 3.12 | Mid-range of the verified versions. |
| `textual>=8.2,<9` | Current major; the upper bound makes major upgrades deliberate. |
| `uv_build` backend, `src/` layout | Matches the uv toolchain; tests run against the installed package. |
| `argparse` | Two flags do not justify a CLI dependency. |
| pytest and Ruff | Minimal test, lint and format coverage. No type checker yet. |

## Licensing (proposed)

Apache-2.0 is proposed. Until the owner authorizes it, there is no `LICENSE` file, no
license metadata, and the `Private :: Do Not Upload` classifier blocks PyPI publication.

## Consequences

- One package and one process keep installation and debugging simple.
- Boundaries are conventions until code and import checks enforce them.
- Provider neutrality must be proven when a second provider arrives.
- Reuse is blocked until the [reuse manifest](REUSE_MANIFEST.md) requirements are met.

## Amendment (KARUSU-008B)

Owner decisions of 2026-11-30 (KARUSU-CHECKPOINT-001 and the KARUSU-008B authorization)
replace decision 7:

- Claude Code and Codex are both in the MVP scope. Claude Code remains first.
- AGY is deferred until Claude Code and Codex interoperability is established.
- KERN integration comes later.

This changes scope only. No Codex adapter exists, and live dispatch stays disabled.
