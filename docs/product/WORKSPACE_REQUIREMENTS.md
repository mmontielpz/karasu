# Workspace Layout Requirements

Input for KARUSU-008, recorded in KARUSU-007A. **These are requirements, not implemented
behavior and not authorization to build the workspace.**

## Modes

| Mode | Shows | Role |
| --- | --- | --- |
| **Dual** (default) | Execution left, Planning right | Everyday work |
| **Quad** (advanced) | Execution, Planning, Workspace/Git, Terminal/Environment | Wider oversight |
| **Focus** | One chosen workspace capability, full width | Concentration; any capability can be focused |

References: [dual concept](../../assets/canonical/workspace/dual-mode-concept.png),
[quad wireframe](../../assets/canonical/workspace/quad-mode-wireframe.png),
[focus wireframe](../../assets/canonical/workspace/focus-mode-wireframe.png). The wireframes are
proposals.

## Requirements

| ID | Requirement |
| --- | --- |
| W-1 | Planning and execution use **independent sessions**; neither reads the other's internal state. |
| W-2 | Both share **persistent engineering context**, only through explicit transfers. |
| W-3 | **AI-SDLC Lite** governance is visible and enforced: bounded scope, human approval and acceptance, verification separate from acceptance. |
| W-4 | **Conversation first**: the exchange with the agent is the main surface. |
| W-5 | **Minimal cognitive load**: progressive disclosure, few borders, no wall of cards. |
| W-6 | Every action, including mode and focus changes, is keyboard reachable. |
| W-7 | Focus is unambiguous in every mode. |
| W-8 | Small terminals drop detail or show fewer panes; they never clip meaning. |
| W-9 | Nothing is displayed that was not observed: no invented progress, agents, timing, usage or status. |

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

- Which capability does each Quad pane show when the data does not exist yet?
- What does Terminal/Environment run, and under which permissions? Running commands needs
  separate authorization and safety design.
- What does Workspace/Git show, and is it read-only?
