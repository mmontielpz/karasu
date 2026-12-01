# Open-source readiness

Preparation only. Publication is
[Milestone D](../ROADMAP.md#milestone-d-professional-open-source-publication) and needs the
owner's authorization. State on 2026-12-01.

## Checklist

| Item | State | Needed before publication |
| --- | --- | --- |
| License | **Blocked.** Apache-2.0 preferred candidate; no `LICENSE` | Resolve intellectual property and artwork rights, then the owner decides; add `LICENSE`, `NOTICE`, package metadata |
| Artwork rights | **Blocked.** Copyright and distribution undetermined; no vector originals ([provenance](../product/ASSET_PROVENANCE.md)) | Written determination, or replacement artwork |
| Ownership and reuse | Open: employer or client claims unknown for design influences ([manifest](../architecture/REUSE_MANIFEST.md)) | Review every entry |
| Contributing, conduct | [Drafted](../../CONTRIBUTING.md) | Contribution terms, conduct contact |
| Security policy | [Drafted](../../SECURITY.md) | Enable a private reporting channel |
| Citation | [Drafted](../../CITATION.cff) | Author names, version, license |
| History | Screened below | Owner decision on identities and names |
| Documents and images | Name other private projects | Rewrite, or accept disclosure |
| `main` protection | None under the current plan and visibility | Enable once available |
| Distribution | Package marked `Private :: Do Not Upload`; no tag or release | Versioning and release process |
| Website | [Preview](../../website/README.md), undeployed, `noindex` | Domain, deployment, content review |

## History screening, report only

Pattern scan of all fetched refs at slice time (13 refs, 27 commits). **Nothing was
rewritten.**

| Looked for | Result |
| --- | --- |
| Common credential formats | None found in files or commit messages |
| Personal home-directory paths, free-mail addresses in files | None found |
| Names of other projects | In six documents, including the roadmap, vision and reuse records |
| Commit identities | A **personal email address** appears in commit metadata |
| Large files | Four images between 0.5 and 2.6 MB |

Not covered: text and metadata inside images, other secret formats, unfetched objects and
GitHub-side content such as pull request text. A pattern scan is not clearance.

## Dependency licenses

Installed metadata, not legal review.

- **Python** (`uv.lock`): MIT, except `packaging` (Apache-2.0 or BSD-2-Clause), `Pygments`
  (BSD-2-Clause) and `typing_extensions` (PSF-2.0).
- **Website** (`website/package-lock.json`, build only): mostly MIT, also Apache-2.0, ISC,
  BSD, 0BSD, BlueOak-1.0.0 and CC0-1.0; `lightningcss` is MPL-2.0; optional `sharp`/`libvips`
  binaries, unused by this site, include LGPL-3.0-or-later. Review before distributing any of
  them.
- `npm audit` reported no known vulnerability on 2026-12-01. Python dependencies were **not**
  audited for vulnerabilities.
