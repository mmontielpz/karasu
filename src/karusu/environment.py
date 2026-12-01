"""Read-only facts about the machine and project. Nothing found here is executed except Git."""

import os
import platform
import shutil
import sys
from dataclasses import dataclass
from pathlib import Path

from karusu.repository import git_version

# Presence only; the files are never opened.
PROJECT_FILES = (
    "pyproject.toml",
    "uv.lock",
    ".python-version",
    "requirements.txt",
    "package.json",
    "Cargo.toml",
    "go.mod",
    "Makefile",
    "AGENTS.md",
    ".venv",
)


@dataclass(frozen=True)
class Fact:
    label: str
    value: str
    ok: bool | None = None  # None where neither good nor bad.


@dataclass(frozen=True)
class EnvironmentReport:
    runtime: tuple[Fact, ...]
    project: tuple[Fact, ...]


async def inspect_environment(root: Path | str) -> EnvironmentReport:
    root = Path(root)
    git = await git_version()
    uv = shutil.which("uv")
    virtual = os.environ.get("VIRTUAL_ENV")
    runtime = (
        Fact("Python", f"{platform.python_version()} ({sys.executable})", True),
        Fact("Platform", f"{platform.system()} {platform.release()}"),
        Fact("Git", git or "not available", git is not None),
        Fact("uv", uv or "not found on PATH"),
        Fact("Active virtual environment", virtual or "none"),
    )
    present = [name for name in PROJECT_FILES if (root / name).exists()]
    project = (
        Fact("Project root", str(root)),
        Fact("Project files", ", ".join(present) or "none recognized"),
    )
    return EnvironmentReport(runtime, project)
