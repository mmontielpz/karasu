# Security

KARUSU is pre-alpha and unreleased. There is no supported version and no response-time
commitment.

## Reporting

Report privately to the repository owner. Do not open a public issue with details. Before any
publication, a private reporting channel (such as GitHub private vulnerability reporting) must
be enabled and named here; it is **not** configured today.

## What KARUSU protects, and what it does not

- Live planning runs the vendor CLI without tools inside a sandbox; limits are in
  [ADR-004](docs/architecture/ADR-004-CLAUDE-CODE-PLANNING.md) and
  [provider operation](docs/product/PROVIDERS.md).
- Verified attempts and their limits:
  [ADR-008](docs/architecture/ADR-008-GOVERNED-ATTEMPT.md).
- **No protection is claimed** against another malicious process of the same user, including
  replacement of the provider executable between check and launch (backlog B-48).
- KARUSU reads no credential; sign-in belongs to the provider's own tool.
- Local state is not encrypted by KARUSU.

## Repository checks

CI runs a [pattern screen](.github/screen.sh) for likely secrets and private paths, uses
actions pinned to commits and read-only permissions, and audits website dependencies. A
pattern screen is not a guarantee, and Python dependencies have no automated vulnerability
audit.
