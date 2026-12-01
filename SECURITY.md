# Security

KARUSU is **experimental, pre-alpha** software. There is no supported version, no security
guarantee and no promised response time.

## Reporting a vulnerability

Report privately: use **Report a vulnerability** on the repository's Security tab, or email
**mmontielpz@gmail.com** with the subject `KARUSU security`. Do not open a public issue,
discussion or pull request with details. Include the revision, what you did, what happened and
the impact. Never send real credentials or other people's data.

## What KARUSU protects, and what it does not

- Live planning is off by default. It runs the vendor CLI without tools inside a sandbox;
  limits are in [ADR-004](docs/architecture/ADR-004-CLAUDE-CODE-PLANNING.md) and
  [provider operation](docs/product/PROVIDERS.md). Everything you type in a live request
  reaches that provider.
- Verified attempts and their limits:
  [ADR-008](docs/architecture/ADR-008-GOVERNED-ATTEMPT.md).
- **No protection is claimed** against another malicious process of the same user, including
  replacement of the provider executable between check and launch (backlog B-48). The process
  scan covers one process and network namespace (B-58).
- KARUSU reads no credential; sign-in belongs to the provider's own tool.
- KARUSU does not encrypt its local state.

## Repository checks

CI runs a [pattern screen](.github/screen.sh) for likely secrets and private paths, uses
actions pinned to commits with read-only permissions, and audits website dependencies. A
pattern screen is not a guarantee, and Python dependencies have no automated vulnerability
audit (B-63).
