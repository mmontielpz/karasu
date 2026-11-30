import sqlite3
import stat
import subprocess
import sys
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from conftest import (
    AGENT,
    HUMAN,
    authorized_mission,
    make_report,
    make_scope,
    make_workspace,
    planning_session,
    running_mission,
)

from karusu.domain import (
    AuthorizationError,
    Conversation,
    Decision,
    EventKind,
    ExecutionEvent,
    Message,
    Mission,
    MissionStatus,
    ProviderRef,
    RecordStatus,
    Requirement,
    SessionStatus,
    TransitionError,
    ValidationError,
    Workspace,
)
from karusu.storage import (
    ConflictError,
    InvalidStoreError,
    NotFoundError,
    SchemaVersionError,
    StorageError,
    WorkspaceMismatchError,
    WorkspaceStore,
    describe_document,
    document_is_current,
    schema,
)


def activity(run, store: WorkspaceStore, summary: str = "Edited a file") -> ExecutionEvent:
    return ExecutionEvent(
        workspace_id=store.workspace.id,
        kind=EventKind.ACTIVITY,
        summary=summary,
        session_id=run.session.id,
        mission_id=run.mission.id,
        attributes={"files": 1, "ok": True, "tool": "editor"},
    )


def test_every_contract_round_trips_across_a_reopen(store_path: Path, workspace: Workspace) -> None:
    (Path(workspace.repository.root) / "vision.md").write_text("# Vision\n", encoding="utf-8")
    with WorkspaceStore.create(store_path, workspace) as store:
        document = describe_document(workspace, "vision.md", "Vision")
        store.add_document(document)
        requirement = Requirement(
            workspace_id=workspace.id, statement="Unicode: ñ 鴉", document_id=document.id
        )
        decision = Decision(workspace_id=workspace.id, statement="SQLite", rationale="stdlib")
        store.add_record(requirement)
        store.add_record(decision)
        decision = store.move_record(decision.id, RecordStatus.ACCEPTED, HUMAN)

        planner = planning_session(store)
        conversation = Conversation(workspace_id=workspace.id, title="Plan")
        store.add_conversation(conversation)
        message = store.add_message(
            Message(
                workspace_id=workspace.id,
                conversation_id=conversation.id,
                session_id=planner.id,
                author=HUMAN.kind,
                content="Let us plan.",
            )
        )

        run = running_mission(store)
        recorded = store.record_event(activity(run, store))
        transfer = store.transfer_context(
            planner.id, run.session.id, [requirement.id, decision.id, document.id], actor=HUMAN
        )
        reported = store.report_mission(run.mission.id, make_report())
        accepted = store.accept_mission(
            reported.id, HUMAN, scope_revision=1, result_revision="abc123", reference="review"
        )
        sessions = store.list_sessions()
        events = store.list_events()

    with WorkspaceStore.open(store_path) as store:
        assert store.workspace == workspace
        assert store.list_documents() == (document,)
        assert store.get_record(requirement.id) == requirement
        assert store.list_records(Decision) == (decision,)
        assert store.list_records(Requirement) == (requirement,)
        assert store.list_conversations() == (conversation,)
        assert store.list_messages(conversation.id) == (message,)
        assert store.get_mission(accepted.id) == accepted
        assert store.list_missions() == (accepted,)
        assert store.list_sessions() == sessions
        assert store.list_events() == events
        assert recorded in events
        assert store.incoming_context(run.session.id) == (transfer,)
        assert store.context_records(transfer.id) == (requirement, decision, document)


def test_provider_reference_round_trips(store: WorkspaceStore) -> None:
    from karusu.domain import AgentSession, SessionKind

    session = AgentSession(
        workspace_id=store.workspace.id,
        kind=SessionKind.PLANNING,
        provider=ProviderRef(provider="example", external_id="opaque-1"),
    )
    store.add_session(session)
    assert store.get_session(session.id) == session


def test_lifecycle_is_recorded_as_ordered_events(store: WorkspaceStore) -> None:
    run = running_mission(store)
    store.report_mission(run.mission.id, make_report())
    events = store.list_events(mission_id=run.mission.id)
    assert [event.attributes.get("to") for event in events if "to" in event.attributes] == [
        "draft",
        "proposed",
        "authorized",
        "running",
        "reported",
    ]
    approval = next(e for e in events if e.attributes.get("to") == "authorized")
    assert approval.attributes["actor_kind"] == "human"
    assert approval.attributes["reference"] == "brief-1"
    assert [event.sequence for event in events] == sorted(event.sequence for event in events)


def test_event_and_message_reads_are_paged(store: WorkspaceStore) -> None:
    run = running_mission(store)
    for index in range(5):
        store.record_event(activity(run, store, f"step {index}"))
    first = store.list_events(limit=3)
    rest = store.list_events(after=first[-1].sequence)
    assert first + rest == store.list_events()
    for limit in (0, 501):
        with pytest.raises(ValidationError):
            store.list_events(limit=limit)


def test_scope_history_is_kept(store: WorkspaceStore) -> None:
    run = running_mission(store)
    revised = store.revise_mission(run.mission.id, make_scope(objective="Wider"), AGENT)
    assert (revised.status, revised.scope.revision) == (MissionStatus.DRAFT, 2)
    assert store.get_scope(revised.id, 1) == run.mission.scope
    assert store.get_mission(revised.id) == revised


@pytest.mark.parametrize("ending", ["revise", "report", "cancel"])
def test_leaving_execution_closes_the_missions_sessions(store: WorkspaceStore, ending: str) -> None:
    planner = planning_session(store)
    run = running_mission(store)
    other = running_mission(store)
    if ending == "revise":
        store.revise_mission(run.mission.id, make_scope(), AGENT)
    elif ending == "report":
        store.report_mission(run.mission.id, make_report())
    else:
        store.cancel_mission(run.mission.id, HUMAN, reason="no longer needed")
    assert store.get_session(run.session.id).status is SessionStatus.CLOSED
    assert store.get_session(other.session.id).status is SessionStatus.OPEN
    assert store.get_session(planner.id).status is SessionStatus.OPEN
    with pytest.raises(TransitionError):
        store.record_event(activity(run, store))


def test_activity_requires_a_running_authorized_mission(store: WorkspaceStore) -> None:
    from karusu.domain import AgentSession, SessionKind

    mission = authorized_mission(store)
    session = AgentSession(
        workspace_id=store.workspace.id, kind=SessionKind.EXECUTION, mission_id=mission.id
    )
    store.add_session(session)
    event = ExecutionEvent(
        workspace_id=store.workspace.id,
        kind=EventKind.ACTIVITY,
        summary="Too early",
        session_id=session.id,
        mission_id=mission.id,
    )
    with pytest.raises(AuthorizationError):
        store.record_event(event)


def test_callers_cannot_forge_lifecycle_events_or_cross_missions(store: WorkspaceStore) -> None:
    run, other = running_mission(store), running_mission(store)
    base = {
        "workspace_id": store.workspace.id,
        "summary": "forged",
        "session_id": run.session.id,
    }
    before = store.list_events()
    for event in [
        ExecutionEvent(**base, kind=EventKind.MISSION_TRANSITIONED, mission_id=run.mission.id),
        ExecutionEvent(**base, kind=EventKind.ACTIVITY, mission_id=other.mission.id),
    ]:
        with pytest.raises(AuthorizationError):
            store.record_event(event)
    assert store.list_events() == before


def test_store_enforces_authorization(store: WorkspaceStore) -> None:
    from karusu.domain import AgentSession, SessionKind

    mission = Mission(workspace_id=store.workspace.id, title="Parser", scope=make_scope())
    store.add_mission(mission, AGENT)
    session = AgentSession(
        workspace_id=store.workspace.id, kind=SessionKind.EXECUTION, mission_id=mission.id
    )
    with pytest.raises(TransitionError):
        store.add_session(session)
    store.submit_mission(mission.id, AGENT)
    with pytest.raises(AuthorizationError):
        store.authorize_mission(mission.id, AGENT, scope_revision=1, reference="self")
    assert store.get_mission(mission.id).status is MissionStatus.PROPOSED
    with pytest.raises(TransitionError):
        store.add_mission(mission.submit(), AGENT)


def test_stale_approval_from_another_connection_is_refused(
    store: WorkspaceStore, store_path: Path
) -> None:
    mission = Mission(workspace_id=store.workspace.id, title="Parser", scope=make_scope())
    store.add_mission(mission, AGENT)
    store.submit_mission(mission.id, AGENT)
    with WorkspaceStore.open(store_path) as planner:
        planner.revise_mission(mission.id, make_scope(objective="Wider"), AGENT)
        planner.submit_mission(mission.id, AGENT)
    with pytest.raises(AuthorizationError):
        store.authorize_mission(mission.id, HUMAN, scope_revision=1, reference="stale")


def test_workspaces_are_isolated(tmp_path: Path) -> None:
    one = make_workspace(tmp_path / "one", "one")
    two = make_workspace(tmp_path / "two", "two")
    with (
        WorkspaceStore.create(tmp_path / "state" / "one.db", one) as first,
        WorkspaceStore.create(tmp_path / "state" / "two.db", two) as second,
    ):
        requirement = Requirement(workspace_id=one.id, statement="Only in one")
        first.add_record(requirement)
        run = running_mission(first)
        foreign_planner = planning_session(second)
        with pytest.raises(NotFoundError):
            second.get_record(requirement.id)
        with pytest.raises(NotFoundError):
            second.get_mission(run.mission.id)
        with pytest.raises(NotFoundError):
            second.transfer_context(
                foreign_planner.id, run.session.id, [requirement.id], actor=HUMAN
            )
        for write in [
            lambda: second.add_record(requirement),
            lambda: second.add_session(run.session),
            lambda: second.add_mission(run.mission, AGENT),
            lambda: second.record_event(activity(run, first)),
        ]:
            with pytest.raises(WorkspaceMismatchError):
                write()
        with pytest.raises(NotFoundError):
            second.add_mission(
                Mission(
                    workspace_id=two.id,
                    title="Dangling",
                    scope=make_scope(requirement_ids=(requirement.id,)),
                ),
                AGENT,
            )
        assert second.list_records(Requirement) == ()
        assert second.list_missions() == ()


def test_restart_preserves_state_and_resumes_nothing(
    store_path: Path, workspace: Workspace
) -> None:
    with WorkspaceStore.create(store_path, workspace) as store:
        run = running_mission(store)
        events = store.list_events()
    with WorkspaceStore.open(store_path) as store:
        assert store.get_mission(run.mission.id) == run.mission
        assert store.list_sessions(status=SessionStatus.OPEN) == (run.session,)
        assert store.list_events() == events
        store.record_event(activity(run, store, "After restart"))


CRASH = """
import os, sys
from karusu.domain import Requirement
from karusu.storage import WorkspaceStore

store = WorkspaceStore.open(sys.argv[1])
store.add_record(Requirement(workspace_id=store.workspace.id, statement="committed"))
with store.transaction():
    store.add_record(Requirement(workspace_id=store.workspace.id, statement="in flight"))
    os._exit(17)
"""


def test_recovery_after_the_process_dies_mid_transaction(
    store_path: Path, workspace: Workspace
) -> None:
    WorkspaceStore.create(store_path, workspace).close()
    result = subprocess.run([sys.executable, "-c", CRASH, str(store_path)], timeout=30)
    assert result.returncode == 17
    with WorkspaceStore.open(store_path) as store:
        assert [record.statement for record in store.list_records(Requirement)] == ["committed"]


def test_transaction_rolls_back_everything(store: WorkspaceStore) -> None:
    with pytest.raises(RuntimeError), store.transaction():
        running_mission(store)
        raise RuntimeError("abort")
    assert store.list_missions() == store.list_sessions() == store.list_events() == ()


def test_failed_inner_block_does_not_leak_partial_writes(store: WorkspaceStore) -> None:
    kept = Requirement(workspace_id=store.workspace.id, statement="kept")
    dropped = Requirement(workspace_id=store.workspace.id, statement="dropped")
    with store.transaction():
        store.add_record(kept)
        with pytest.raises(ConflictError), store.transaction():
            store.add_record(dropped)
            store.add_record(kept)
    assert store.list_records(Requirement) == (kept,)


@pytest.mark.parametrize(
    "operation",
    [
        lambda store, mission_id: store.submit_mission(mission_id, AGENT),
        lambda store, mission_id: store.revise_mission(mission_id, make_scope(), AGENT),
    ],
)
def test_state_change_and_audit_event_are_atomic(
    store: WorkspaceStore, monkeypatch: pytest.MonkeyPatch, operation: Callable
) -> None:
    mission = Mission(workspace_id=store.workspace.id, title="Parser", scope=make_scope())
    store.add_mission(mission, AGENT)
    events = store.list_events()

    def fail(*_: object) -> None:
        raise RuntimeError("disk full")

    monkeypatch.setattr(store, "_append_event", fail)
    with pytest.raises(RuntimeError):
        operation(store, mission.id)
    assert store.get_mission(mission.id) == mission
    assert store.list_events() == events
    with pytest.raises(NotFoundError):
        store.get_scope(mission.id, 2)


def test_nothing_is_written_after_sqlite_abandons_a_transaction(store: WorkspaceStore) -> None:
    record = Requirement(workspace_id=store.workspace.id, statement="a")
    with pytest.raises((StorageError, sqlite3.OperationalError)), store.transaction():
        store._db.execute("ROLLBACK")  # As SQLite does on its own for errors like a full disk.
        store.add_record(record)
    assert store.list_records(Requirement) == ()


def test_commit_time_failure_rolls_back(store: WorkspaceStore) -> None:
    with pytest.raises(ConflictError), store.transaction():
        store._db.execute(
            "INSERT INTO missions VALUES (?, 't', 'draft', 1, NULL, NULL, NULL, 'x', 'x')",
            ("msn_" + "0" * 32,),
        )
    assert store.list_missions() == ()
    planning_session(store)


@pytest.mark.parametrize(
    "statement",
    [
        "UPDATE events SET summary = 'x'",
        "DELETE FROM events",
        "UPDATE mission_scopes SET scope = '{}'",
        "DELETE FROM mission_scopes",
    ],
)
def test_history_is_append_only(store: WorkspaceStore, statement: str) -> None:
    running_mission(store)
    with pytest.raises(sqlite3.IntegrityError, match="append-only"):
        store._db.execute(statement)


def test_duplicate_and_dangling_writes_are_conflicts(store: WorkspaceStore) -> None:
    record = Requirement(workspace_id=store.workspace.id, statement="a")
    store.add_record(record)
    with pytest.raises(ConflictError):
        store.add_record(record)
    with pytest.raises(ConflictError):
        store.add_record(
            Requirement(
                workspace_id=store.workspace.id, statement="b", document_id="doc_" + "0" * 32
            )
        )


def test_record_replacement_must_exist_and_be_current(store: WorkspaceStore) -> None:
    old, retired = (
        Requirement(workspace_id=store.workspace.id, statement=text) for text in ("old", "bad")
    )
    store.add_record(old)
    store.add_record(retired)
    store.move_record(retired.id, RecordStatus.REJECTED, HUMAN)
    with pytest.raises(NotFoundError):
        store.move_record(old.id, RecordStatus.SUPERSEDED, HUMAN, superseded_by="req_" + "0" * 32)
    with pytest.raises(TransitionError):
        store.move_record(old.id, RecordStatus.SUPERSEDED, HUMAN, superseded_by=retired.id)
    assert store.get_record(old.id) == old


def test_tampered_authorization_fails_to_load(store: WorkspaceStore) -> None:
    mission = authorized_mission(store)
    store._db.execute("UPDATE missions SET approval = NULL WHERE id = ?", (mission.id,))
    with pytest.raises(AuthorizationError):
        store.get_mission(mission.id)


def test_store_is_private_and_never_inside_the_repository(
    store: WorkspaceStore, store_path: Path, workspace: Workspace
) -> None:
    assert stat.S_IMODE(store_path.stat().st_mode) == 0o600
    inside = Path(workspace.repository.root) / ".karusu" / "state.db"
    with pytest.raises(ValidationError, match="outside"):
        WorkspaceStore.create(inside, workspace)
    assert not inside.parent.exists()


def test_create_never_overwrites_and_leaves_no_temporary_files(
    store: WorkspaceStore, store_path: Path, tmp_path: Path
) -> None:
    with pytest.raises(ConflictError):
        WorkspaceStore.create(store_path, make_workspace(tmp_path / "other"))
    with WorkspaceStore.open(store_path) as reopened:
        assert reopened.workspace == store.workspace
    assert not list(store_path.parent.glob(".karusu-*"))


def test_open_does_not_create_files(store_path: Path) -> None:
    with pytest.raises(NotFoundError):
        WorkspaceStore.open(store_path)
    assert not store_path.exists()


@pytest.mark.parametrize("content", [b"", b"not a database" * 100])
def test_foreign_files_are_rejected_untouched(tmp_path: Path, content: bytes) -> None:
    path = tmp_path / "other.db"
    path.write_bytes(content)
    with pytest.raises(InvalidStoreError):
        WorkspaceStore.open(path)
    assert path.read_bytes() == content


def test_foreign_sqlite_database_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "other.db"
    connection = sqlite3.connect(path)
    connection.execute("CREATE TABLE theirs (x)")
    connection.close()
    original = path.read_bytes()
    with pytest.raises(InvalidStoreError):
        WorkspaceStore.open(path)
    assert path.read_bytes() == original


def set_version(path: Path, version: int) -> None:
    connection = sqlite3.connect(path)
    connection.execute(f"PRAGMA user_version = {version}")
    connection.close()


def get_version(path: Path) -> int:
    connection = sqlite3.connect(path)
    try:
        return connection.execute("PRAGMA user_version").fetchone()[0]
    finally:
        connection.close()


@pytest.mark.parametrize("version", [0, len(schema.MIGRATIONS) + 1])
def test_unsupported_schema_versions_are_refused(
    store_path: Path, workspace: Workspace, version: int
) -> None:
    WorkspaceStore.create(store_path, workspace).close()
    assert get_version(store_path) == len(schema.MIGRATIONS) == 3
    set_version(store_path, version)
    with pytest.raises(SchemaVersionError):
        WorkspaceStore.open(store_path)
    assert get_version(store_path) == version


def test_older_stores_are_migrated(
    store_path: Path, workspace: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    WorkspaceStore.create(store_path, workspace).close()
    added = ("CREATE TABLE added (x TEXT)",)
    monkeypatch.setattr(schema, "MIGRATIONS", (*schema.MIGRATIONS, added))
    with WorkspaceStore.open(store_path) as store:
        assert store.workspace == workspace
        store._db.execute("SELECT * FROM added")
    assert get_version(store_path) == 4


def test_failed_migration_changes_nothing(
    store_path: Path, workspace: Workspace, monkeypatch: pytest.MonkeyPatch
) -> None:
    WorkspaceStore.create(store_path, workspace).close()
    broken = ("CREATE TABLE added (x TEXT)", "NOT VALID SQL")
    monkeypatch.setattr(schema, "MIGRATIONS", (*schema.MIGRATIONS, broken))
    with pytest.raises(InvalidStoreError):
        WorkspaceStore.open(store_path)
    monkeypatch.undo()
    assert get_version(store_path) == 3
    with WorkspaceStore.open(store_path) as store:
        assert not store._db.execute("SELECT 1 FROM sqlite_master WHERE name = 'added'").fetchone()


def test_document_drift_and_confinement(workspace: Workspace, tmp_path: Path) -> None:
    root = Path(workspace.repository.root)
    note = root / "note.md"
    note.write_text("one", encoding="utf-8")
    reference = describe_document(workspace, "note.md", "Note")
    assert document_is_current(workspace, reference)
    assert not document_is_current(workspace, replace(reference, size_bytes=0))  # Understated.
    note.write_text("two", encoding="utf-8")
    assert not document_is_current(workspace, reference)
    note.unlink()
    assert not document_is_current(workspace, reference)
    note.symlink_to(note)
    assert not document_is_current(workspace, reference)

    outside = tmp_path / "outside.md"
    outside.write_text("private", encoding="utf-8")
    (root / "link.md").symlink_to(outside)
    with pytest.raises(ValidationError, match="inside"):
        describe_document(workspace, "link.md", "Escape")
    (root / "big.md").write_bytes(b"x" * (256 * 1024 + 1))
    with pytest.raises(ValidationError, match="exceeds"):
        describe_document(workspace, "big.md", "Big")
