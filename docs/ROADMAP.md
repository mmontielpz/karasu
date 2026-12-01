# Roadmap

Only completed missions are commitments. Later entries are **proposed**; each needs its own
authorized scope. Direction, capability generations (G0–G7) and autonomy levels are in the
[product vision](product/PRODUCT_VISION.md).

## Completed

| Mission | Outcome | Owner acceptance |
| --- | --- | --- |
| KARUSU-002B | Local preservation of T-Platform source | Reported PASS |
| KARUSU-003 | Repository, package, minimal CLI and foundation documents | Accepted |
| KARUSU-003A | Private GitHub repository created and `main` verified | Accepted |
| KARUSU-004 | Domain contracts and local persistence ([ADR-002](architecture/ADR-002-DOMAIN-AND-PERSISTENCE.md)) | Accepted |
| KARUSU-005 | Reuse assessment, provider contract, fake provider and domain refinements ([ADR-003](architecture/ADR-003-PROVIDER-FOUNDATION.md)) | Accepted for offline development |
| KARUSU-006 | Claude Code read-only planning adapter, offline only ([ADR-004](architecture/ADR-004-CLAUDE-CODE-PLANNING.md)) | Accepted for offline implementation |
| KARUSU-007 | Obsidian Rose tokens, Textual theme, raven candidates and brand assets ([ADR-005](architecture/ADR-005-VISUAL-IDENTITY.md)) | Accepted; its artwork candidates superseded |
| KARUSU-007A | Canonical branding integrated and workspace requirements recorded ([ADR-006](architecture/ADR-006-CANONICAL-BRANDING.md)) | Accepted; visual identity approved |
| KARUSU-008 | Interactive workspace over local state and the simulated provider ([ADR-007](architecture/ADR-007-WORKSPACE.md)) | Pending |
| KARUSU-008A | Independent engineering audit: continue with targeted simplification (report held outside the repository) | Accepted |
| KARUSU-008B (local part) | Documentation alignment and use of the AI-SDLC Lite verifier (local commit `cd42033`) | Accepted |
| Product strategy alignment (not numbered) | Vision, roadmap, backlog and provider scope (local commit `115f992`) | Accepted 2026-12-01 UTC |
| KARUSU-009, narrowed | Live qualification of Claude Code: subscription sign-in, planning without tools, in an external harness ([evidence](product/PROVIDERS.md#qualification-evidence)) | Accepted 2026-12-01 UTC within that scope |
| KARUSU-010, slice 1 | Offline verified attempt ([ADR-008](architecture/ADR-008-GOVERNED-ATTEMPT.md); local commit `9298f8e`) | Accepted 2026-11-30 for the **bounded offline proof of concept only** |
| KARUSU-010 | Tool-free live planning in the workspace with single-use confirmation and proven cleanup; merged as `dc268ab` from accepted `05527e0` (PR #2) | Accepted 2026-12-01, within the scope below |
| KARUSU-PRODUCT-REQUIREMENTS-001 | Conversation-first requirements DX-21 to DX-30 (`cdd6c85`, merged `1eeb784`) | Accepted 2026-12-01 |
| KARUSU-PROFESSIONAL-FOUNDATION-001 | Governance, engineering quality, readiness material, website preview and [ADR-009](architecture/ADR-009-PROVIDER-AGNOSTIC-RESOURCE-MANAGEMENT.md); accepted `da57e81`, merged `1263db3` | Accepted and closed 2026-12-01 |
| KARUSU-EXPERIMENTAL-OSS-LAUNCH-001 | [Public repository](https://github.com/mmontielpz/karusu), [website](https://mmontielpz.github.io/karusu/) and [pre-release](https://github.com/mmontielpz/karusu/releases/tag/v0.1.0.dev0) `v0.1.0.dev0` at `0654996` ([record](engineering/PUBLICATION.md)) | Closed 2026-12-01 within its demonstrated scope; audit PARTIAL; no milestone met |

The slice 1 review was made by a separate session of the same model, not by an independent
human; an earlier review by another agent ended incomplete. Its acceptance covers no live
provider, write-enabled execution, confinement or autonomy level. The limitations in ADR-008
and the findings N1–N5 in the [backlog](#backlog) remain open.

KARUSU-010 evidence, and its limits:

- Offline: CI (1201 tests), a 20-repeat lifecycle campaign and `ai-sdlc verify` PASS on the
  accepted revision.
- Live, by the agent: one completed and one cancelled request, driven headlessly with the
  review step operated by the agent (saved confirmations name a human actor). Process checks
  used KARUSU's own scan.
- Live, owner-reported: a real-terminal planning smoke test, PASS within its observed scope.
  Owner-tested cancellation and persistence are **not** claimed.
- Review: separate-context AI review of R4; its two fixed findings were not reviewed again.
  Open: the added instruction can be sent without expanding it; some invisible characters pass
  the text check; Send is off screen at 40 columns (B-59). B-48 remains.
- R3 and R4 stay as recorded, including their failed gates and deviations. The merge also
  carried earlier history to `main`; it did not accept KARUSU-008.

## Current

| Mission | Scope | Status |
| --- | --- | --- |
| AI-SDLC-LITE-MULTIPROVIDER-QUALIFICATION-001 | Codex CLI and AGY as external engineering providers ([results](handoff/ENGINEERING-PROVIDERS.md)) | Overall **PARTIAL**: Codex PASS within scope; AGY PARTIAL pending paid-credit control. Checkpoint `7689c0b` accepted 2026-12-01 as evidence and roadmap record, not as mission PASS |
| KARUSU-POST-LAUNCH-RECONCILIATION-001 | Reconcile documents with the public launch; documentation only | Gate 1 approved 2026-12-01; Gate 2 pending |

## Adoption milestones

Operational readiness, early adoption and autonomy confidence are separate. None is reached.
Where the tables under [Proposed sequence](#proposed-sequence) differ, the newest dated
direction governs: continuity priority and resource management, then the approved direction;
older tables are history.

## Owner decisions on provider integration

- Providers are integrated through their native CLIs and sign-in only: no API keys, direct
  provider APIs, API billing, credential proxy or credential copying, including in
  experiments.
- Write execution starts as **proposal, then apply**: the provider returns a proposal that
  KARUSU applies and verifies, with the check sandboxed. Native agent tools and autonomous
  execution remain possible later.
- Mandatory execution safety requirements cannot be waived to accelerate adoption.

### Milestone A: operational MVP

The autonomy target is **L3, Autonomous Engineering**; Milestone C holds the confidence
criteria. One successful governed live Claude Code mission in a disposable repository, with:

- enforced execution boundaries;
- Gate 1 and Gate 2 integrity;
- automated verification;
- persisted results and evidence;
- safe process cancellation and recovery;
- an explicit provider commit policy;
- minimum sufficient [resource management](#invisible-intelligence-management);
- no unresolved critical live-execution blocker.

### Milestone B: TAKO early adoption

Supervised, low-risk TAKO engineering, after Milestone A, with:

- a verified repository backup;
- a TAKO-specific preflight;
- explicit owner authorization, including any change to TAKO;
- project selection and mission execution through KARUSU;
- safe recovery and cancellation already demonstrated;
- direct Claude Code as the fallback;
- measurement and observation records.

Full L3 repeatability is **not** required first. Safety requirements are not reduced.

The preflight is proposed to cover a clean working tree, the check command, expected ignored
outputs, Git configuration the verifier accepts and secrets exposure. A mission record is
proposed to hold time, model, tokens or `UNKNOWN`, human interventions, failures, rework,
outcome and owner decision. TAKO has not been inspected for this plan.

### Milestone C: L3 operational confidence

- Three consecutive successful autonomous missions within approved boundaries, with no human
  intervention between Gate 1 and Gate 2.
- Restart recovery and clean cancellation, each demonstrated in a separate applicable
  scenario.
- A cancelled attempt never counts as a successful mission.

These are initial operational confidence criteria, not scientific qualification or
production certification.

### Experimental open-source launch

**CLOSED 2026-12-01**, before the Operational MVP: this repository was published with its
history as an **Experimental / Pre-alpha** pre-release (`0.1.0.dev0`), under Apache-2.0 with
separate [brand terms](../BRANDING.md). It claims no production readiness and no demonstrated
autonomy, and meets no milestone. [Repository](https://github.com/mmontielpz/karusu), [website](https://mmontielpz.github.io/karusu/),
[pre-release](https://github.com/mmontielpz/karusu/releases/tag/v0.1.0.dev0); [readiness and remaining risks](engineering/OSS_READINESS.md),
[publication record](engineering/PUBLICATION.md). Further releases need authorization.

### Milestone D: Professional Open Source Publication

The later **stable release**, scheduled after the owner's acceptance of the Operational MVP
(Milestone A) **and** the initial TAKO pilot (Milestone B), with their validation
requirements. It reuses the publication practices of AI-SDLC Lite and TAKO and covers stable
distribution, documentation, governance and release quality. Not started.

## Proposed sequence

Missions group related backlog entries. Each needs its own authorization.

| Order | Mission | Epics | Leads to |
| --- | --- | --- | --- |
| 1 | Protect unpublished history and evidence; settle Claude Code version compatibility, offline | Repository and Evidence Protection; Claude Code Integration | Read-only qualification |
| 2 | KARUSU-009: qualify read-only planning on live Claude Code, in a disposable repository, with a decision on OS sandboxing | Claude Code Integration | Write execution |
| 3 | KARUSU-011, first part: write execution with isolation, containment, recovery, commit policy and persisted results; then one governed live write mission | Safe Execution and Recovery; Governed Mission Workspace | Milestone A |
| 4 | KARUSU-010, remainder for the MVP, and KARUSU-012 re-scoped to TAKO adoption: run and accept in the workspace, project selection, preflight, measurement | Governed Mission Workspace; TAKO Adoption | Milestone B |
| 5 | Supervised TAKO work that collects the autonomy evidence | Engineering and Developer Experience | Milestone C |

KARUSU-013 (UX and visual refinement) follows observed developer experience needs.

The continuity priority below reorders provider work in this older table.

Standing conditions: AI-SDLC Lite stays frozen except for separately authorized critical
corrections. A provider version is a compatibility condition; supported versions are widened
only with recorded evidence.

### Engineering continuity priority (owner, 2026-12-01)

Work must continue when any commercial provider exhausts its quota. Two roles are kept apart:

| Role | Meaning | Today |
| --- | --- | --- |
| **External engineering provider** | A coding agent used to *build* KARUSU, outside the product, under [AGENTS.md](../AGENTS.md) and AI-SDLC Lite | Claude Code in use; Codex CLI and AGY [narrowly qualified or partial](handoff/ENGINEERING-PROVIDERS.md) |
| **Runtime provider** | A provider KARUSU itself *orchestrates* through an adapter | Claude Code planning only; simulated and test providers |

Qualifying one role qualifies nothing in the other. Both use only native interfaces and
native sign-in: no API keys or direct commercial APIs.

| Order | Step | Entries | Done when |
| --- | --- | --- | --- |
| A | Qualify AI-SDLC Lite dev2 with Codex CLI and AGY as external providers, so AGY can develop KARUSU under the same governance. May precede B when continuity requires it | B-60 | Per provider and version: instructions and Skill load, both gates are respected, one bounded change is verified, and a handoff from another provider is continued. Unmet items are recorded |
| B | **Professional Engineering Foundation**, the next repository milestone (scope in [Current](#current)). Preparation only: publication stays Milestone D | KARUSU-PROFESSIONAL-FOUNDATION-001 | Its Gate 1 sets the criteria |
| C | Native Codex CLI runtime adapter, **before governed write execution and the Operational MVP** | B-34, B-45, B-54 | Qualified for an exact build and use, on the existing provider contract, dispatch, confirmation and cleanup proof |
| D | Qualify, then implement, the AGY runtime adapter | B-34 | As C |

Across A to D:

- **Continuity (B-61):** the repository and recorded state are enough to resume with another
  provider. No chat history or provider session is required.
- **Context, tokens and quota:** [Invisible Intelligence Management](#invisible-intelligence-management).
- **Switching and fallback:** only a person's choice, or a fallback to a provider they
  authorized beforehand. Authorization, consent and qualification never carry from one
  provider to another, and each provider gets its own disclosure before anything is sent.
- No new orchestration framework. AI-SDLC Lite stays frozen except for separately authorized
  corrections.

Owner decision of 2026-12-01: C precedes governed write execution (stage 4) and the
Operational MVP. This is an order of work; Milestone A's mission itself still uses Claude
Code. Each step needs its own authorization.

### Invisible Intelligence Management

Owner direction of 2026-12-01 UTC (resource management), informed by Claude Code's usage reports
([ADR-009](architecture/ADR-009-PROVIDER-AGNOSTIC-RESOURCE-MANAGEMENT.md)). **The person
manages no `/clear`, context window, token budget, provider command or session transition.**
The conversation they see is continuous; provider sessions are internal and replaceable. This
is a target: today each request stands alone (B-46).

| Capability | Entries | Horizon |
| --- | --- | --- |
| Record complete measured usage: tokens, cache reads and writes, cost estimates labelled as estimates, skill and subagent overhead where reported | B-54, B-45, DX-30 | **Basic** |
| Provider usage monitoring and quota awareness: session and weekly consumption, reset times, usage credits | B-62 | **Basic** |
| Spending preferences; paid usage is never enabled automatically | B-62, DX-22 | **Basic** |
| Context lifecycle: growth, session renewal and compact handoffs, without manual commands | DX-29, B-46, B-61 | **Basic** |
| Continuous conversation independent of provider sessions | DX-23, B-46 | **Basic** |
| Authorized provider fallback | B-61 | Needs a second qualified runtime provider (step C) |
| Cache-aware context and recaching optimization; token and cost optimization | B-54, DX-30 | Advanced, deferred |
| Minimum sufficient intelligence selection and routing | B-40 | Advanced, deferred |

**Minimum sufficient resource management is mandatory for Milestone A** (owner, 2026-12-01):
the **Basic** rows, as far as a qualified native interface exposes them. Their exact
acceptance criteria are set at Gate 1; the Basic and Advanced split is a proposal. Advanced
ones wait for observed engineering need. Rules: use supported native interfaces and sign-in only; show
UNKNOWN for telemetry a provider does not expose, and never estimate it silently; what leaves
the machine stays disclosed and consented. Which signals each native interface exposes is
UNKNOWN until qualified. This adds no subsystem by itself: it extends recorded run facts, the
provider contract and the existing dispatch.

### Direction approved 2026-12-01 UTC

Milestone definitions are unchanged; each stage still needs its own authorization.

| Order | Stage | Relation |
| --- | --- | --- |
| 1 | Reliable native planning and simpler interface | KARUSU-010-R4 |
| 2 | Focused separate-context review | before live use |
| 3 | Live qualification and Gate 2 | KARUSU-010 |
| 3a | Experimental open-source launch (closed 2026-12-01) | B-64 |
| 3b | Codex runtime adapter (continuity step C) | G3; B-34 |
| 4 | Governed execution and recovery; basic resource management | KARUSU-011, 010 remainder; DX-29, DX-30, B-54, B-62 |
| 5 | Operational MVP | Milestone A |
| 6 | Local Intelligence PoC (future), after the Operational MVP | G5 |
| 7 | TAKO pilot | Milestone B; Milestone C evidence continues |
| 8 | Professional Open Source Publication (stable release; the experimental launch precedes stage 4) | Milestone D, after A and B |
| 9 | Hybrid and further multi-provider engineering (see the continuity priority above) | G3, G4, G5 |

**Local Intelligence PoC (not started):** explore deterministic tools, small local models and
bounded coding agents under Minimum Sufficient Intelligence, so engineering continues when
commercial provider quotas are exhausted. No inference, routing or KERN integration now.

**Repository-first engineering after R4 (future):** return to GitHub Flow with a protected
main, feature branches, Pull Requests, CI and exact-revision review. No settings, remote
branch, push, publication or visibility change is authorized by this record.

### Recorded deviations (none waived)

- R3: skill installed after the baseline; checkpoint A 1111 lines over its 1100 stop, not
  measured; B started before A verified; A-3 partial; an unexplained 80x24 test failure; an
  empty checkpoint diff; B-5/B-7 gap and a removed test undeclared; the lifecycle campaign
  never interrupted the independent check.
- R4: C1 1158 lines over its 750 limit, measured only at its end; no C0 gate record before
  C1; result record initialized late.

## Mission mapping

Mission identifiers and earlier decisions are unchanged. Generations group capability; they
are not a strict order of work.

| Generation | Missions and work | State |
| --- | --- | --- |
| G0 Governance foundation | 002B, 003, 003A, 004, 005, 008A, 008B local part, 010 slice 1; rest of 008B (remote backup, push, CI, GitHub governance) | Slice 1 accepted offline; rest of 008B **not authorized** |
| G1 Claude Code native | 006; 009 narrowed to Claude Code; from the 010 remainder, persisted results returned to planning; from 011, sandboxed execution | 006 offline only; rest proposed |
| G2 Product engineering and developer experience | 007, 007A, 008 (workspace groundwork); 012 re-scoped to TAKO adoption; 013; integrated terminal with its own safety design | 008 acceptance Pending |
| G3 Claude Code and Codex | Codex runtime adapter (continuity step C); Codex part of 009; from the 010 remainder, agent roles and independent review across providers; from 011, the collaborative pilot | Adapter prioritized; none authorized |
| G4 Multi-provider | AGY runtime adapter (continuity step D) | After Codex; not authorized |
| G5 Hybrid and local models | Local Intelligence PoC | Future; not authorized |
| G6 Provider-Agnostic capabilities | Potential KERN interoperability | Not planned |
| G7 Adaptive autonomous engineering | None yet | Research |

### Earlier proposed sequence (superseded)

Kept as a record. The owner decided on 2026-11-30 that the first slice of 010 precedes 009.

| Order | Step | Outcome |
| --- | --- | --- |
| 1 | KARUSU-010, slice 1 | Offline, deterministic governance proof: baseline, a test-only writing provider, one declared check, `ai-sdlc verify` and a human decision. No live provider |
| 2 | KARUSU-009 | Qualify read-only planning on live Claude Code and Codex: bounded, explicitly authorized probes in a disposable repository, and a decision on OS sandboxing |
| 3 | KARUSU-010, remainder | Agent roles, persisted result handoff, independent review and results returned to planning |
| 4 | KARUSU-011 | Sandboxed execution and a real collaborative pilot |
| 5 | KARUSU-012 | Dogfooding and MVP qualification |
| 6 | KARUSU-013 | UX and visual refinement |
| Later | Not numbered | Connect a qualified provider to the Planning pane, with consent for paid use |
| Later | Not numbered | Integrated terminal, with its own safety design |
| Deferred | Not numbered | AGY, until Claude Code and Codex interoperability is established; KERN integration |

## Backlog

Entries are not missions and authorize nothing.

- **Class:** D confirmed defect, F observed friction, P planned capability, H research
  hypothesis.
- **Gate** (prerequisite): RO before live read-only use; W before live write use; T before
  TAKO adoption (Milestone B); L later.
- **Basis:** probe, reproduced in the slice 1 focused review; static, code or file reading;
  doc, recorded limitation; audit, KARUSU-008A. `F-` and `O-` numbers refer to the audit and
  to mission observation records held outside the repository.

### Live prerequisites

- **Read-only qualification:** B-01 to B-04, a disposable repository without secrets and
  sanitized evidence. Write isolation and a commit policy are not required.
- **Write-enabled execution:** read-only qualification passed, then B-05 as needed, B-06 to
  B-16 and B-42. Each is fixed, or the owner accepts it explicitly with the reason.
  Acceptance of a risk cannot replace anything Milestone A lists as required.
- **Milestone A** also needs the persistence part of B-19. Returning results to planning
  stays at gate T.
- Which open entries are critical live-execution blockers is **not yet decided**; each
  qualification gate must name them.

### Status after the live planning integration

| Entries | State |
| --- | --- |
| B-01 to B-04 | Met for tool-free planning by KARUSU-009; reading a repository is not qualified |
| B-02 | One build supported; every CLI update still needs a new qualification |
| B-05 | Implemented for planning; validated live within the KARUSU-010 scope above |
| B-19 | Planning replies and run records persist; execution results do not yet |
| All other entries | Unchanged |

A credential proxy was proposed as a hardening item and is **rejected** by the CLI-only
decision. New: B-44, validate the product's live planning path; B-45, structured storage of
the model and version behind a reply. The review in KARUSU-010-R1 added B-46 to B-50, none
of them a blocker for live validation, and B-51 records the publication milestone.
The first live validation of KARUSU-010 ended PARTIAL and stays recorded; B-44 was met later
within the KARUSU-010 acceptance scope above.
KARUSU-010-R2 resolved B-47 and deferred B-45, B-46, B-49 and B-50. B-48 remains an explicit
residual risk: KARUSU claims no protection against a malicious process of the same user.

### Operational epics

| Epic | Entries |
| --- | --- |
| Repository and Evidence Protection | B-15, B-16, B-25, B-26 |
| Claude Code Integration | B-01 to B-06 |
| Governed Mission Workspace | B-12, B-13, B-14, B-18, B-19 |
| Safe Execution and Recovery | B-07 to B-11, B-17, B-42 |
| TAKO Adoption | B-20, B-21, B-23, B-24 |
| Engineering and Developer Experience | B-22, B-27 |
| Later, no epic yet | B-28 to B-41 |

### Entries

| ID | Class | Gate | Item | Basis |
| --- | --- | --- | --- | --- |
| B-01 | P | RO | Owner authorization and budget for paid probe | ROADMAP, checkpoint |
| B-02 | F | RO | Installed Claude Code reads 2.1.333; adapter accepts only 2.1.332, so it refuses; every update disables it (F-11) | static, ADR-004 |
| B-03 | H | RO | The read-only flag set enforces its description (ADR-004 conditions 1-4) | ADR-004, never run |
| B-04 | P | RO | Owner decides the isolation gap or adds an OS sandbox (condition 5); managed settings and built-in mods; readable workspace content; CLI transcript retention | ADR-004 |
| B-05 | P | RO | Register a qualified live adapter and connect it to planning (F-01, F-06) | audit |
| B-06 | P | W | Claude execution capability (adapter is planning only) (F-01) | static |
| B-07 | P | W | Isolation: writes outside the project, .git changes and hooks (F-05) | doc |
| B-08 | D | W | N4: check process outlives a killed host | probe |
| B-09 | P | W | Containment of detached descendants; unconfirmed stop; provider survival after crash | doc ADR-003/004/008 |
| B-10 | D | W | Recovery: mission stays running after host death; not resumable, only cancel or revise | probe (N4), ADR-008 |
| B-11 | P | W | Provider commit policy. N2: in-scope commit gets an acceptable PASS | probe |
| B-12 | D | W | N1: older scope fields unescaped; zero-width dropped, newline imitates heading; stale "not enforced" label | probe |
| B-13 | H | W | N5: acceptance does not re-hash the check program; probe and decide | static |
| B-14 | P | W | Authorization integrity: authenticated human actor; recheck claimable in process; recheck-to-decision window | doc |
| B-15 | P | W | Evidence integrity: evidence, database, baseline, verifier, interpreter, check program and Git are replaceable by the same user; only program content bound | doc |
| B-16 | P | W | Result identity gaps: ignored content; same-size rewrite with restored times | doc |
| B-17 | D | T | Database errors unhandled mid-session (F-12) | static: sqlite3.Error only caught at startup |
| B-18 | P | T | Run and accept governed missions in the product; no caller outside tests and the module | static |
| B-19 | P | A, T | Persist the agent result, bounded and digested; return results to planning (F-04, UX-008) | audit |
| B-20 | P | T | Project selection beyond --workspace (UX-005); TAKO preflight | audit |
| B-21 | P | T | Per-mission measurement and continuity record | brief, audit |
| B-22 | P | L | Conversation: real streaming, propose from reply (UX-007) | audit |
| B-23 | F | T | N3: retry over leftover changes is PARTIAL; clean tree needed between missions | probe |
| B-24 | F | T | Check program must be a resolved path; a venv python may behave differently | doc |
| B-25 | F | T | History: 5 commits unpushed, no CI, branch protection unavailable (F-08) | static, audit |
| B-26 | P | T | Minimum state backup and recovery; advanced retention is deferred (L) | doc ADR-002 |
| B-27 | F | L | Mission size is an engineering guideline, not an adoption blocker: slice 1 added 1764 lines (F-10, O-41) | static |
| B-28 | F | L | Suite takes 122 s; earlier two files dominated (F-13) | slice 1 closure, audit |
| B-29 | D | L | cli imports storage; architecture table omits it (F-17) | static: cli.py:50 |
| B-30 | D | L | Footer can be cut on narrow terminals (W-8) | doc |
| B-31 | F | L | Verifier friction, record only (frozen): false_pass noise (O-26), timestamp rule unnamed (O-31), no self-check (O-38), child interpreter flags (O-39), untracked paths read as changed without --hash-untracked (focused review), manual result glue (O-17), remediating an uncommitted candidate: a new baseline is BLOCKED as dirty_baseline, so only the original clean baseline can attribute the changes (KARUSU-010-R1) | observations |
| B-32 | F | L | Same-agent verification and writable baselines are not independence (O-33, O-35, O-40) | observations |
| B-33 | P | L | Independent review role; execution-to-execution handoff (F-03, UX-006) to G3 | audit |
| B-34 | P | L | Runtime adapters (F-02): Codex CLI next, then AGY qualification and adapter; local models G5; KERN G6 | direction; owner 2026-12-01 |
| B-35 | P | L | Artwork rights, license, reuse manifest publication review (F-14) | doc |
| B-36 | P | L | Windows or other OS; no downgrade path; schema compatibility | doc |
| B-37 | P | L | Credential screening best effort; transfers not rechecked; single-threaded store | doc ADR-002 |
| B-38 | P | L | UX debt 001-004, 009; integrated terminal; result/history limits; terminal emulator coverage; UI cancellation only between steps | audit, doc |
| B-39 | H | L | KARUSU-governed work improves quality or DX over direct Claude Code use | unmeasured |
| B-40 | H | L | Experience-driven and minimum-sufficient-intelligence selection pay off | unmeasured |
| B-41 | H | L | A second provider adds value; decide from TAKO evidence | unmeasured |
| B-42 | H | W | Sandbox (for example bwrap) works with provider login and network | audit; observed for tool-free planning in KARUSU-009 |
| B-44 | P | A | Validate live planning in the product, with a new owner authorization | KARUSU-010 |
| B-45 | P | T | Structured provider identity and metadata per reply: provider, CLI version, binary digest, model, configuration | KARUSU-010, R1 |
| B-46 | P | L | Conversation continuity: earlier messages, records and session continuation are not sent; resume was removed | KARUSU-010, owner accepted stateless MVP |
| B-47 | D | A | Resolved offline in KARUSU-010-R2: the confirmation names the typed text, the KARUSU instruction, the CLI's own context, the repository boundary and the sign-in | static, R1, R2 |
| B-48 | F | T | Bind the verified digest to the executed file (same-user replacement between check and launch) | static, R1 |
| B-49 | D | T | An unfinished live reply is visible only while the live planner is chosen | static, R1 |
| B-50 | F | L | Binary digest is computed on the interface loop at start-up with --live-planning | static, R1 |
| B-51 | P | L | Milestone D: stable open-source release, after Operational MVP acceptance and the initial TAKO pilot | owner, R1, R3 |
| B-52 | D | A | Live reply past the output limit gave no plan: bounds and no continuation, offline only; live behaviour unconfirmed | live validation, R3 |
| B-53 | D | A | Cleanup timing unrecorded: now recorded and independently checked, offline only | live validation, R3 |
| B-54 | P | T | Cache token figures are not stored, so recorded usage is incomplete | live validation |
| B-55 | P | L | Session-scoped, revocable consent for bounded planning; per-request confirmation until separately approved | owner, deferred |
| B-56 | F | T | Confirmation needs scrolling at 80x24; the activity pane is unreachable there while a mission is selected; status line repeats the card | R3 captures |
| B-57 | H | T | Shift+Enter reaches the application on real terminals (only headless tested; Ctrl+J works) | R3 |
| B-58 | D | T | R4 resolves B-56 offline; the process scan and instance claim are limited to one process and network namespace | R4 |
| B-59 | D | T | Review and display gaps: added wording sendable unexpanded; invisible code points pass the text check while some ordinary ones are refused; Send off screen at 40 columns | KARUSU-010 closure review |
| B-60 | P | L | AI-SDLC Lite dev2 with external engineering providers: one disposable-repository run each, Codex PASS, AGY PARTIAL (paid-credit control unverified). Open: KARUSU itself, interactive use, reverse handoff ([results](handoff/ENGINEERING-PROVIDERS.md)) | owner; qualification 2026-12-01 |
| B-61 | P | L | Portable mission state, repository-first handoff and provider switching and authorized fallback without losing context. Builds on ADR-002 records, B-33, B-46 and [handoffs](handoff/) or pull requests; mission records are local today | owner 2026-12-01 |
| B-62 | P | L | Provider usage and quota telemetry through supported native interfaces: session and weekly quota, reset times, usage credits, spending preferences. Availability per provider UNKNOWN | owner 2026-12-01 |
| B-63 | P | T | Python dependency vulnerability audit in CI (private vulnerability reporting enabled at publication) | [readiness](engineering/OSS_READINESS.md) |
| B-64 | D | A | Experimental / Pre-alpha open-source launch: done 2026-12-01 | [publication record](engineering/PUBLICATION.md) |

### Developer Experience backlog

Owner observations of 2026-12-01 UTC (O-n) and the R3 brief. State is offline only.

| ID | Observation | State after R3 |
| --- | --- | --- |
| DX-01 | Enter sends (O-1) | Done |
| DX-02 | Multiline with a terminal-compatible fallback (O-1) | Done: Ctrl+J; Shift+Enter B-57 |
| DX-03 | Esc cancels (O-2) | Done |
| DX-04 | Simpler provider activation (O-3) | Partial: state and next action shown; flag and Ctrl+O remain |
| DX-05 | Session consent (O-3) | Deferred, B-55 |
| DX-06 | Conversation-first (O-4) | Partial: one timeline |
| DX-07 | Compact visual plans, inspired by GitHub Copilot, Antigravity and TAKO (O-5) | Minimum done: cards; visual design later |
| DX-08 | Expandable steps, risks, constraints, acceptance criteria (O-6) | Done, for what the reply supplies |
| DX-09 | Approve and execute from the plan (O-7) | Later, with the write path |
| DX-10 | Dynamic left activity pane (O-8) | Planning done; execution later |
| DX-11 | Progress, scope, results, evidence (O-9) | Planning state and records; no invented progress |
| DX-12 | Compact, recognizable, responsive raven (O-10) | Visual iteration |
| DX-13 | Animated KARUSU Wings activity symbol (O-11) | Visual iteration |
| DX-14 | Less text, progressive disclosure (O-12) | Partial |
| DX-15 | Clear failure, cancellation, recovery states (O-13) | Done for planning |
| DX-16 | Duration and cleanup status (O-14) | Done |
| DX-17 | Persisted request history (O-15) | Done |
| DX-18 | Consistent provider name and provenance (O-16) | Done for new runs; older runs record less |
| DX-19 | Conversation, planning, execution visibly separate | Partial: labelled |
| DX-20 | Propose from a reply, real streaming (B-22) | Later |

### Conversation-first product requirements (owner, 2026-12-01)

The person expresses engineering intent through conversation. KARUSU handles commands,
context, sessions, tokens and engineering operations **within authorized boundaries**. These
build on the existing application, dispatch, confirmation and recorded-fact layers; no new
subsystem is implied. None is authorized or started; the approved stage order is unchanged.

| ID | Requirement | Builds on | Boundary that stays |
| --- | --- | --- | --- |
| DX-21 | Guided onboarding and provider authentication | DX-04, PROVIDERS | Native CLI sign-in only; KARUSU reads no credential |
| DX-22 | Workspace configuration and appearance preferences | VIS-03, VIS-07 | A preference never changes authority or a safety check |
| DX-23 | Conversation-first interaction | DX-06, DX-19, DX-20, B-22, B-46 | Conversation grants nothing by itself |
| DX-24 | Session-scoped planning consent | DX-05, B-55 | Bounded and revocable; never grants execution; per-request confirmation until separately approved and verified |
| DX-25 | Interactive plan artifacts | DX-07, DX-08, DX-09 | Approving from a plan keeps Gate 1 and Gate 2; waits for the write path |
| DX-26 | Mission Control | DX-10, DX-11, DX-19 | Shows recorded facts; no invented progress |
| DX-27 | Persistent animated mascot | DX-12, DX-13, VIS-01 to VIS-07 | Animation only from real activity, with a text fallback |
| DX-28 | Fewer mandatory keyboard shortcuts | DX-01 to DX-03, DX-14 | Every action stays reachable by keyboard |
| DX-29 | Automatic context and session management | B-46, B-45 | What leaves the machine stays disclosed and consented |
| DX-30 | Intelligent resource management (tokens, sessions, usage) | B-54, B-40 | Report only measured values, UNKNOWN otherwise; no silent limit or scope change |

### Visual identity backlog (not implemented)

| ID | Requirement |
| --- | --- |
| VIS-01 | Compact, recognizable raven mascot |
| VIS-02 | Responsive size from terminal cell proportions |
| VIS-03 | Original raven silhouette and Obsidian Rose identity; the owner's reference is the authority |
| VIS-04 | KARUSU Wings as the distinctive activity symbol |
| VIS-05 | Pixel-art wing animation tied to actual runtime activity |
| VIS-06 | Unicode or ASCII fallback |
| VIS-07 | One identity across CLI, TUI, GitHub and website |

Audit findings not carried as entries: F-07 (verifier unused) is addressed offline by slice
1; F-09 (documents in conflict with the accepted direction) is the subject of the strategy
alignment mission; F-15 (provenance baseline behind) appears addressed by KARUSU-008B; F-16
(freeze the design pipeline) remains a standing decision.

### Owner decisions pending

| Decision | State |
| --- | --- |
| License | Decided 2026-12-01: Apache-2.0 for code and documentation; [brand terms](../BRANDING.md) separate |
| Artwork | Owner attestation [recorded](engineering/CLEARANCE.md), not independently verified; no trademark clearance; vector originals outstanding |
| Publication | Experimental launch done; any further release needs authorization; stable release stays [Milestone D](#milestone-d-professional-open-source-publication) |
| GitHub governance | `main` protected since publication; further settings need authorization |
| Reuse | Each extraction needs authorization |
| AGY | Paid-usage control unverified; whether to finish its qualification |
| Acceptance | KARUSU-008 remains pending |

Open designs remain for enforcing `allowed_paths` (B-07, B-12), authenticating a human actor
(B-14) and Windows support (B-36).
