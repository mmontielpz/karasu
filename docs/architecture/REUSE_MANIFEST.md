# Reuse Manifest

Provenance record for any code, asset or substantial design taken from outside this
repository. **No external code has been copied.** Owner-supplied artwork was imported (R-005).
One process description is adapted (R-001), one design influence is accepted for internal
development (R-002), one visual technique was suggested by the owner (R-004), and the website and community
files follow AI-SDLC Lite (R-006, R-007). Inspection
findings are in the
[reuse assessment](REUSE_ASSESSMENT.md). Dependencies are tracked in `uv.lock`, and artwork in
the [asset provenance](../product/ASSET_PROVENANCE.md).

## Candidate sources

| Source | Intended use | Authorization |
| --- | --- | --- |
| T-Platform | Selective component reuse | Read-only inspection (KARUSU-005). Extraction not granted. Preservation is not permission to reuse. |
| TAKO | Adapt provider and safety patterns | Read-only inspection (KARUSU-005). Source-level extraction or derivation not granted. |
| T-Runtime | Candidate components only; never the complete runtime | Read-only inspection (KARUSU-005). Extraction not granted. |
| AI-SDLC Lite | Working rules | Alignment authorized by KARUSU-004 (R-001). |

## Required before extraction

Every item needs all of the following, recorded **before** anything is copied:

1. **Origin:** source repository, file paths and exact commit or snapshot checksum.
2. **Ownership:** copyright holders, including contributors and any employer or client claim.
3. **License:** current terms, third-party material inside the item and notices to keep.
4. **Authorization:** the owner's written approval, dated, stating that the item may be
   copied or adapted here and distributed under KARUSU's license.
5. **Classification:** copied verbatim, modified, or reimplemented from a pattern.
6. **Hygiene:** reviewed for secrets, personal data, private endpoints and private names.
7. **Destination:** target path, planned changes and tests that cover it.

If any field is unknown, the item is not reused.

Pattern adaptation also gets an entry. It must be written fresh, without copying source text.

## Register

| ID | Origin and revision | Ownership and license | Classification | Destination | Authorization |
| --- | --- | --- | --- | --- | --- |
| R-001 | `mmontielpz/ai-sdlc-lite` at `9318309c895cfc80cbfeae985b00f9346f835dc4` (previously `db18f9da5652872fbdd31c05e605083979c58ab9`): `AGENTS.md`, `WORKFLOW.md`, `README.md`, `TASK.md`, `CHECKLIST.md`, `RESULT_CONTRACT.md`, `.agents/skills/ai-sdlc-lite/SKILL.md` | AI-SDLC Lite contributors; MIT | Pattern, summarized in new wording; no tooling or templates copied into tracked files | `AGENTS.md` (documentation; no tests) | KARUSU-004 brief, 2026-11-29: align `AGENTS.md`; KARUSU-008B authorization, 2026-11-30: update to the accepted distribution; KARUSU-010-CLOSURE-001, 2026-12-01: move to `2.0.0.dev2`, whose `AGENTS.md`, `WORKFLOW.md` and Skill state the two gates and autonomy between them. Terms under a future KARUSU license not addressed. |
| R-002 | T-Platform, T-Runtime and TAKO ([assessment](REUSE_ASSESSMENT.md); exact revisions are in repository history) | Owner attests the right to use and disclose ([clearance](../engineering/CLEARANCE.md)); not independently verified. TAKO Apache-2.0; the others unlicensed | Ideas only; written fresh, no source text | `src/karusu/providers/`, `dispatch.py`; `tests/test_dispatch.py` | **Conceptually accepted** (KARUSU-006 brief, 2026-11-29). No source extraction. |
| R-003 | Claude Code CLI 2.1.332 help and `code.claude.com/docs`, read 2026-11-29 | Anthropic; documentation and product terms apply | Interface facts only (flags, message shapes); no code or documentation text copied; fixtures hand-written | `src/karusu/providers/claude_code/`; `tests/test_claude_code.py`, `cli_double.py` | KARUSU-006 brief: implement from verified public CLI behavior. |
| R-004 | TAKO, as described in the KARUSU-007 brief; no revision, since no TAKO file was opened for it | TAKO Apache-2.0 | Concept only: mascots defined as pixel grids; no source text or artwork | `src/karusu/design/`; `tests/test_design.py` | KARUSU-007 brief, 2026-11-30: conceptual inspiration only. |
| R-005 | `karusu-branding-v1.zip`, SHA-256 `2c3b3ac1…8ae59` (files in the asset provenance) | Reference images generated with ChatGPT ImageGen in owner-directed sessions (owner statement, KARUSU-008); owner attests distribution rights ([clearance](../engineering/CLEARANCE.md)), not independently verified | Copied verbatim and cropped; raven grids adapted | `assets/canonical/`, `src/karusu/design/`; `tests/test_canonical_assets.py`, `test_design.py` | KARUSU-007A brief, 2026-11-30: local integration. 2026-12-01: distribution under the [brand terms](../../BRANDING.md). |
| R-006 | `mmontielpz/ai-sdlc-lite` website at `5581593` (owner's repository): `website/package.json`, `astro.config.mjs`, `src/content.config.ts` | Owner's project; its terms apply | Approach and pinned versions reused (Astro, Starlight); files written for KARUSU, standard framework boilerplate alike; no artwork, content or components copied | `website/`; `website/tests/static.test.mjs` | KARUSU-PROFESSIONAL-FOUNDATION-001 Gate 1, 2026-12-01: reuse the established website approach. |
| R-007 | `mmontielpz/ai-sdlc-lite` at `5581593`: `SECURITY.md`, `CODE_OF_CONDUCT.md`, issue and pull request templates | Owner's project; MIT | Conventions followed; short sections of the conduct text reused with small changes | Community files | KARUSU-EXPERIMENTAL-OSS-LAUNCH-001 Gate 1, 2026-12-01: use those conventions. |

### R-001 notes

- Adopted: Bound, Observe, Verify; the two owner gates; stop conditions including the retry
  limit; outcome vocabulary; action-specific authorization; since KARUSU-008B, `baseline`
  and `verify` with result contracts for missions on this repository.
- Not adopted: checkpoint files, timed micro-cycles and evidence-dimension reporting.
- Not implemented: any AI-SDLC Lite integration in KARUSU's own source.
- Reviewed for secrets and private data: none carried over.

Accepted distribution, for bounded internal experimental use only:

| Item | Identity |
| --- | --- |
| Version (experimental) | `2.0.0.dev2` |
| Accepted commit (merged as `c864bc8381f230e388efadd609833b7ec22e9812`) | `e37be6c2b07ecd973d275bce7ededbb30b9e3ef9` |
| Wheel SHA-256 (built offline from the accepted commit) | `36d202bcbc96047444acacee0a8e49188d0a9fc45632d82df0c10b65d1f568ba` |
| Installed Skill manifest SHA-256 | `6fd58a4274abefc5f9a7621a8f1874dafafe579ec92d51e50b94318c7cd8e18f` |

Accepted by the owner on 2026-12-01 with a one-time exception for the framework's own
verification limits. Rollback: `2.0.0.dev1` at `9318309c895cfc80cbfeae985b00f9346f835dc4`
(wheel `0a1dfb2953b535a81b0072199ca7f77cb5244638836416ff75cd98f5509720f9`, Skill manifest
`cc2ad13d9b6d4e3f79612181eba7fdac6c970f8d73d1f16302d7edc8ab40d0e7`).

The version string alone does not identify it: check the hashes. The `ai-sdlc` command is a
development tool installed outside this repository, not a package dependency. The Skill it
generates under `.claude/skills/ai-sdlc-lite/` is excluded locally through
`.git/info/exclude` and is not part of this repository.

### R-002 notes

The contract was written after the inspection, so these shared ideas are declared:

- Cancellation overrides a late successful completion (TAKO bridge).
- Authentication that cannot be checked without credentials is reported as unknown (TAKO).
- Usage is optional and absent when unreported (TAKO, T-Runtime).
- Permission denial is its own event (T-Platform, T-Runtime).

Cancellation, authentication status without credential access and reported-only usage are
also requirements of the mission brief. The KARUSU-006 adapter was written without reopening
those sources. Publication was reviewed in the [clearance record](../engineering/CLEARANCE.md).

Hygiene: no source text, secrets or endpoints carried over.

### R-005 notes

- Origin: the owner states the references were generated with ChatGPT ImageGen in
  owner-directed sessions. On 2026-12-01 the owner attested the artwork for distribution and
  set separate [brand terms](../../BRANDING.md); see the
  [clearance record](../engineering/CLEARANCE.md). This is **not** independent legal
  verification, and fields 2 and 3 above rest on that statement.
- Hygiene: imported PNG files hold image data only, with no metadata. No secrets found. The
  concept images show project and mission names as sample content.
