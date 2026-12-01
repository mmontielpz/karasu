"""Read-only, bounded Git inspection, including repositories configured to run programs."""

import asyncio
import os
import sys
import time
from collections.abc import Coroutine
from pathlib import Path
from typing import Any

import pytest
from cli_double import alive
from gitrepo import fingerprint, git, make_repo

from karusu import repository
from karusu.environment import inspect_environment
from karusu.repository import (
    Change,
    NotARepositoryError,
    RepositoryError,
    find_root,
    git_version,
    inspect,
    read_text_file,
    sanitize_remote,
)


def bounded(coroutine: Coroutine) -> Any:
    return asyncio.run(asyncio.wait_for(coroutine, 30))


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    return make_repo(tmp_path / "repo")


def test_the_root_is_found_from_anywhere_inside(repo: Path) -> None:
    assert bounded(find_root(repo / "src")) == repo.resolve()


def test_other_directories_are_refused_plainly(tmp_path: Path) -> None:
    (tmp_path / "plain").mkdir()
    with pytest.raises(NotARepositoryError, match="not inside a Git working tree"):
        bounded(find_root(tmp_path / "plain"))
    with pytest.raises(RepositoryError, match="not a directory"):
        bounded(find_root(tmp_path / "absent"))


def test_a_bare_repository_has_no_working_tree(tmp_path: Path) -> None:
    bare = tmp_path / "bare.git"
    bare.mkdir()
    git(bare, "init", "-q", "--bare")
    with pytest.raises(NotARepositoryError):
        bounded(find_root(bare))


def test_snapshot_reports_identity_status_and_files(repo: Path) -> None:
    (repo / "src" / "app.py").write_text("changed\n")
    (repo / "notes.md").write_text("new\n")
    (repo / ".gitignore").write_text("ignored.txt\n")
    (repo / "ignored.txt").write_text("secret\n")
    snapshot = bounded(inspect(repo))
    assert (snapshot.name, snapshot.branch) == ("repo", "main")
    assert snapshot.head == git(repo, "rev-parse", "HEAD").strip()
    assert set(snapshot.changes) == {
        Change(" M", "src/app.py"),
        Change("??", "notes.md"),
        Change("??", ".gitignore"),
    }
    assert snapshot.files == (".gitignore", "README.md", "notes.md", "src/app.py")
    assert snapshot.documents == ("README.md", "notes.md")
    assert snapshot.remote is None


def test_renames_and_awkward_names_are_parsed(repo: Path) -> None:
    git(repo, "mv", "README.md", "read me.md")
    (repo / "new\nline").write_text("x")
    changes = bounded(inspect(repo)).changes
    assert Change("R ", "read me.md") in changes
    assert Change("??", "new\nline") in changes
    assert not any(change.path == "README.md" for change in changes)


def test_unborn_and_detached_heads(tmp_path: Path) -> None:
    empty = make_repo(tmp_path / "empty", {})
    snapshot = bounded(inspect(empty))
    assert (snapshot.branch, snapshot.head, snapshot.files) == ("main", None, ())
    detached = make_repo(tmp_path / "detached")
    git(detached, "checkout", "-q", "--detach")
    snapshot = bounded(inspect(detached))
    assert snapshot.branch is None and snapshot.head


def test_worktrees_are_discovered(repo: Path, tmp_path: Path) -> None:
    git(repo, "worktree", "add", "-q", "-b", "side", str(tmp_path / "side tree"))
    trees = bounded(inspect(repo)).worktrees
    assert [(Path(t.path).name, t.branch) for t in trees] == [
        ("repo", "main"),
        ("side tree", "side"),
    ]
    assert bounded(find_root(tmp_path / "side tree")).name == "side tree"


@pytest.mark.parametrize(
    ("url", "shown"),
    [
        ("https://user:tok3n@host.example/a/b.git", "https://host.example/a/b.git"),
        ("https://host.example:8443/a.git?token=x#y", "https://host.example:8443/a.git"),
        ("ssh://git@host.example/a.git", "ssh://host.example/a.git"),
        ("git@host.example:a/b.git", "host.example:a/b.git"),
        ("/srv/git/a.git", "/srv/git/a.git"),
        ("", None),
        ("https://host.example/\x1b[31m", None),
    ],
)
def test_remote_addresses_lose_credentials(url: str, shown: str | None) -> None:
    assert sanitize_remote(url) == shown


def test_the_remote_is_reported_without_credentials(repo: Path) -> None:
    git(repo, "remote", "add", "origin", "https://me:secret@host.example/x.git")
    assert bounded(inspect(repo)).remote == "https://host.example/x.git"


# Read-only behaviour


def test_inspection_changes_nothing_even_with_a_stale_index(repo: Path) -> None:
    later = time.time() + 60
    os.utime(repo / "README.md", (later, later))  # Plain `git status` would rewrite the index.
    before = fingerprint(repo)
    bounded(inspect(repo))
    bounded(find_root(repo))
    assert fingerprint(repo) == before


def _trap(path: Path, marker: Path) -> str:
    path.write_text(f"#!/bin/sh\necho ran >> '{marker}'\ncat 2>/dev/null\n")
    path.chmod(0o755)
    return str(path)


@pytest.fixture
def hostile(repo: Path, tmp_path: Path) -> tuple[Path, Path]:
    """A repository whose configuration asks Git to run a program while looking at it."""
    marker = tmp_path / "marker"
    program = _trap(tmp_path / "trap.sh", marker)
    (repo / ".gitattributes").write_text("*.md filter=evil\n*.py filter=a.b=c\n")
    for key, value in (
        ("core.fsmonitor", program),
        ("filter.evil.clean", program),
        ("filter.evil.smudge", program),
        ("filter.evil.required", "true"),
        ("filter.a.b=c.process", program),
        ("core.pager", program),
    ):
        git(repo, "config", "--file", str(repo / ".git" / "config"), key, value)
    hooks = repo / ".git" / "hooks"
    _trap(hooks / "post-index-change", marker)
    later = time.time() + 60
    for name in ("README.md", "src/app.py"):
        os.utime(repo / name, (later, later))
    return repo, marker


def test_configured_programs_never_run(hostile: tuple[Path, Path]) -> None:
    root, marker = hostile
    snapshot = bounded(inspect(root))
    assert not marker.exists()
    assert "README.md" in snapshot.files


def test_the_hostile_fixture_really_would_run_programs(hostile: tuple[Path, Path]) -> None:
    root, marker = hostile
    git(root, "config", "--unset", "filter.a.b=c.process")
    git(root, "status")
    assert marker.exists()


def test_inherited_git_variables_cannot_redirect_inspection(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    other = make_repo(tmp_path / "other", {"other.txt": "x"})
    monkeypatch.setenv("GIT_DIR", str(other / ".git"))
    monkeypatch.setenv("GIT_WORK_TREE", str(other))
    assert "README.md" in bounded(inspect(repo)).files


def test_only_fixed_read_only_queries_run(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    calls: list[tuple[str, ...]] = []
    real = asyncio.create_subprocess_exec

    async def record(*argv: str, **options: object):
        calls.append(argv)
        assert options["start_new_session"] and "shell" not in options
        return await real(*argv, **options)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", record)
    bounded(inspect(repo))
    bounded(find_root(repo))
    bounded(git_version())
    assert {argv[4] for argv in calls} == {
        "config",
        "symbolic-ref",
        "rev-parse",
        "status",
        "worktree",
        "ls-files",
        "version",
    }
    for argv in calls:
        assert argv[1:3] == ("--no-optional-locks", "-C")
        if argv[4] == "worktree":
            assert argv[5] == "list"
        if argv[4] == "config":
            assert any(flag in argv for flag in ("--get", "--get-regexp"))


def test_a_git_program_inside_the_repository_is_refused(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    marker = tmp_path / "marker"
    _trap(repo / "git", marker)
    monkeypatch.setenv("PATH", f"{repo}{os.pathsep}{os.environ['PATH']}")
    with pytest.raises(RepositoryError, match="located in the repository"):
        bounded(inspect(repo))
    monkeypatch.chdir(repo)
    monkeypatch.setenv("PATH", ".")
    with pytest.raises(RepositoryError, match="not available"):
        bounded(inspect(repo))
    assert not marker.exists()


def test_missing_git_is_reported(repo: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setenv("PATH", str(repo / "src"))
    with pytest.raises(RepositoryError, match="not available"):
        bounded(inspect(repo))
    assert bounded(git_version()) is None


# Bounds


def test_long_listings_are_shortened_and_marked(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for index in range(6):
        (repo / f"extra-{index}").write_text("x")
    monkeypatch.setattr(repository, "MAX_FILES", 3)
    monkeypatch.setattr(repository, "MAX_CHANGES", 2)
    snapshot = bounded(inspect(repo))
    assert (len(snapshot.files), snapshot.files_truncated) == (3, True)
    assert (len(snapshot.changes), snapshot.changes_truncated) == (2, True)


def test_output_is_capped_and_a_cut_entry_dropped(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A host's own filter settings, such as git-lfs on CI runners, must not fill the tiny cap.
    alone = {"GIT_CONFIG_NOSYSTEM": "1", "GIT_CONFIG_GLOBAL": "/dev/null"}
    monkeypatch.setattr(repository, "_FIXED", repository._FIXED | alone)
    monkeypatch.setattr(repository, "MAX_OUTPUT_BYTES", 60)
    for index in range(40):
        (repo / f"a-fairly-long-file-name-{index:02}").write_text("x")
    snapshot = bounded(inspect(repo))
    assert snapshot.files_truncated
    assert all((repo / name).exists() for name in snapshot.files)


def test_output_larger_than_a_pipe_is_cut_without_stalling(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    for index in range(900):  # About 180 KB of names, more than a pipe holds.
        (repo / f"{index:04}-{'n' * 195}").write_text("")
    monkeypatch.setattr(repository, "MAX_OUTPUT_BYTES", 500)
    monkeypatch.setattr(repository, "TIMEOUT_SECONDS", 5.0)
    snapshot = bounded(inspect(repo))
    assert snapshot.files_truncated and snapshot.changes_truncated


def test_a_stalled_git_is_killed_with_its_helpers(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    bin_directory = tmp_path / "bin"
    bin_directory.mkdir()
    pids = tmp_path / "pids"
    (bin_directory / "git").write_text(
        f"#!{sys.executable}\n"
        "import os, subprocess, sys, time\n"
        "child = subprocess.Popen([sys.executable, '-c', 'import time; time.sleep(60)'])\n"
        f"open({str(pids)!r}, 'w').write(f'{{os.getpid()}} {{child.pid}}')\n"
        "time.sleep(60)\n"
    )
    (bin_directory / "git").chmod(0o755)
    monkeypatch.setenv("PATH", str(bin_directory))
    monkeypatch.setattr(repository, "TIMEOUT_SECONDS", 1.0)
    started = time.monotonic()
    with pytest.raises(RepositoryError, match="in time"):
        bounded(find_root(repo))
    assert time.monotonic() - started < 10
    deadline = time.monotonic() + 5
    while any(alive(int(pid)) for pid in pids.read_text().split()):
        assert time.monotonic() < deadline, "a process outlived the timeout"
        time.sleep(0.02)


# File preview


def test_text_files_are_previewed_within_bounds(
    repo: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    assert read_text_file(repo, "README.md") == ("# Demo\n", False)
    monkeypatch.setattr(repository, "MAX_PREVIEW_BYTES", 3)
    assert read_text_file(repo, "README.md") == ("# D", True)


@pytest.mark.parametrize("name", ["escape", "../outside", "binary", "pipe", "src", "absent"])
def test_unsafe_or_unreadable_files_are_not_previewed(
    repo: Path, tmp_path: Path, name: str
) -> None:
    (tmp_path / "outside").write_text("private")
    (repo / "escape").symlink_to(tmp_path / "outside")
    (repo / "binary").write_bytes(b"a\0b")
    os.mkfifo(repo / "pipe")  # Opening it would block forever.
    with pytest.raises(RepositoryError):
        read_text_file(repo, name)


# Environment


def test_environment_facts_are_observed_not_executed(
    repo: Path, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    (repo / "pyproject.toml").write_text("")
    monkeypatch.delenv("VIRTUAL_ENV", raising=False)
    report = bounded(inspect_environment(repo))
    runtime = {fact.label: fact for fact in report.runtime}
    assert runtime["Git"].ok and runtime["Git"].value.startswith("git version")
    assert runtime["Python"].ok and sys.executable in runtime["Python"].value
    assert runtime["Active virtual environment"].value == "none"
    assert report.project[1].value == "pyproject.toml"
