"""Throwaway Git repositories, isolated from the machine's Git configuration."""

import hashlib
import os
import shutil
import subprocess
from pathlib import Path


def git(root: Path, *arguments: str) -> str:
    environment = {
        "PATH": os.environ["PATH"],
        "HOME": str(root.parent),
        "GIT_CONFIG_NOSYSTEM": "1",
        "GIT_AUTHOR_NAME": "Test",
        "GIT_AUTHOR_EMAIL": "test@example.invalid",
        "GIT_COMMITTER_NAME": "Test",
        "GIT_COMMITTER_EMAIL": "test@example.invalid",
    }
    # A commit would otherwise start detached maintenance, which keeps writing in `.git`
    # while a test compares fingerprints.
    quiet = ["-c", "maintenance.auto=false", "-c", "gc.auto=0"]
    result = subprocess.run(
        [shutil.which("git"), *quiet, "-C", str(root), *arguments],
        env=environment,
        capture_output=True,
        text=True,
        timeout=30,
        check=True,
    )
    return result.stdout


def make_repo(root: Path, files: dict[str, str] | None = None) -> Path:
    root.mkdir(parents=True)
    git(root, "init", "-q", "-b", "main")
    files = {"README.md": "# Demo\n", "src/app.py": "print()\n"} if files is None else files
    for name, content in files.items():
        path = root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
    if files:
        git(root, "add", "-A")
        git(root, "commit", "-qm", "initial")
    return root


def fingerprint(root: Path) -> dict[str, tuple[str, int]]:
    """Content and modification time of everything under `root`, `.git` included."""
    found = {}
    for path in sorted(root.rglob("*")):
        if path.is_file() and not path.is_symlink():
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            found[str(path.relative_to(root))] = (digest, path.stat().st_mtime_ns)
        else:
            found[str(path.relative_to(root))] = ("-", 0)
    return found
