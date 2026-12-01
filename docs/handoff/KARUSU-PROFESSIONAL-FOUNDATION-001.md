# Handoff: KARUSU-PROFESSIONAL-FOUNDATION-001

State read on 2026-12-01 UTC. **Not a mission brief: it authorizes nothing.** Git and GitHub
are authoritative if they differ from this page.

## Canonical repository and accepted baseline

- `mmontielpz/karusu`, private. Baseline: `main` at
  `1eeb784b6333f46221f22eeec1540ac0ca289c16` (PR #3). CI there: 1201 passed, none skipped.
- Last accepted revisions: `05527e0` (KARUSU-010, merged `dc268ab`) and `cdd6c85`
  (requirements, merged `1eeb784`).
- Rules: [AGENTS.md](../../AGENTS.md). Method: AI-SDLC Lite `2.0.0.dev2`
  ([pin](../architecture/REUSE_MANIFEST.md)). Two gates; `PASS` required for ordinary
  acceptance.

## Pull requests, branches and local divergence

- Open: draft **PR #1** (`work/ci-001` into `preserve/karusu-010`), superseded; its commits
  are on `main`.
- Branches `preserve/main-115f992`, `preserve/karusu-010`, `work/ci-001`,
  `work/karusu-010-closure` and `work/product-requirements-001` are all contained in `main`.
  Retained; deletion needs authorization. This page and the roadmap
  updates are on `work/professional-foundation-handoff`, unmerged.

| Local clone (owner's machine) | State | Remote |
| --- | --- | --- |
| `karusu` (original) | `115f992`, 11 behind, 24 uncommitted paths | origin |
| `karusu-r3` | `115f992`, 35 uncommitted paths | none |
| `karusu-r4` | `115f992`, 44 uncommitted paths | none |
| `karusu-010-closure` | clean working clone used since closure | origin |

The three uncommitted work trees equal trees `40ad7d5`, `42d9197` and `26f0396`, which are
preserved in `preserve/karusu-010`. **Discard nothing without authorization.** Start new work
from a fresh checkout of `main`.

## Vision, roadmap and backlog

- [Product vision](../product/PRODUCT_VISION.md),
  [workspace requirements](../product/WORKSPACE_REQUIREMENTS.md).
- [Roadmap](../ROADMAP.md): approved stage order, milestones A to D, deviations, backlog.
- Owner direction: conversation-first requirements DX-21 to DX-30. Not authorized.
- **In this mission's scope** (owner, 2026-12-01): the
  [continuity priority](../ROADMAP.md#engineering-continuity-priority-owner-2026-12-01),
  Provider-Agnostic terminology and
  [resource management](../ROADMAP.md#intelligent-resource-management) updates, drafted on
  this branch and unaccepted. ADR-001 keeps its original wording. Scope also covers
  repository governance, GitHub Flow, engineering quality, OSS readiness, branding, official
  website, product documentation and architecture; nothing authorizes publication. External
  [provider qualification and startup](ENGINEERING-PROVIDERS.md).
- Current capability: [README](../../README.md), [providers](../product/PROVIDERS.md).

Stale on `main`, worth correcting early (the *Current* table is corrected on this branch):
*Owner decisions pending* lists some items since
decided (a live qualification, pushes, CI); the older *Proposed sequence* sits beside the newer
approved direction; `--live-planning` help text still says "not yet validated".

## Governance and engineering quality

| Area | State |
| --- | --- |
| `main` protection | **None** server-side; enforcement needs a paid plan or public visibility. `.githooks/pre-push` is a local guard, enabled per clone |
| Merges | Draft PR, exact-SHA guarded merge; branches not auto-deleted |
| CI | [One workflow](../../.github/workflows/ci.yml), full suite on every push, no skips allowed; about 4-6 minutes |
| Tests | Fast tier about 10 s (`-m "not slow"`); impact table in AGENTS.md; no coverage tool |
| Releases | No tags or releases |
| Architecture | [Boundaries](../architecture/ARCHITECTURE.md) enforced by tests. Observed debt, from a private audit before KARUSU-010 merged: a large controller and store, event-attribute capacity nearly full, repeated history scans per redraw, tests reaching private members |

## Open-source readiness, branding and website

- No `LICENSE`, `CONTRIBUTING`, security policy, code of conduct or citation file on `main`.
  `pyproject.toml` blocks publication to package indexes.
- License choice is the owner's. Artwork provenance is recorded; copyright, license and
  **distribution rights are undetermined**; vector originals are outstanding
  ([provenance](../product/ASSET_PROVENANCE.md)). Private repository upload was approved;
  public distribution was not.
- Branding: [design system](../product/DESIGN_SYSTEM.md),
  [canonical branding](../architecture/ADR-006-CANONICAL-BRANDING.md), `assets/`. Images and
  documents name other private projects; history and screenshots need screening before any
  publication.
- **No website** and no GitHub Pages.
- Publication is [Milestone D](../ROADMAP.md#milestone-d-professional-open-source-publication):
  after Milestones A and B, not started or authorized. A "professional foundation" mission
  that touches publication items must say how it relates to that order.

## Risks and evidence limitations

- KARUSU-010 evidence limits are recorded under
  [Completed](../ROADMAP.md#completed): agent-operated live gate, product-only process check
  there, owner smoke test only within its observed scope, unreviewed review fixes. Open: B-59,
  B-48; process scan and instance claim cover one namespace.
- KARUSU-008 is on `main` but **not accepted**.
- Reviews were AI sessions, not independent people.
- Evidence and recovery packages exist only on the owner's machine; the owner accepted that
  risk and asked for no new packages. A disk loss would lose evidence, not preserved history.
- Housekeeping: a temporary private AI-SDLC Lite test repository awaits manual deletion; some
  AI-SDLC Lite local-only work is not on GitHub.

## Suggested first checks

1. Confirm `main`, open PRs and CI.
2. Agree scope, exclusions and the publication boundary at Gate 1.
3. Capture the baseline before the first tracked change.
