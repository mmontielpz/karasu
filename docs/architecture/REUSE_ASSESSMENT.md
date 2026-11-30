# Reuse Assessment: Provider Integration

KARUSU-005, 2026-11-29. Read-only inspection of committed revisions. **No source or asset
was copied.** Authorization status lives in the [reuse manifest](REUSE_MANIFEST.md).

> Describes private repositories. Review before this repository is published.

## Method and limits

Findings come from reading code. No inspected code or test was run. Test counts are counts
of test functions. Statements about vendor CLI behavior are those sources' claims and must be
verified against the installed tool before use. "Outline" means only names, headers or
docstrings were read.

## Baselines

| Source | Revision | Obtained from | License |
| --- | --- | --- | --- |
| T-Platform | `134b5af89e8157a34dacd58495a31558f8c6555a` | KARUSU-002B backup mirror; all 1458 checksums verified | No license file found |
| T-Runtime | `68d390b80ea1376dd8f6c39d73919be8bf1acabf` | GitHub `main` (private) | No license file found |
| TAKO | `57b351d8e73782cfe422e8a8a41b9afc1635d4ff` | GitHub `main` (public); no worktree read | Apache-2.0 with `NOTICE` |

## T-Platform: planning and execution prototypes

| Path (blob) | Read | Tests |
| --- | --- | --- |
| `src/t/chat_claude_prototype.py` (`b616081a`) | Full | `tests/test_claude_chat_prototype.py`, 14 |
| `src/t/claude_prototype.py` (`d8371f22`) | Targeted | `tests/test_claude_prototype.py`, 59 |
| `src/t/events.py` (`7221b0d9`) | Full | `tests/test_events.py`, 6 |

- **Planning:** one fresh non-interactive process per turn with only the read tool, a bounded
  conversation tail as context, 90 s timeout then kill, only the final result line used. No
  session continuation. Errors surface as one chat-client error.
- **Execution:** streams JSON lines; edit and shell tools in `acceptEdits` mode with an
  allowlist of shell command prefixes; permission denial is a distinct event because the
  non-interactive tool cannot wait for approval; cancellation is distinct from failure;
  terminate, then kill after 3 s. Unparseable lines are tolerated.
- **Events:** in-memory publish/subscribe with bounded history; prototype-specific types.
- **Gaps seen:** the execution session applies no overall timeout; a zero exit without a result line produces
  no terminal event; only the direct child is signalled; executable discovery may start the
  user's interactive shell.
- **Dependencies:** internal chat, event and runtime-client modules; Textual and Rich;
  Python 3.12.
- A newer branch (`campaign/t-dev-alpha-autonomous-007`, `e21429c1`) adds a task-description
  formatter to the execution prototype.

## T-Runtime: Claude runner and events

| Path (blob) | Read | Tests |
| --- | --- | --- |
| `sliceforge/claude_code_runner.py` (`cbda0816`) | Targeted | `tests/test_claude_code_runner.py`, 115 |
| `sliceforge/provider_contracts.py` (`13be3e99`) | Full, with its Claude and fake adapters | Not inspected |
| `sliceforge/provider_discovery.py` (`6a90b33f`) | Full | Not inspected |
| `catalystos/composition/claude_result_parser.py` (`2e3ff23a`) | Outline | `tests/test_claude_result_parser.py` |
| `sliceforge/process_containment.py` (`d10810d4`) | Outline | `tests/test_process_containment*.py` |
| `catalystos/core/events.py` | Outline | Not inspected |

- **Invocation:** tool set derived from an already authorized operation class and failing
  closed otherwise; `dontAsk` permission mode; argument terminator before the prompt. Its
  comments state file tools cannot be scoped per path, so writes are checked afterwards.
- **Parsing:** never raises; counts malformed lines, unknown types and unexpected shapes;
  captures tool calls, permission denials, session identifier, usage and cost, each labelled
  provider-reported or unknown (token counts still default to zero beside that label).
- **Failure handling:** structured error codes; partial output parsed after a timeout;
  success derives from process exit only. Persisted excerpts are bounded.
- **Gaps for KARUSU:** output is buffered until exit, so no live events; `stop()` only sets a
  flag; `resume()` reruns from the start; the child inherits the whole environment; the
  provider request carries many runtime-specific fields.
- **Containment:** Linux cgroup v2 through user systemd scopes, failing closed.
- **Dependencies:** internal runner base, permission policy, write-scope guard and resource
  admission gateway.

## TAKO: discovery, authorization and execution patterns

| Path | Read | Tests |
| --- | --- | --- |
| `tools/ai_cli_providers.py` | Targeted | `tests/sota_discovery/test_m029a_cli_first_ux.py`, 4 |
| `bridge/src/providers.rs` | Targeted | Inline Rust tests (names only) |
| `bridge/src/provider_connection.rs` | Outline | Inline Rust tests (names only) |
| `docs/architecture/PROVIDER_ADAPTER_BOUNDARY.md` | Opening sections | Not applicable |

- Detects executables without inferring authentication.
- Requires explicit consent flags separating subscription CLI use from metered API use, and
  caps provider calls per workflow.
- Builds the child environment from an allowlist, leaving credential variables out.
- The Rust bridge is proposal-only: cooperative cancellation and deadline, cancellation
  beating late success, bounded input and output, safe normalized errors that disclose
  possible billing, optional usage, output marked untrusted, no fallback provider.
- Standard-library Python; the contract itself is Rust and not directly reusable.

## Candidates

All need the manifest's authorization before extraction.

| Priority | Candidate | Use | Recommendation |
| --- | --- | --- | --- |
| 1 | T-Runtime stream parser | Live adapter | Extract or reimplement with its malformed-input cases |
| 2 | T-Runtime tool projection and invocation shape | Permission control | Reimplement: tied to runtime policy types |
| 3 | TAKO environment allowlist and paid-use consent | Live adapter | Adapt; clearest license position |
| 4 | T-Platform denial handling and process shutdown | Live adapter | Reimplement and add process-group handling and a timeout |
| 5 | T-Runtime process containment | Later hardening | Evaluate separately; Linux and systemd only |

Not recommended: either provider contract, the T-Platform event bus, or any runner as a
whole. All carry dependencies or semantics KARUSU does not want.
