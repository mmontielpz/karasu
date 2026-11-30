# Reuse Manifest

Provenance record for any code, asset or substantial design taken from outside this
repository. **No external code or assets have been copied.** One process description is
adapted (R-001). Third-party packages installed as dependencies are tracked in `uv.lock`.

## Candidate sources

| Source | Intended use | Authorization |
| --- | --- | --- |
| T-Platform | Selective component reuse | Not granted. A local preservation copy exists outside this repository (KARUSU-002B); preservation is not permission to reuse. |
| TAKO | Adapt provider and safety patterns | Source-level extraction or derivation not granted. |
| T-Runtime | None: no dependency on the complete runtime | Not applicable. |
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
| R-001 | `mmontielpz/ai-sdlc-lite` at `db18f9da5652872fbdd31c05e605083979c58ab9`: `AGENTS.md`, `WORKFLOW.md`, `README.md`, `TASK.md`, `CHECKLIST.md`, `.agents/skills/ai-sdlc-lite/SKILL.md` | AI-SDLC Lite contributors; MIT | Pattern, summarized in new wording; no tooling or templates taken | `AGENTS.md` (documentation; no tests) | KARUSU-004 brief, 2026-11-29: align `AGENTS.md`. Terms under a future KARUSU license not addressed. |

### R-001 notes

- Adopted: Bound, Observe, Verify; the two owner gates; stop conditions including the retry
  limit; outcome vocabulary; action-specific authorization.
- Not adopted: the `ai-sdlc` CLI, result contracts and templates, checkpoint files, timed
  micro-cycles and evidence-dimension reporting.
- Reviewed for secrets and private data: none carried over.
