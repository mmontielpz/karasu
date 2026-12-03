# Website

The official **KARASU** public website: Astro with Starlight, static output, published at <https://mmontielpz.github.io/karasu/>.

## Run locally

Node 24.16.0+.

```sh
cd website
npm ci --ignore-scripts --no-audit --no-fund
npm run dev      # development server
npm run check    # copy assets, build, and run static semantic checks
```

## Architecture & Guarantees

- **Single source of truth (`src/lib/canonical.mjs`):** Reads version, repository URL, homepage URL, and CLI entry points from `pyproject.toml`.
- **Both Dark (Obsidian Rose default) and Light themes:** Every hex token in `src/styles/theme.css` is verified against `docs/product/DESIGN_SYSTEM.md` by `tests/static.test.mjs`.
- **Zero external requests:** Inline stylesheets (`inlineStylesheets: 'always'`), zero external fonts, zero analytics, zero third-party scripts.
- **Manual publication:** `.github/workflows/pages.yml` deploys from `main` only via `workflow_dispatch` with owner authorization (`KARASU_PAGES=enabled`).
