# Design System

**Obsidian Rose.** Japanese-inspired minimalism: dark, technical, calm, with a rose accent.

Status: tokens, Textual theme, mascot and brand assets are implemented. **All artwork is a
candidate pending owner visual acceptance.** The workspace UI is not built yet.

| See it | How |
| --- | --- |
| Assets, states and palette | [assets/README.md](../../assets/README.md) |
| Mascot in the current terminal | `uv run python -m karusu.design show` |
| Theme and mascot in Textual | `uv run python -m karusu.ui.preview` (`c` switches raven, `q` quits) |

## Principles

- **Conversation first.** The exchange with the agent is the main surface.
- **Ambient execution visibility.** Execution state is glanceable without demanding attention.
- **Progressive disclosure.** Summaries first; logs, diffs and detail on request.
- **Keyboard-first.** Every action is reachable without a mouse; key hints appear in context.
- **Minimal borders and noise.** Space and surface shade separate regions; a border marks focus.
- **No dashboard of cards.** Do not box every piece of information.
- **No decorative motion.** Motion and color signal state changes only.
- **Responsive.** Layouts shrink by dropping detail, never by clipping meaning.
- **Two-pane model** (later). Execution left, planning right; focus is always unambiguous.

## Palette

Defined only in [`tokens.py`](../../src/karusu/design/tokens.py). Source code outside it holds
no color literals; tests compare it with this table.

| Token | Value | Use | Textual variable |
| --- | --- | --- | --- |
| `background` | `#0A0E14` | Application background | `$background` |
| `surface` | `#111827` | Panes and bars | `$surface` |
| `elevated` | `#1F2937` | Overlays and raised areas | `$panel` |
| `border` | `#334155` | Resting dividers; raven plumage | `$border-blurred` |
| `text-muted` | `#94A3B8` | Secondary text | `$text-muted` |
| `text` | `#E6EDF3` | Primary text | `$foreground` |
| `accent` | `#FF4D9A` | Focus and primary action | `$accent`, `$primary`, `$border` |
| `success` | `#10B981` | Successful outcome | `$success` |
| `warning` | `#F59E0B` | Attention or decision needed | `$warning` |
| `error` | `#EF4444` | Failure | `$error` |

### Contrast

WCAG ratios. Text needs at least 4.5:1.

| Foreground | `background` | `surface` | `elevated` |
| --- | --- | --- | --- |
| `text` | 16.37 | 15.01 | 12.42 |
| `text-muted` | 7.54 | 6.92 | 5.72 |
| `accent` | 6.24 | 5.73 | 4.74 |
| `success` | 7.62 | 6.99 | 5.79 |
| `warning` | 9.01 | 8.26 | 6.83 |
| `error` | 5.14 | 4.71 | **3.90** |
| `border` | 1.87 | 1.71 | 1.42 |

- **Do not set `error` text on `elevated`.** Use `text` there, with an `!` marker.
- `border` is decorative. It never carries meaning alone; focus uses `accent`.
- State is never conveyed by color alone.

## Typography

| Surface | Typeface |
| --- | --- |
| Terminal UI | The user's terminal monospace font; KARUSU does not set one |
| Graphical brand assets | JetBrains Mono, falling back to a generic monospace |
| Future graphical interfaces | Inter |

No font is bundled or downloaded. Typeset SVG text shows JetBrains Mono only where the viewer
has it; the pixel wordmark looks the same everywhere.

## Textual theme

[`theme.py`](../../src/karusu/ui/theme.py) defines `obsidian-rose`. Register it with
`App.register_theme` and style with the variables above. Textual derives extra shades (hover,
muted and tinted variants); those are not canonical tokens, and their contrast is unchecked.

## Mascot

An original pixel raven drawn for KARUSU
([provenance](ASSET_PROVENANCE.md)). It never obstructs work and never animates.

### Candidates

| Candidate | Drawing | Sizes (pixels) |
| --- | --- | --- |
| `perch` (default for now) | Side profile on a branch | 16×16, 10×8 |
| `crest` | Front-facing head and shoulders | 16×16, 10×8 |

Wordmark candidates: `pixel` (drawn letters) and `type` (JetBrains Mono).

### States

Each state has its own badge shape and symbol, so it reads without color.

| State | Symbol | Badge | Shown only when |
| --- | --- | --- | --- |
| `idle` | `·` | None | Nothing is running and no decision is pending |
| `thinking` | `…` | Dots | A live run's latest event is not a tool use |
| `working` | `›` | Prompt | A live run's latest event is a tool use |
| `waiting` | `?` | Question mark | A mission awaits plan approval or acceptance |
| `completed` | `✓` | Check | A run finished, or the mission was accepted |
| `error` | `!` | Exclamation mark, red eyes | A run failed, timed out, was interrupted, or is unfinished and untracked |

### Truthfulness rules

[`observe`](../../src/karusu/ui/state.py) chooses the state from the run, its mission, whether
this process is driving the run, and the latest event.

1. An unfinished run comes first: active only while this process drives it, otherwise `error`.
2. Then the mission's own status; a human gate or decision outranks how a run ended.
3. Then the finished run, ignoring runs from a superseded scope revision.
4. `completed` with the caption "Run finished" is not acceptance. Only "Mission accepted" is.
5. Cancelled and revoked runs are `idle`, with a caption saying what happened.
6. No percentages, estimates, usage or activity that was not observed.

`working` means a tool use was the latest thing reported; providers do not report when a tool
ends.

### Terminal rendering

| Available | Drawn |
| --- | --- |
| At least 22×9 cells | Full raven, badge and caption |
| At least 16×5 cells | Compact raven, badge and caption |
| Less | Symbol and caption on one line, cut with `…` |
| 24-bit or 256 colors | Colored half blocks |
| `NO_COLOR`, fewer colors, or `show` into a pipe | Single-color silhouette |
| No Unicode | ASCII silhouette |

## Assets

Every file under [`assets/`](../../assets/README.md) is generated from
[`karusu.design`](../../src/karusu/design/). Edit the definitions, then:

```sh
uv run python -m karusu.design build
uv run python -m karusu.design check
```

## Awaiting the owner

- Choose a raven candidate and a wordmark, or ask for revisions.
- Decide whether to bundle JetBrains Mono or convert typeset logos to outlines.
- Choose which header, if any, goes into the README.
