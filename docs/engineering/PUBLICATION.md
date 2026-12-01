# Publication procedure: experimental pre-release

**Nothing here is authorized by this page.** Each step needs the owner's authorization. Steps
after 2 should follow it immediately.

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

No PyPI publication. Before step 2 every step is reversible.

## Repository presentation

- **Description:** `Your Agentic Development Workspace. Experimental, pre-alpha terminal
  workspace for governed AI engineering.`
- **Website:** `https://mmontielpz.github.io/karusu/` (after step 7)
- **Topics:** `agentic-ai`, `ai-coding-assistant`, `developer-tools`, `terminal`, `tui`,
  `textual`, `python`, `local-first`, `experimental`
- **Social preview:** [`social-preview.png`](social-preview.png), 1280×640, the canonical
  header on the brand background.

## Account settings outside this repository

Commits made by GitHub on merge use the account's email setting. To use the noreply address
there too, the owner enables "Keep my email addresses private" before step 1.
