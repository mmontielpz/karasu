# Open-source readiness

State for the [experimental launch](../ROADMAP.md#experimental-open-source-launch) on
2026-12-01. Publication has **not** happened; its steps are in
[publication](PUBLICATION.md).

## Checklist

| Item | State |
| --- | --- |
| License | Apache-2.0 in [`LICENSE`](../../LICENSE), [`NOTICE`](../../NOTICE); package metadata includes them |
| Brand and artwork | [Brand terms](../../BRANDING.md); owner attestation [recorded](CLEARANCE.md), not independently verified |
| Ownership and disclosure | Owner decisions [recorded](CLEARANCE.md) |
| Contributing, conduct, citation, templates | [Contributing](../../CONTRIBUTING.md), [conduct](../../CODE_OF_CONDUCT.md), [citation](../../CITATION.cff) |
| Security reporting | [Policy](../../SECURITY.md) with contact; GitHub private reporting is enabled at publication |
| Pull request checks | CI runs on pull requests, including forks, with read-only permissions |
| Release notes, changelog | [Draft](../releases/v0.1.0.dev0.md); no tag or release yet |
| Website | Builds for `/karusu`; manual [workflow](../../.github/workflows/pages.yml), not enabled |
| `main` protection, secret scanning, Dependabot alerts | Applied at publication |
| Package index | None planned; package marked `Private :: Do Not Upload` |

## Screening and audit

A full repository audit (self-review, accepted as **PARTIAL**) found no real credential,
private key, personal home path or third-party email in files, history, pull requests or CI
logs. Its limits are in the [clearance record](CLEARANCE.md#audit-limitations-that-stand).
History keeps earlier wording about projects that are not public, local account settings and
the maintainer's email; the owner decided to publish it. A pattern scan is not a guarantee.

## Dependency licenses

Installed metadata, not legal review.

- **Python** (`uv.lock`): MIT, except `packaging` (Apache-2.0 or BSD-2-Clause), `Pygments`
  (BSD-2-Clause) and `typing_extensions` (PSF-2.0). Not bundled in KARUSU's packages.
- **Website** (`website/package-lock.json`): mostly MIT, also Apache-2.0, ISC, BSD, 0BSD,
  BlueOak-1.0.0 and CC0-1.0; `lightningcss` is MPL-2.0 (build only); optional
  `sharp`/`libvips` binaries, unused by the site, include LGPL-3.0-or-later. The built site
  includes Starlight and Pagefind code under MIT.
- `pip-audit` and `npm audit` reported no known vulnerability on 2026-12-01.

## Remaining risks

- No trademark search; similar names exist.
- No independent human review or legal verification.
- Python dependencies have no automated vulnerability audit (B-63).
- Product limits: B-48, B-58, B-59; Linux only; CI on one Python version.
- Concept artwork shows unimplemented features and is labelled where presented.
