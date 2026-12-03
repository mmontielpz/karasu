"""Active-surface public identity regression guards for KARASU (Reference Pattern v3).

Preserves legitimate backward-compatibility aliases (pyproject.toml `karusu` script,
`$XDG_STATE_HOME/karusu` state path), internal `src/karusu/` package namespace,
and historical records (ADRs, CHANGELOG.md, v0.1.0.dev0 release notes).
"""

from __future__ import annotations

import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent

ACTIVE_PUBLIC_FILES = (
    "README.md",
    "CITATION.cff",
    "CONTRIBUTING.md",
    "SECURITY.md",
    ".github/ISSUE_TEMPLATE/config.yml",
    "website/astro.config.mjs",
    "website/README.md",
)


def test_active_public_surfaces_use_canonical_karasu_urls_and_cli() -> None:
    legacy_url = re.compile(
        r"https://(?:github\.com/mmontielpz/karusu|mmontielpz\.github\.io/karusu)\b"
    )
    legacy_primary_cli = re.compile(r"\buv run karusu\b")
    legacy_heading = re.compile(r"^#\s+KARUSU\b", re.MULTILINE)
    violations: list[str] = []
    for rel in ACTIVE_PUBLIC_FILES:
        text = (ROOT / rel).read_text(encoding="utf-8")
        for label, rx in (
            ("legacy repo/Pages URL", legacy_url),
            ("legacy primary CLI invocation", legacy_primary_cli),
            ("obsolete public heading", legacy_heading),
        ):
            for match in rx.finditer(text):
                line_no = text[: match.start()].count("\n") + 1
                violations.append(f"{rel}:{line_no} [{label}] {match.group(0)!r}")
    assert violations == [], "Obsolete public identity found:\n" + "\n".join(violations)


def test_pyproject_exposes_canonical_karasu_and_legacy_karusu_cli() -> None:
    pyproject = (ROOT / "pyproject.toml").read_text(encoding="utf-8")
    assert 'karasu = "karusu.cli:main"' in pyproject
    assert 'karusu = "karusu.cli:main"' in pyproject
    assert 'Repository = "https://github.com/mmontielpz/karasu"' in pyproject
