# Workspace Layout Requirements

Recorded in KARUSU-007A as input for KARUSU-008, which implemented a first version over a
simulated provider ([ADR-007](../architecture/ADR-007-WORKSPACE.md)). Status below.

## Modes

| Mode | Shows | Role |
| --- | --- | --- |
| **Dual** (default) | Execution left, Planning right | Everyday work |
| **Quad** (advanced) | Execution, Planning, Workspace/Git, Terminal/Environment | Wider oversight |
| **Focus** | One chosen workspace capability, full width | Concentration; any capability can be focused |

**Concept artwork, not implemented screens.** References: [dual concept](../../assets/canonical/workspace/dual-mode-concept.png),
[quad wireframe](../../assets/canonical/workspace/quad-mode-wireframe.png),
[focus wireframe](../../assets/canonical/workspace/focus-mode-wireframe.png). The wireframes are
proposals.

## Requirements

| ID | Requirement | Status after KARUSU-008 |
| --- | --- | --- |
| W-1 | Planning and execution use **independent sessions**; neither reads the other's internal state. | Met and tested |
| W-2 | Both share **persistent engineering context**, only through explicit transfers. | Met, planning to execution. No transfer back yet |
| W-3 | **AI-SDLC Lite** governance is visible and enforced: bounded scope, human approval and acceptance, verification separate from acceptance. | Gates enforced by the domain. Nothing is verified: runs are simulated |
| W-4 | **Conversation first**: the exchange with the agent is the main surface. | Met with simulated replies |
| W-5 | **Minimal cognitive load**: progressive disclosure, few borders, no wall of cards. | Implemented; for owner judgment |
| W-6 | Every action, including mode and focus changes, is keyboard reachable. | Met |
| W-7 | Focus is unambiguous in every mode. | Met |
| W-8 | Small terminals drop detail or show fewer panes; they never clip meaning. | Fewer panes below set sizes; long content scrolls, and the footer can be cut on narrow terminals |
| W-9 | Nothing is displayed that was not observed: no invented progress, agents, timing, usage or status. | Met and tested for state selection |

## Reading the dual-mode concept

It is the reference for layout, hierarchy and mood. Several things it shows are illustrative
and **must not be built as shown** without real data behind them:

| Concept shows | Why it needs a decision |
| --- | --- |
| A 62% progress bar | KARUSU measures no percentage of progress (W-9) |
| A team of four agents, and adding more | Dispatch runs one provider call per request; no multi-agent model exists |
| Elapsed time and a signal meter | Only recorded or reported values may be shown |
| Many framed cards and buttons | Conflicts with W-5 and the design principles |
| Phase steps Plan, Build, Test, Verify | These are not mission statuses in the domain |

## Open questions

- What does Terminal/Environment run, and under which permissions? Running commands needs
  separate authorization and safety design; today it only reports.
- How should results flow from execution back into planning context?
