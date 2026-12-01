import os
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from pathlib import Path

import pytest

from karusu.domain import (
    Actor,
    ActorKind,
    AgentSession,
    ExecutionScope,
    Mission,
    MissionReport,
    Outcome,
    RepositoryContext,
    SessionKind,
    Workspace,
)
from karusu.providers import instance
from karusu.storage import WorkspaceStore

HUMAN = Actor(ActorKind.HUMAN, "owner")
AGENT = Actor(ActorKind.AGENT, "agent")


@pytest.fixture(autouse=True)
def own_live_claim(monkeypatch: pytest.MonkeyPatch) -> str:
    """Each test claims its own name, so it never contends with a running KARUSU."""
    name = f"karusu-test-{os.getpid()}-{uuid.uuid4().hex}"
    monkeypatch.setattr(instance, "DEFAULT_NAME", name)
    return name


def make_workspace(root: Path, name: str = "demo") -> Workspace:
    root.mkdir(parents=True, exist_ok=True)
    return Workspace(name=name, repository=RepositoryContext(root=str(root)))


def make_scope(**changes: object) -> ExecutionScope:
    values: dict = {"objective": "Add a parser", "acceptance_criteria": ("tests pass",)}
    return ExecutionScope(**values | changes)


def make_report(revision: str = "abc123", outcome: Outcome = Outcome.PASS) -> MissionReport:
    return MissionReport(actor=AGENT, outcome=outcome, result_revision=revision, summary="Done")


@dataclass
class Running:
    mission: Mission
    session: AgentSession


def authorized_mission(store: WorkspaceStore) -> Mission:
    mission = Mission(workspace_id=store.workspace.id, title="Parser", scope=make_scope())
    store.add_mission(mission, AGENT)
    store.submit_mission(mission.id, AGENT)
    return store.authorize_mission(mission.id, HUMAN, scope_revision=1, reference="brief-1")


def running_mission(store: WorkspaceStore) -> Running:
    mission = authorized_mission(store)
    session = AgentSession(
        workspace_id=store.workspace.id, kind=SessionKind.EXECUTION, mission_id=mission.id
    )
    store.add_session(session)
    return Running(store.start_mission(mission.id, session.id, AGENT), session)


def planning_session(store: WorkspaceStore) -> AgentSession:
    session = AgentSession(workspace_id=store.workspace.id, kind=SessionKind.PLANNING)
    store.add_session(session)
    return session


@pytest.fixture(autouse=True)
def isolated_state(tmp_path_factory: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch):
    """No test may touch the real user state directory."""
    monkeypatch.setenv("XDG_STATE_HOME", str(tmp_path_factory.mktemp("xdg-state")))


@pytest.fixture
def workspace(tmp_path: Path) -> Workspace:
    return make_workspace(tmp_path / "repo")


@pytest.fixture
def store_path(tmp_path: Path) -> Path:
    return tmp_path / "state" / "workspace.db"


@pytest.fixture
def store(store_path: Path, workspace: Workspace) -> Iterator[WorkspaceStore]:
    with WorkspaceStore.create(store_path, workspace) as opened:
        yield opened
