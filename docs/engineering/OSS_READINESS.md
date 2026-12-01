# Open-source readiness

State after the [experimental launch](../ROADMAP.md#experimental-open-source-launch), **CLOSED**
on 2026-12-01. KARUSU is public as an Experimental / Pre-alpha pre-release.

- Repository: <https://github.com/mmontielpz/karusu>
- Website: <https://mmontielpz.github.io/karusu/>
- Pre-release: <https://github.com/mmontielpz/karusu/releases/tag/v0.1.0.dev0> (`0654996c46957ab3d6e4611b2d271a05cf7def92`)

## Checklist

| Item | State |
| --- | --- |
| License | Apache-2.0 in [`LICENSE`](../../LICENSE), [`NOTICE`](../../NOTICE); package metadata includes them |
| Brand and artwork | [Brand terms](../../BRANDING.md); owner attestation [recorded](CLEARANCE.md), not independently verified |
| Ownership and disclosure | Owner decisions [recorded](CLEARANCE.md) |
| Contributing, conduct, citation, templates | [Contributing](../../CONTRIBUTING.md), [conduct](../../CODE_OF_CONDUCT.md), [citation](../../CITATION.cff) |
| Security reporting | [Policy](../../SECURITY.md) with contact; GitHub private vulnerability reporting enabled |
| Pull request checks | CI runs on pull requests, including forks, with read-only permissions |
| Release | [Pre-release](https://github.com/mmontielpz/karusu/releases/tag/v0.1.0.dev0) with wheel, source package and unsigned checksums; [changelog](../../CHANGELOG.md) |
| Website | [Deployed](https://mmontielpz.github.io/karusu/) by the manual [workflow](../../.github/workflows/pages.yml) |
| `main` protection | Pull request, up-to-date checks `full`, `website`, `package`, administrators included, no force push or deletion; no approval required (one maintainer); merge commits only |
| Security features | Secret scanning with push protection and Dependabot alerts enabled |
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

- Publication is permanent, including history.
- The social preview image is uploaded by hand; not confirmed.
- No pull request from a fork has exercised the checks; allowed Actions are not restricted.
- Release files are unsigned.
- No trademark search; similar names exist.
- No independent human review or legal verification.
- Python dependencies have no automated vulnerability audit (B-63).
- Product limits: B-48, B-58, B-59; Linux only; CI on one Python version.
- Concept artwork shows unimplemented features and is labelled where presented.
