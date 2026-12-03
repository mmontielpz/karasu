# Design System

**Obsidian Rose.** Japanese-inspired minimalism: dark, technical, calm, with a rose accent.

**Visual authority:** the owner's
[branding reference](../../assets/canonical/reference/branding-board.png) (**concept
artwork**: it shows commands and screens that do not exist).

Status: the identity is **approved by the owner** and used by the
[interactive workspace](#workspace). Layout requirements are in
[workspace requirements](WORKSPACE_REQUIREMENTS.md).

| See it | How |
| --- | --- |
| Original beside integrated | [Visual comparison](reviews/karusu-007a-visual-comparison.png) |
| Assets, states and palette | [assets/README.md](../../assets/README.md) |
| Mascot in the current terminal | `uv run python -m karusu.design show` |
| Theme and mascot in Textual | `uv run python -m karusu.ui.preview` (`q` quits) |

## Principles

- **Conversation first.** The exchange with the agent is the main surface.
- **Ambient execution visibility.** Execution state is glanceable without demanding attention.
- **Progressive disclosure.** Summaries first; logs, diffs and detail on request.
- **Keyboard-first.** Every action is reachable without a mouse; key hints appear in context.
- **Minimal borders and noise.** Space and surface shade separate regions; a border marks focus.
- **No dashboard of cards.** Do not box every piece of information.
- **No decorative motion.** Motion and color signal state changes only.
- **Responsive.** Layouts shrink by dropping detail, never by clipping meaning.
- **Workspace modes.** Dual by default, Quad for oversight, Focus for one capability.

## Palette

Defined only in [`tokens.py`](../../src/karusu/design/tokens.py). Source code outside it holds
no color literals; tests compare it with this table.

| Token | Value | Use | Textual variable |
| --- | --- | --- | --- |
| `background` | `#0A0E14` | Application background | `$background` |
| `surface` | `#111827` | Panes and bars | `$surface` |
| `elevated` | `#1F2937` | Overlays and raised areas | `$panel` |
| `border` | `#334155` | Resting dividers | `$border-blurred` |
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

## Brand artwork

Use the imported files; do not redraw, recolor or stretch them.

| Asset | File | Pixels |
| --- | --- | --- |
| README header | [`readme-header.png`](../../assets/canonical/brand/readme-header.png) | 1254×363 |
| Horizontal wordmark | [`wordmark-horizontal.png`](../../assets/canonical/brand/wordmark-horizontal.png) | 246×47 |
| Stacked logo | [`logo-stacked.png`](../../assets/canonical/brand/logo-stacked.png) | 200×112 |
| Icon | [`icon.png`](../../assets/canonical/brand/icon.png) | 116×80 |
| App icon | [`app-icon.png`](../../assets/canonical/brand/app-icon.png) | 113×113 |

They are opaque raster crops on a dark background, at the resolution of the reference. There
are no vector originals. The board labels the app icon 256×256; no such original was supplied.
In the terminal the wordmark is text: `< KARUSU >`, brackets in `accent`.

### Brand usage

- Name: **KARUSU**; the terminal and web wordmark is `< KARUSU >`.
- Line: **Your Agentic Development Workspace.** Supporting line: **Focus on what to build.
  KARUSU handles how.**
- State implemented capabilities separately from objectives. Use **Provider-Agnostic**.
- Dark Obsidian Rose only; accent for focus and the primary action. Keep pixel art unsmoothed.
- Use of the artwork follows the [brand terms](../../BRANDING.md)
  ([provenance](ASSET_PROVENANCE.md)). The [website preview](../../website/README.md) copies
  `assets/` at build time.

## Mascot

The KARUSU raven: side profile facing right, dark plumage with a swept crest, metallic gray
beak and feet, a rose eye in a dark patch and a rose wing stripe. It never obstructs work and
never animates. See [provenance](ASSET_PROVENANCE.md).

| Size | Pixels | Terminal cells with indicator and caption |
| --- | --- | --- |
| `large` | 24×22 | 34×12 |
| `standard` | 16×16 | 26×9 |
| `compact` (head) | 12×8 | 22×5 |

### Artwork colors

For the raven only, never for text or interface elements. Its rose is `accent`.

| Token | Value | Use |
| --- | --- | --- |
| `raven-ink` | `#151421` | Eye patch and shadow |
| `raven-plumage` | `#282638` | Body |
| `raven-feather` | `#49445F` | Lit feather edges |
| `raven-steel` | `#817B9D` | Crest, wing rim, beak, feet |
| `raven-glint` | `#B9B5CB` | Highlights |
| `raven-rose-shadow` | `#A52C70` | Underside of the wing stripe |

### States

The raven is identical in every state. An indicator, symbol and caption show the state, so it
reads without color.

| State | Symbol | Indicator | Shown only when |
| --- | --- | --- | --- |
| `idle` | `·` | None | Nothing is running and no decision is pending |
| `thinking` | `…` | Three dots | A live run's latest event is not a tool use |
| `working` | `</>` | Code mark | A live run's latest event is a tool use |
| `waiting` | `?` | Amber question mark | A mission awaits plan approval or acceptance |
| `completed` | `✓` | Green boxed check | A run finished, or the mission was accepted |
| `error` | `!` | Red warning triangle | A run failed, timed out, was interrupted, or is unfinished and untracked |

The board's states map to these as recorded in
[ADR-006](../architecture/ADR-006-CANONICAL-BRANDING.md). "Verified" is never claimed for a
finished run, and the board's "Sleeping" sprite is unused.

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
| At least 34×12 cells | Large raven, indicator and caption |
| At least 26×9 cells | Standard raven, indicator and caption |
| At least 22×5 cells | Raven head, indicator and caption |
| Less | Symbol and caption on one line, cut with `…` |
| 24-bit or 256 colors | Colored half blocks |
| `NO_COLOR`, fewer colors, or `show` into a pipe | Single-color silhouette; the eye stays lit in its patch |
| No Unicode | ASCII silhouette |

`MascotView` draws the largest size that fits, up to the limit it is given.

## Assets

Files in `assets/brand`, `assets/mascot` and `assets/previews` are generated from
[`karusu.design`](../../src/karusu/design/). Edit the definitions, then:

```sh
uv run python -m karusu.design build
uv run python -m karusu.design check
```

Files in `assets/canonical` are imported artwork and are never generated.

## Workspace

One quiet frame per pane; the focused pane's frame and title are rose. The header holds the
wordmark, `SIMULATED`, the layout, repository, branch and commit, in that order of importance.

| Layout | Shows | Needs at least | Otherwise |
| --- | --- | --- | --- |
| Dual (`F2`, default) | Execution left, Planning right | 90 columns | One pane |
| Quad (`F3`) | Execution, Planning above Workspace, Environment | 100×32 | Dual |
| Focus (`F4`) | One pane | Any | |

In Dual, `F7` or `F8` shows that pane alone and `F5` or `F6` returns.

### Keys

| Where | Keys |
| --- | --- |
| Anywhere | `F1` help, `F2`–`F4` layout, `F5`–`F8` pane, `Ctrl+P` commands, `Ctrl+Q` quit |
| Planning | `Ctrl+S` send, `Ctrl+N` propose, `Ctrl+R` add record, `Ctrl+T` stop or abandon a reply |
| Execution | `s` submit, `a` authorize, `r` run, `x` stop, `y` accept, `n` reject, `t` retry, `k` cancel mission, `b` abandon run, `o` simulated outcome |
| Workspace | `Enter` preview, `m` reference a Markdown file, `u` refresh |
| Dialogs | `Tab` moves, `Enter` presses, `Escape` cancels |

Only actions possible now are offered. A gate dialog opens with **Cancel** focused and cannot
be confirmed by a shortcut.

### Mission conditions

Word and symbol differ for each; color only reinforces them.

| Condition | Symbol | Meaning |
| --- | --- | --- |
| `IDLE` `DRAFT` | `·` `○` | Nothing to decide; not yet submitted |
| `WAITING` | `?` | Your authorization or acceptance is needed |
| `READY` | `▷` | A run may start |
| `RUNNING` | `…` | This window is driving a run |
| `BLOCKED` | `■` | Cannot proceed as approved: reported blocked, or no attempts left |
| `ERROR` | `!` | A run failed, or was left unfinished |
| `ACCEPTED` `REJECTED` `CANCELLED` | `✓` `✗` `—` | Your decisions |

The raven keeps its six approved states and has no blocked drawing: a blocked report shows the
waiting raven captioned "Blocked: your decision needed", beside the `BLOCKED` condition.

## Open design items

- Vector or high-resolution brand originals.
- Whether the raven needs its own blocked state.

## Website Obsidian Rose Dark & Light Theme Tokens

The public website (`website/src/styles/theme.css`) uses the Obsidian Rose dark tokens and a high-contrast light counterpart:

| Token | Dark Value | Light Value | Use |
| --- | --- | --- | --- |
| Obsidian / Canvas | `#101017` | `#F8F7FA` | Page background |
| Deep Surface | `#191821` | `#FFFFFF` | Navigation, sidebar, cards |
| Elevated Surface | `#25232E` | `#F1EFF5` | Raised callouts, code panels |
| Hairline Border | `#334155` | `#DDD8E6` | Dividers |
| Primary Accent | `#FE4D9A` | `#C81E68` | Focus, links, primary actions |
| Soft Rose | `#F9A8D4` | `#9D174D` | Secondary accent & hover |
| Titanium / Text | `#F4F1F7` | `#16141F` | Primary text |
| Muted Text | `#A8A1B2` | `#595366` | Secondary text |
