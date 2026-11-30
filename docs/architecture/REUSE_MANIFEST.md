# Reuse Manifest

Provenance record for any code, asset or substantial design taken from outside this
repository. **No external code or assets have been extracted.** Third-party packages
installed as dependencies are tracked in `uv.lock`, not here.

## Candidate sources

| Source | Intended use | Authorization |
| --- | --- | --- |
| T-Platform | Selective component reuse | Not granted. A local preservation copy exists outside this repository (KARUSU-002B); preservation is not permission to reuse. |
| TAKO | Adapt provider and safety patterns | Source-level extraction or derivation not granted. |
| T-Runtime | None: no dependency on the complete runtime | Not applicable. |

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
| _none_ | | | | | |
