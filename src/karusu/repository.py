"""Read-only inspection of a local Git repository.

Only a fixed set of Git queries runs, as argument vectors without a shell, each bounded in time
and output. A repository's own configuration can name programs for Git to run, so those hooks
into Git are switched off and nothing is allowed to refresh the index or fetch. This protects
against ordinary side effects and configured helpers; it is not a sandbox.
"""

import asyncio
import contextlib
import os
import re
import shutil
import signal
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit, urlunsplit

TIMEOUT_SECONDS = 10.0
MAX_OUTPUT_BYTES = 2 * 1024 * 1024
MAX_FILES = 5000
MAX_CHANGES = 500
MAX_PREVIEW_BYTES = 64 * 1024

# Passed through to Git. Anything else, including every inherited `GIT_*`, is dropped.
_ENVIRONMENT = ("PATH", "HOME", "XDG_CONFIG_HOME", "LANG", "LC_CTYPE")
_FIXED = {
    "LC_ALL": "C",
    "GIT_OPTIONAL_LOCKS": "0",  # Never rewrite the index while looking.
    "GIT_TERMINAL_PROMPT": "0",
    "GIT_PAGER": "cat",
    "GIT_NO_LAZY_FETCH": "1",
    "GIT_ALLOW_PROTOCOL": "",
}
_CONFIG = {
    "core.fsmonitor": "false",
    "core.hooksPath": os.devnull,
    "core.untrackedCache": "false",
    "core.pager": "cat",
    "log.showSignature": "false",
    "submodule.recurse": "false",
}


class RepositoryError(Exception):
    """The directory cannot be inspected. The message is safe to show."""


class NotARepositoryError(RepositoryError):
    """The directory is not inside a Git working tree."""


@dataclass(frozen=True)
class Change:
    code: str  # Git's two status letters, for example " M" or "??".
    path: str


@dataclass(frozen=True)
class Worktree:
    path: str
    head: str | None = None
    branch: str | None = None
    notes: tuple[str, ...] = ()  # For example "bare", "detached", "locked", "prunable".


@dataclass(frozen=True)
class RepositorySnapshot:
    """What Git reported at one moment."""

    root: str
    branch: str | None  # None when HEAD is detached.
    head: str | None  # None before the first commit.
    changes: tuple[Change, ...] = ()
    worktrees: tuple[Worktree, ...] = ()
    files: tuple[str, ...] = ()
    remote: str | None = None  # Without any embedded credentials.
    changes_truncated: bool = False
    files_truncated: bool = False

    @property
    def name(self) -> str:
        return Path(self.root).name or self.root

    @property
    def documents(self) -> tuple[str, ...]:
        return tuple(path for path in self.files if path.endswith(".md"))


@dataclass(frozen=True)
class _Result:
    code: int
    output: bytes
    error: str
    truncated: bool = False


def _executable(root: Path | None, environment: Mapping[str, str]) -> str:
    found = shutil.which("git", path=environment.get("PATH"))
    if found is None or not os.path.isabs(found):
        raise RepositoryError("Git is not available on PATH")
    if root is not None and Path(found).resolve().is_relative_to(root):
        raise RepositoryError("refusing to run a Git executable located in the repository")
    return found


def _environment(overrides: Mapping[str, str]) -> dict[str, str]:
    environment = {name: os.environ[name] for name in _ENVIRONMENT if name in os.environ}
    environment.update(_FIXED)
    environment["GIT_CONFIG_COUNT"] = str(len(overrides))
    for index, (key, value) in enumerate(overrides.items()):
        environment[f"GIT_CONFIG_KEY_{index}"] = key
        environment[f"GIT_CONFIG_VALUE_{index}"] = value
    return environment


async def _read(stream: asyncio.StreamReader, limit: int) -> tuple[bytes, bool]:
    data = bytearray()
    while chunk := await stream.read(65536):
        data += chunk
        if len(data) > limit:
            return bytes(data[:limit]), True
    return bytes(data), False


async def _drain(stream: asyncio.StreamReader, keep: int = 2000) -> bytes:
    kept = bytearray()
    while chunk := await stream.read(65536):
        kept += chunk[: max(0, keep - len(kept))]
    return bytes(kept)


async def _run(
    directory: Path,
    *arguments: str,
    overrides: Mapping[str, str] = _CONFIG,
    root: Path | None = None,
    limit: int | None = None,
    timeout: float | None = None,
) -> _Result:
    limit = MAX_OUTPUT_BYTES if limit is None else limit
    timeout = TIMEOUT_SECONDS if timeout is None else timeout
    environment = _environment(overrides)
    git = _executable(root or directory, environment)
    try:
        process = await asyncio.create_subprocess_exec(
            git,
            "--no-optional-locks",
            "-C",
            str(directory),
            *arguments,
            stdin=asyncio.subprocess.DEVNULL,
            stdout=asyncio.subprocess.PIPE,
            stderr=asyncio.subprocess.PIPE,
            env=environment,
            start_new_session=True,
        )
    except OSError as error:
        raise RepositoryError(f"Git could not be started: {error.strerror}") from error
    errors = asyncio.ensure_future(_drain(process.stderr))
    try:
        async with asyncio.timeout(timeout):
            output, truncated = await _read(process.stdout, limit)
            if truncated:
                _kill(process)
            code = await process.wait()
            message = (await errors).decode("utf-8", "replace").strip()
    except TimeoutError as error:
        raise RepositoryError("Git did not answer in time") from error
    finally:
        _kill(process)
        errors.cancel()
        with contextlib.suppress(asyncio.CancelledError):
            await errors
        await process.wait()
    return _Result(0 if truncated else code, output, message, truncated)


def _kill(process: asyncio.subprocess.Process) -> None:
    """End the whole process group, so no helper Git started is left behind."""
    if process.returncode is None:
        with contextlib.suppress(ProcessLookupError, PermissionError):
            os.killpg(process.pid, signal.SIGKILL)


def _text(data: bytes) -> str:
    return data.decode("utf-8", "replace").removesuffix("\n")


def _entries(result: _Result) -> list[str]:
    """NUL-terminated entries; a cut-off final entry is discarded."""
    parts = result.output.split(b"\0")[:-1]
    return [part.decode("utf-8", "replace") for part in parts]


async def find_root(path: Path | str) -> Path:
    """The top of the working tree containing `path`."""
    directory = Path(path).expanduser()
    if not directory.is_dir():
        raise RepositoryError(f"not a directory: {directory}")
    directory = directory.resolve()
    result = await _run(directory, "rev-parse", "--show-toplevel")
    if result.code != 0:
        if "not a git repository" in result.error or "must be run in a work tree" in result.error:
            raise NotARepositoryError(f"not inside a Git working tree: {directory}")
        raise RepositoryError(f"Git refused to inspect {directory}: {result.error[:300]}")
    return Path(_text(result.output)).resolve()


async def _hardened(root: Path) -> dict[str, str]:
    """The fixed overrides, plus one disabling each content filter the configuration names."""
    result = await _run(
        root, "config", "--null", "--name-only", "--get-regexp", r"^filter\.", root=root
    )
    if result.code not in (0, 1) or result.truncated:
        raise RepositoryError("Git configuration could not be read safely")
    overrides = dict(_CONFIG)
    for key in _entries(result):
        name = key.removeprefix("filter.").rpartition(".")[0]
        if name:
            for setting, value in (("clean", ""), ("smudge", ""), ("process", "")):
                overrides[f"filter.{name}.{setting}"] = value
            overrides[f"filter.{name}.required"] = "false"
    return overrides


def sanitize_remote(url: str) -> str | None:
    """A remote address with user names, passwords, queries and fragments removed."""
    url = url.strip()
    if not url or not url.isprintable():
        return None
    if "://" in url:
        parts = urlsplit(url)
        host = parts.netloc.rpartition("@")[2]
        return urlunsplit((parts.scheme, host, parts.path, "", ""))[:2048] or None
    # The short `user@host:path` form.
    return re.sub(r"^[^/@]*@", "", url)[:2048] or None


def _changes(entries: list[str]) -> list[Change]:
    changes, index = [], 0
    while index < len(entries):
        entry = entries[index]
        index += 1
        if len(entry) < 4:
            continue
        changes.append(Change(entry[:2], entry[3:]))
        if "R" in entry[:2] or "C" in entry[:2]:
            index += 1  # The following entry is the original name.
    return changes


def _worktrees(text: str) -> tuple[Worktree, ...]:
    trees = []
    for block in text.split("\n\n"):
        fields: dict[str, str] = {}
        for line in block.splitlines():
            key, _, value = line.partition(" ")
            fields[key] = value
        if "worktree" not in fields:
            continue
        head = fields.get("HEAD", "")
        trees.append(
            Worktree(
                path=fields["worktree"],
                head=head if head.strip("0") else None,
                branch=fields.get("branch", "").removeprefix("refs/heads/") or None,
                notes=tuple(
                    key for key in ("bare", "detached", "locked", "prunable") if key in fields
                ),
            )
        )
    return tuple(trees)


async def inspect(root: Path | str) -> RepositorySnapshot:
    """One snapshot of the repository whose working tree starts at `root`."""
    root = Path(root).resolve()
    overrides = await _hardened(root)

    async def query(*arguments: str, accept: tuple[int, ...] = (0,)) -> _Result:
        result = await _run(root, *arguments, overrides=overrides, root=root)
        if result.code not in accept:
            raise RepositoryError(f"git {arguments[0]} failed: {result.error[:300]}")
        return result

    branch = await query("symbolic-ref", "--quiet", "--short", "HEAD", accept=(0, 1))
    head = await query("rev-parse", "--quiet", "--verify", "HEAD", accept=(0, 1))
    status = await query(
        "status", "--porcelain=v1", "-z", "--untracked-files=normal", "--ignore-submodules=all"
    )
    trees = await query("worktree", "list", "--porcelain")
    files = await query("ls-files", "-z", "--cached", "--others", "--exclude-standard")
    remote = await query("config", "--get", "remote.origin.url", accept=(0, 1))
    changes = _changes(_entries(status))
    names = sorted(set(_entries(files)))
    return RepositorySnapshot(
        root=str(root),
        branch=_text(branch.output) or None,
        head=_text(head.output) or None,
        changes=tuple(changes[:MAX_CHANGES]),
        changes_truncated=status.truncated or len(changes) > MAX_CHANGES,
        worktrees=_worktrees(_text(trees.output)),
        files=tuple(names[:MAX_FILES]),
        files_truncated=files.truncated or len(names) > MAX_FILES,
        remote=sanitize_remote(_text(remote.output)),
    )


@dataclass(frozen=True)
class IndexState:
    """HEAD and the index exactly, as path -> "mode object-id"."""

    head: str
    committed: Mapping[str, str]
    staged: Mapping[str, str]


async def index_state(root: Path | str) -> IndexState:
    """Refuses anything that would make the index an unreliable description of the tree:
    unmerged entries, assume-unchanged or skip-worktree flags, and cut output.
    """
    root = Path(root).resolve()
    overrides = await _hardened(root)

    async def query(*arguments: str) -> _Result:
        result = await _run(root, *arguments, overrides=overrides, root=root)
        if result.code != 0 or result.truncated:
            raise RepositoryError(f"git {arguments[0]} failed or returned too much")
        return result

    head = _text((await query("rev-parse", "--verify", "HEAD")).output)
    committed = {}
    for entry in _entries(await query("ls-tree", "-r", "-z", "--full-tree", "HEAD")):
        meta, _, path = entry.partition("\t")
        mode, _, oid = meta.split(" ")
        committed[path] = f"{mode} {oid}"
    staged = {}
    for entry in _entries(await query("ls-files", "--stage", "-z")):
        meta, _, path = entry.partition("\t")
        mode, oid, stage = meta.split(" ")
        if stage != "0":
            raise RepositoryError("the index has unmerged entries")
        staged[path] = f"{mode} {oid}"
    if any(not entry.startswith("H ") for entry in _entries(await query("ls-files", "-v", "-z"))):
        raise RepositoryError("the index hides changes with per-file flags")
    return IndexState(head=head, committed=committed, staged=staged)


async def git_version() -> str | None:
    """The installed Git's version line, or None."""
    try:
        result = await _run(Path("/"), "version", root=Path("/nonexistent"))
    except RepositoryError:
        return None
    return _text(result.output)[:100] if result.code == 0 else None


def read_text_file(root: Path | str, path: str) -> tuple[str, bool]:
    """Up to `MAX_PREVIEW_BYTES` of a text file inside the repository, and whether it was cut."""
    root = Path(root).resolve()
    try:
        target = (root / path).resolve(strict=True)
        if not target.is_relative_to(root) or not target.is_file():
            raise RepositoryError("only regular files inside the repository can be shown")
        with target.open("rb") as stream:
            data = stream.read(MAX_PREVIEW_BYTES + 1)
    except (OSError, RuntimeError) as error:  # RuntimeError: symlink loop before 3.13
        raise RepositoryError("the file cannot be read") from error
    if b"\0" in data:
        raise RepositoryError("binary files are not shown")
    return data[:MAX_PREVIEW_BYTES].decode("utf-8", "replace"), len(data) > MAX_PREVIEW_BYTES
