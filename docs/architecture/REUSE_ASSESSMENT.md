# Reuse Assessment: Provider Integration

KARUSU-005, 2026-11-29. Read-only inspection of committed revisions of earlier projects.
**No source or asset was copied.** Authorization status lives in the
[reuse manifest](REUSE_MANIFEST.md).

This page was generalized on 2026-12-01 for publication: implementation detail about projects
that are not public was removed. It remains in the repository history, which the owner
[decided to keep](../engineering/CLEARANCE.md).

## Method and limits

Findings came from reading code. No inspected code or test was run, and statements about vendor
CLI behaviour were verified separately against the installed tool.

## Sources

| Source | Status | License at inspection |
| --- | --- | --- |
| T-Platform | Not public | None found |
| T-Runtime | Not public | None found |
| TAKO | Public | Apache-2.0 with `NOTICE` |

## Ideas carried forward

Written fresh for KARUSU; the provenance entry is R-002.

- One non-interactive process per planning turn, with bounded time and output.
- Permissions derived from an authorized scope, failing closed.
- Defensive stream parsing; usage labelled as provider-reported or unknown.
- Cancellation distinct from failure and beating a late success.
- A child environment built from an allowlist, without credential variables.
- Executable discovery that infers no authentication.

No extraction of any component was authorized.
