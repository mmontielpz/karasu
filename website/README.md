# Website preview

An Astro/Starlight site for GitHub Pages at `/karusu`, isolated from the Python package. **Not
deployed.** Deployment is manual, through the
[workflow](../.github/workflows/pages.yml), and needs the owner's authorization
([publication](../docs/engineering/PUBLICATION.md)). Local builds ask not to be indexed.

Needs Node.js 24.8 or newer. Run from this directory:

```sh
npm ci --ignore-scripts
npm run check     # build, then offline and link checks
npm run preview   # http://127.0.0.1:4321/karusu/
```

- Brand values come from the [design system](../docs/product/DESIGN_SYSTEM.md); artwork is
  copied from `../assets` at build time, under the [brand terms](../BRANDING.md).
- State implemented capabilities only on the Status page; everything else is labelled as an
  objective. Keep it in step with the [README](../README.md).
- Dependency licenses are listed in the
  [readiness checklist](../docs/engineering/OSS_READINESS.md).
- The approach follows the AI-SDLC Lite website; no file was copied from it.
