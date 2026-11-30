"""KARUSU-005 domain refinements: requirement binding, limits, permissions and migration."""

import json
import sqlite3
from pathlib import Path

import pytest
from conftest import (
    AGENT,
    HUMAN,
    make_report,
    make_scope,
    planning_session,
    running_mission,
)

from karusu.domain import (
    CONTEXT_BYTES_CEILING,
    CONTEXT_ITEMS_CEILING,
    DEFAULT_MAX_ATTEMPTS,
    MAX_RUNS_PER_REVISION,
    AgentSession,
    AttemptLimitError,
    AuthorizationError,
    ContextLimits,
    ErrorCode,
    Mission,
    MissionStatus,
    Permission,
    RecordStatus,
    Requirement,
    RunStatus,
    SessionKind,
    SessionStatus,
    TransitionError,
    ValidationError,
    Workspace,
)
from karusu.storage import WorkspaceStore, schema


def requirement(store: WorkspaceStore, text: str = "Parse numbers") -> Requirement:
    record = Requirement(workspace_id=store.workspace.id, statement=text)
    store.add_record(record)
    return record


def mission_in(store: WorkspaceStore, status: MissionStatus, record_id: str) -> Mission:
    scope = make_scope(requirement_ids=(record_id,))
    mission = Mission(workspace_id=store.workspace.id, title="Task", scope=scope)
    store.add_mission(mission, AGENT)
    store.submit_mission(mission.id, AGENT)
    if status is MissionStatus.PROPOSED:
        return store.get_mission(mission.id)
    store.authorize_mission(mission.id, HUMAN, scope_revision=1, reference="brief")
    if status is MissionStatus.AUTHORIZED:
        return store.get_mission(mission.id)
    session = AgentSession(
        workspace_id=store.workspace.id, kind=SessionKind.EXECUTION, mission_id=mission.id
    )
    store.add_session(session)
    store.start_mission(mission.id, session.id, AGENT)
    if status is MissionStatus.RUNNING:
        return store.get_mission(mission.id)
    store.report_mission(mission.id, make_report())
    if status is MissionStatus.REJECTED:
        store.reject_mission(
            mission.id, HUMAN, scope_revision=1, result_revision="abc123", reference="no"
        )
    if status is MissionStatus.ACCEPTED:
        store.accept_mission(
            mission.id, HUMAN, scope_revision=1, result_revision="abc123", reference="yes"
        )
    return store.get_mission(mission.id)


@pytest.mark.parametrize("retirement", [RecordStatus.REJECTED, RecordStatus.SUPERSEDED])
@pytest.mark.parametrize("status", [MissionStatus.AUTHORIZED, MissionStatus.RUNNING])
def test_retiring_a_requirement_revokes_authorization(
    store: WorkspaceStore, status: MissionStatus, retirement: RecordStatus
) -> None:
    old, new = requirement(store), requirement(store, "Parse decimals")
    mission = mission_in(store, status, old.id)
    bystander = running_mission(store)
    replacement = new.id if retirement is RecordStatus.SUPERSEDED else None
    store.move_record(old.id, retirement, HUMAN, superseded_by=replacement)

    revoked = store.get_mission(mission.id)
    assert (revoked.status, revoked.approval) == (MissionStatus.DRAFT, None)
    assert revoked.scope.revision == 2
    assert revoked.scope.requirement_ids == (old.id,)  # Rebinding is a deliberate revision.
    assert all(
        session.status is SessionStatus.CLOSED
        for session in store.list_sessions()
        if session.mission_id == mission.id
    )
    reasons = [e.attributes.get("reason", "") for e in store.list_events(mission_id=mission.id)]
    assert f"requirement {old.id} {retirement}" in reasons
    assert store.get_mission(bystander.mission.id) == bystander.mission

    store.submit_mission(mission.id, AGENT)
    with pytest.raises(AuthorizationError, match=old.id):
        store.authorize_mission(mission.id, HUMAN, scope_revision=2, reference="again")
    store.revise_mission(mission.id, make_scope(requirement_ids=(new.id,)), AGENT)
    store.submit_mission(mission.id, AGENT)
    store.authorize_mission(mission.id, HUMAN, scope_revision=3, reference="again")


def test_stale_requirements_block_the_remaining_gates(store: WorkspaceStore) -> None:
    record = requirement(store)
    proposed = mission_in(store, MissionStatus.PROPOSED, record.id)
    reported = mission_in(store, MissionStatus.REPORTED, record.id)
    rejected = mission_in(store, MissionStatus.REJECTED, record.id)
    accepted = mission_in(store, MissionStatus.ACCEPTED, record.id)
    store.move_record(record.id, RecordStatus.REJECTED, HUMAN)

    for mission in (proposed, reported, rejected, accepted):
        assert store.get_mission(mission.id) == mission
    with pytest.raises(AuthorizationError):
        store.authorize_mission(proposed.id, HUMAN, scope_revision=1, reference="x")
    with pytest.raises(AuthorizationError):
        store.accept_mission(
            reported.id, HUMAN, scope_revision=1, result_revision="abc123", reference="x"
        )
    with pytest.raises(AuthorizationError):
        store.retry_mission(rejected.id, HUMAN, scope_revision=1, reference="x")
    store.reject_mission(
        reported.id, HUMAN, scope_revision=1, result_revision="abc123", reference="stale"
    )


def test_revocation_is_atomic_with_the_record_change(
    store: WorkspaceStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    record = requirement(store)
    mission = mission_in(store, MissionStatus.AUTHORIZED, record.id)

    def fail(*_: object, **__: object) -> None:
        raise RuntimeError("disk full")

    monkeypatch.setattr(store, "_advance", fail)
    with pytest.raises(RuntimeError):
        store.move_record(record.id, RecordStatus.REJECTED, HUMAN)
    assert store.get_record(record.id) == record
    assert store.get_mission(mission.id) == mission


def test_accepting_a_requirement_changes_no_mission(store: WorkspaceStore) -> None:
    record = requirement(store)
    mission = mission_in(store, MissionStatus.RUNNING, record.id)
    store.move_record(record.id, RecordStatus.ACCEPTED, HUMAN)
    assert store.get_mission(mission.id) == mission


@pytest.mark.parametrize(
    "changes",
    [
        {"max_items": 0},
        {"max_items": CONTEXT_ITEMS_CEILING + 1},
        {"max_bytes": CONTEXT_BYTES_CEILING + 1},
        {"max_bytes": 1.5},
    ],
)
def test_context_limits_cannot_exceed_the_ceilings(changes: dict) -> None:
    with pytest.raises(ValidationError):
        ContextLimits(**changes)


def test_context_limits_are_configurable_both_ways(store: WorkspaceStore, store_path: Path) -> None:
    planner, run = planning_session(store), running_mission(store)
    ids = [requirement(store, "r").id for _ in range(40)]
    with pytest.raises(ValidationError):
        store.transfer_context(planner.id, run.session.id, ids, actor=HUMAN)
    large = store.transfer_context(
        planner.id, run.session.id, ids, actor=HUMAN, limits=ContextLimits(max_items=64)
    )
    with pytest.raises(ValidationError):
        store.transfer_context(
            planner.id, run.session.id, ids[:3], actor=HUMAN, limits=ContextLimits(max_items=2)
        )
    with WorkspaceStore.open(store_path) as reopened:
        assert reopened.incoming_context(run.session.id) == (large,)


@pytest.mark.parametrize(
    "changes",
    [
        {"max_attempts": 0},
        {"max_attempts": 11},
        {"max_attempts": True},
        {"permissions": ("write_files",)},
        {"permissions": (Permission.WRITE_FILES, Permission.WRITE_FILES)},
    ],
)
def test_scope_attempts_and_permissions_are_validated(changes: dict) -> None:
    with pytest.raises(ValidationError):
        make_scope(**changes)


def test_scope_defaults_are_conservative() -> None:
    scope = make_scope()
    assert (scope.permissions, scope.max_attempts) == ((), DEFAULT_MAX_ATTEMPTS)
    assert DEFAULT_MAX_ATTEMPTS == 3


def test_permissions_and_attempts_survive_a_reopen(store: WorkspaceStore, store_path: Path) -> None:
    scope = make_scope(permissions=(Permission.RUN_COMMANDS,), max_attempts=5)
    mission = Mission(workspace_id=store.workspace.id, title="Task", scope=scope)
    store.add_mission(mission, AGENT)
    with WorkspaceStore.open(store_path) as reopened:
        assert reopened.get_mission(mission.id).scope == scope


def test_a_version_1_store_migrates_and_grants_nothing(
    store_path: Path, workspace: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patch:
        patch.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:1])
        WorkspaceStore.create(store_path, workspace).close()

    # An authorized mission exactly as version 1 wrote it: no permissions, no attempt limit.
    mission_id, moment = "msn_" + "a" * 32, "2026-01-01T00:00:00+00:00"
    scope = {
        "objective": "Old work",
        "acceptance_criteria": ["done"],
        "allowed_paths": [],
        "exclusions": [],
        "constraints": [],
        "requirement_ids": [],
    }
    approval = {
        "actor": {"kind": "human", "name": "owner"},
        "scope_revision": 1,
        "reference": "old",
        "decided_at": moment,
    }
    connection = sqlite3.connect(store_path)
    with connection:
        connection.execute(
            "INSERT INTO missions VALUES (?, 'Old', 'authorized', 1, ?, NULL, NULL, ?, ?)",
            (mission_id, json.dumps(approval), moment, moment),
        )
        connection.execute(
            "INSERT INTO mission_scopes VALUES (?, 1, ?)", (mission_id, json.dumps(scope))
        )
    assert connection.execute("PRAGMA user_version").fetchone()[0] == 1
    connection.close()

    with WorkspaceStore.open(store_path) as store:
        mission = store.get_mission(mission_id)
        assert mission.status is MissionStatus.AUTHORIZED
        assert mission.scope.permissions == ()
        assert mission.scope.max_attempts == DEFAULT_MAX_ATTEMPTS
        assert store.list_runs() == ()


# Continuation versus retry accounting


def attempt(
    store: WorkspaceStore, session: AgentSession, status: RunStatus, *, continuation: bool = False
) -> None:
    run = store.begin_run(session.id, "fake", AGENT, continuation=continuation)
    store.finish_run(
        run.id,
        status,
        error=ErrorCode.PROVIDER_FAILURE if status is RunStatus.FAILED else None,
        external_session_id=f"ext-{session.id}",
    )


def budgeted(store: WorkspaceStore, max_attempts: int) -> tuple[str, AgentSession]:
    scope = make_scope(max_attempts=max_attempts)
    mission = Mission(workspace_id=store.workspace.id, title="Task", scope=scope)
    store.add_mission(mission, AGENT)
    store.submit_mission(mission.id, AGENT)
    store.authorize_mission(mission.id, HUMAN, scope_revision=1, reference="brief")
    session = AgentSession(
        workspace_id=store.workspace.id, kind=SessionKind.EXECUTION, mission_id=mission.id
    )
    store.add_session(session)
    return mission.id, session


def test_completed_follow_ups_do_not_spend_attempts(store: WorkspaceStore) -> None:
    mission_id, session = budgeted(store, 1)
    attempt(store, session, RunStatus.COMPLETED)
    for _ in range(3):
        attempt(store, session, RunStatus.COMPLETED, continuation=True)
    assert store.count_attempts(mission_id, 1) == 1
    assert [run.follow_up for run in store.list_runs()] == [False, True, True, True]
    with pytest.raises(AttemptLimitError):
        attempt(store, session, RunStatus.COMPLETED)  # A fresh start is a new attempt.


@pytest.mark.parametrize(
    "ending", [RunStatus.FAILED, RunStatus.CANCELLED, RunStatus.TIMED_OUT, RunStatus.INTERRUPTED]
)
def test_unsuccessful_follow_ups_spend_attempts(store: WorkspaceStore, ending: RunStatus) -> None:
    mission_id, session = budgeted(store, 2)
    attempt(store, session, RunStatus.COMPLETED)
    attempt(store, session, ending, continuation=True)
    assert store.count_attempts(mission_id, 1) == 2
    with pytest.raises(AttemptLimitError):
        attempt(store, session, RunStatus.COMPLETED, continuation=True)


def test_continuing_after_a_failure_is_a_retry_even_if_it_succeeds(
    store: WorkspaceStore,
) -> None:
    mission_id, session = budgeted(store, 2)
    attempt(store, session, RunStatus.FAILED)
    attempt(store, session, RunStatus.COMPLETED, continuation=True)
    assert store.count_attempts(mission_id, 1) == 2
    assert [run.follow_up for run in store.list_runs()] == [False, False]
    attempt(store, session, RunStatus.COMPLETED, continuation=True)  # Ordinary again.
    assert store.count_attempts(mission_id, 1) == 2


def test_continuation_needs_something_to_continue(store: WorkspaceStore) -> None:
    _, session = budgeted(store, 3)
    with pytest.raises(TransitionError, match="continue"):
        store.begin_run(session.id, "fake", AGENT, continuation=True)
    assert store.list_runs() == ()


def test_total_runs_stay_bounded(store: WorkspaceStore, monkeypatch: pytest.MonkeyPatch) -> None:
    assert MAX_RUNS_PER_REVISION == 20
    monkeypatch.setattr("karusu.storage.runs.MAX_RUNS_PER_REVISION", 3)
    _, session = budgeted(store, 1)
    attempt(store, session, RunStatus.COMPLETED)
    attempt(store, session, RunStatus.COMPLETED, continuation=True)
    attempt(store, session, RunStatus.COMPLETED, continuation=True)
    with pytest.raises(AttemptLimitError, match="at most 3"):
        attempt(store, session, RunStatus.COMPLETED, continuation=True)


def test_version_2_runs_migrate_and_still_count(
    store_path: Path, workspace: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    with monkeypatch.context() as patch:
        patch.setattr(schema, "MIGRATIONS", schema.MIGRATIONS[:2])
        WorkspaceStore.create(store_path, workspace).close()
    session_id, run_id = "ses_" + "a" * 32, "run_" + "a" * 32
    moment = "2026-01-01T00:00:00+00:00"
    connection = sqlite3.connect(store_path)
    with connection:
        connection.execute(
            "INSERT INTO sessions VALUES (?, 'planning', NULL, NULL, 'open', ?, NULL)",
            (session_id, moment),
        )
        connection.execute(
            """INSERT INTO runs (id, session_id, provider, status, started_at, finished_at)
                VALUES (?, ?, 'fake', 'completed', ?, ?)""",
            (run_id, session_id, moment, moment),
        )
    connection.close()
    with WorkspaceStore.open(store_path) as store:
        assert [(run.id, run.follow_up) for run in store.list_runs()] == [(run_id, False)]
