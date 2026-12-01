# Website preview

An undeployed Astro/Starlight preview, isolated from the Python package. Publication is
[Milestone D](../docs/ROADMAP.md#milestone-d-professional-open-source-publication) and needs
the owner's authorization; every page asks not to be indexed and no site address is set.

Needs Node.js 24.8 or newer. Run from this directory:

```sh
npm ci --ignore-scripts
npm run check     # build, then offline and link checks
npm run preview   # http://127.0.0.1:4321
```

- Brand values come from the [design system](../docs/product/DESIGN_SYSTEM.md); artwork is
  copied from `../assets` at build time. Artwork distribution rights are undetermined.
- State implemented capabilities only on the Status page; everything else is labelled as an
  objective. Keep it in step with the [README](../README.md).
- Dependency licenses are listed in the
  [readiness checklist](../docs/engineering/OSS_READINESS.md).
- The approach follows the AI-SDLC Lite website; no file was copied from it.
