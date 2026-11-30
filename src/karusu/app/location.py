"""Which store belongs to a repository, who may use it, and the interface preferences.

State lives outside the repository, one directory per working tree:
`<state directory>/workspaces/<name>-<digest of the path>/`.
"""

import contextlib
import fcntl
import hashlib
import json
import os
import re
import tempfile
from collections.abc import Mapping
from dataclasses import asdict, dataclass, fields
from pathlib import Path

from karusu.domain import RepositoryContext, Workspace
from karusu.repository import RepositorySnapshot
from karusu.storage import WorkspaceStore

DATABASE = "workspace.db"
PREFERENCES = "preferences.json"
LOCK = "lock"
LAYOUTS = ("dual", "quad", "focus")
PANES = ("execution", "planning", "workspace", "environment")
_MAX_PREFERENCES_BYTES = 64 * 1024


class WorkspaceError(Exception):
    """The workspace cannot be opened. The message is safe to show."""


@dataclass
class Preferences:
    """Interface choices only. Nothing here carries authority."""

    layout: str = "dual"
    pane: str = "planning"
    mission_id: str = ""
    scenario: str = "succeeds"


def default_state_directory(environment: Mapping[str, str] | None = None) -> Path:
    environment = os.environ if environment is None else environment
    base = environment.get("XDG_STATE_HOME", "")
    if not os.path.isabs(base):  # The specification says to ignore a relative value.
        base = str(Path(environment.get("HOME") or Path.home()) / ".local" / "state")
    return Path(base) / "karusu"


def workspace_directory(state_directory: Path, root: Path) -> Path:
    name = re.sub(r"[^A-Za-z0-9._-]+", "-", root.name).strip("-.")[:40] or "workspace"
    digest = hashlib.sha256(os.fsencode(root)).hexdigest()[:16]
    return state_directory / "workspaces" / f"{name}-{digest}"


class WorkspaceLock:
    """One KARUSU process per workspace, so a live run is never mistaken for a dead one."""

    def __init__(self, directory: Path) -> None:
        directory.mkdir(mode=0o700, parents=True, exist_ok=True)
        self._handle: int | None = os.open(directory / LOCK, os.O_RDWR | os.O_CREAT, 0o600)
        try:
            fcntl.flock(self._handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except OSError:
            self.release()
            raise WorkspaceError("this workspace is already open in another KARUSU") from None

    def release(self) -> None:
        if self._handle is not None:
            os.close(self._handle)  # Closing releases the lock.
            self._handle = None


def open_store(directory: Path, snapshot: RepositorySnapshot) -> tuple[WorkspaceStore, bool]:
    """Open this repository's store, creating it the first time. Returns whether it is new."""
    root = Path(snapshot.root)
    database = directory / DATABASE
    if database.exists():
        store = WorkspaceStore.open(database)
        if store.workspace.repository.root != str(root):
            store.close()
            raise WorkspaceError("the stored workspace belongs to a different repository path")
        return store, False
    workspace = Workspace(
        name=snapshot.name[:200],
        repository=RepositoryContext(root=str(root), remote_url=snapshot.remote),
    )
    return WorkspaceStore.create(database, workspace), True


def load_preferences(directory: Path) -> Preferences:
    """Stored preferences, or the defaults for anything missing or unreadable."""
    try:
        with (directory / PREFERENCES).open("rb") as stream:
            data = json.loads(stream.read(_MAX_PREFERENCES_BYTES))
    except (OSError, ValueError, RecursionError):
        data = {}
    if not isinstance(data, dict):
        data = {}
    known = {
        item.name: data[item.name]
        for item in fields(Preferences)
        if isinstance(data.get(item.name), str)
    }
    preferences = Preferences(**known)
    if preferences.layout not in LAYOUTS:
        preferences.layout = Preferences.layout
    if preferences.pane not in PANES:
        preferences.pane = Preferences.pane
    return preferences


def save_preferences(directory: Path, preferences: Preferences) -> None:
    """Replace the file atomically."""
    handle, name = tempfile.mkstemp(dir=directory, prefix=".preferences-", suffix=".tmp")
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            json.dump(asdict(preferences), stream, indent=2)
        os.replace(name, directory / PREFERENCES)
    finally:
        with contextlib.suppress(FileNotFoundError):
            os.unlink(name)
