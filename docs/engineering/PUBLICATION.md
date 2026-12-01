# Publication record: experimental pre-release

**Performed on 2026-12-01** under the owner's authorization, with release revision
`0654996c46957ab3d6e4611b2d271a05cf7def92` (accepted candidate `add878e`, pull request #5).

| Result | Location or state |
| --- | --- |
| Public repository | <https://github.com/mmontielpz/karusu> |
| Website | <https://mmontielpz.github.io/karusu/> |
| Pre-release and tag `v0.1.0.dev0` | <https://github.com/mmontielpz/karusu/releases/tag/v0.1.0.dev0> |
| Steps 1 to 5, 7, 8 below | Done. CI on the release revision: 1201 tests, none skipped |
| Step 6 | Description, topics and Issues done; Projects left on; social preview upload not confirmed |
| Step 9 | Eight merged branches deleted after ancestry checks; pull request #1 closed as superseded |
| PyPI | Not published |

## Procedure used

The procedure, kept for reference. **Nothing on this page authorizes repeating a step**, and
the release tag and files are not changed. A later release gets its own version.

| # | Step | How |
| --- | --- | --- |
| 1 | Merge the accepted candidate; confirm CI on `main`; rescan history, pull request text and run logs at that revision | Guarded merge of the exact SHA; `sh .github/screen.sh` |
| 2 | Make the repository public. **Treat disclosure as permanent** | `gh repo edit mmontielpz/karusu --visibility public --accept-visibility-change-consequences` |
| 3 | Protect `main`: pull request required, checks `full`, `website`, `package`, no force push or deletion | Branch protection or ruleset |
| 4 | Secret scanning with push protection, Dependabot alerts, private vulnerability reporting | Repository security settings |
| 5 | Merge commits only (exact-SHA traceability); require approval for first-time contributors' workflows | Repository and Actions settings |
| 6 | Description, topics, social preview, Issues on, Projects off | See below; the preview is uploaded by hand |
| 7 | Enable Pages (source: GitHub Actions), set variable `KARUSU_PAGES=enabled`, run the Pages workflow, check links | Settings; `gh workflow run pages.yml --ref main` |
| 8 | Tag the released `main` revision `v0.1.0.dev0` and create a **pre-release** from the [notes](../releases/v0.1.0.dev0.md); update the changelog in a later pull request | `gh release create v0.1.0.dev0 --target SHA --prerelease --notes-file docs/releases/v0.1.0.dev0.md` |
| 9 | Delete obsolete branches, after rechecking ancestry | See the pull request's cleanup plan |

No PyPI publication. Step 2 cannot be undone in effect.

## Repository presentation

- **Description:** `Your Agentic Development Workspace. Experimental, pre-alpha terminal
  workspace for governed AI engineering.`
- **Website:** <https://mmontielpz.github.io/karusu/>
- **Topics:** `agentic-ai`, `ai-coding-assistant`, `developer-tools`, `terminal`, `tui`,
  `textual`, `python`, `local-first`, `experimental`
- **Social preview:** [`social-preview.png`](social-preview.png), 1280×640, the canonical
  header on the brand background.

## Account settings outside this repository

Commits made by GitHub on merge use the account's email setting unless an author address is
given. The release merge used the noreply address. Whether "Keep my email addresses private"
is enabled has not been confirmed.
