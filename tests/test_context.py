"""Planning and execution stay independent; context crosses only by explicit transfer."""

import pytest
from conftest import HUMAN, planning_session, running_mission

from karusu.domain import (
    DEFAULT_CONTEXT_BYTES,
    DEFAULT_CONTEXT_ITEMS,
    ActorKind,
    ContextItemKind,
    Conversation,
    DocumentReference,
    EventKind,
    ExecutionEvent,
    Message,
    RecordStatus,
    Requirement,
    TransitionError,
    ValidationError,
)
from karusu.storage import ConflictError, NotFoundError, WorkspaceStore


def add_requirements(store: WorkspaceStore, count: int = 1, text: str = "r") -> list[str]:
    records = [Requirement(workspace_id=store.workspace.id, statement=text) for _ in range(count)]
    for record in records:
        store.add_record(record)
    return [record.id for record in records]


def message(store: WorkspaceStore, conversation: Conversation, session_id: str) -> Message:
    return Message(
        workspace_id=store.workspace.id,
        conversation_id=conversation.id,
        session_id=session_id,
        author=ActorKind.HUMAN,
        content="Private planning thought",
    )


def test_nothing_reaches_execution_without_a_transfer(store: WorkspaceStore) -> None:
    planner = planning_session(store)
    run = running_mission(store)
    add_requirements(store, 3)
    conversation = Conversation(workspace_id=store.workspace.id, title="Plan")
    store.add_conversation(conversation)
    store.add_message(message(store, conversation, planner.id))
    assert store.incoming_context(run.session.id) == ()
    assert [e.kind for e in store.list_events(session_id=run.session.id)] == [
        EventKind.SESSION_OPENED
    ]


def test_transfer_is_exact_measured_and_observable(store: WorkspaceStore) -> None:
    planner, run = planning_session(store), running_mission(store)
    chosen, _ = add_requirements(store, 2, "ñandú")
    transfer = store.transfer_context(
        planner.id, run.session.id, [chosen], actor=HUMAN, brief="Start here"
    )
    assert [(item.kind, item.record_id) for item in transfer.items] == [
        (ContextItemKind.REQUIREMENT, chosen)
    ]
    assert transfer.size_bytes == len("ñandú".encode()) + len("Start here")
    assert store.incoming_context(run.session.id) == (transfer,)
    assert store.incoming_context(planner.id) == ()
    assert [record.id for record in store.context_records(transfer.id)] == [chosen]
    event = store.list_events(session_id=run.session.id)[-1]
    assert event.kind is EventKind.CONTEXT_TRANSFERRED
    assert event.mission_id == run.mission.id
    assert event.attributes["transfer_id"] == transfer.id
    assert event.attributes["item_count"] == 1


def test_conversations_and_messages_are_not_transferable(store: WorkspaceStore) -> None:
    planner, run = planning_session(store), running_mission(store)
    conversation = Conversation(workspace_id=store.workspace.id, title="Plan")
    store.add_conversation(conversation)
    saved = store.add_message(message(store, conversation, planner.id))
    for record_id in (conversation.id, saved.id, planner.id):
        with pytest.raises(NotFoundError):
            store.transfer_context(planner.id, run.session.id, [record_id], actor=HUMAN)


def test_sessions_cannot_write_into_each_others_domain(store: WorkspaceStore) -> None:
    planner, run = planning_session(store), running_mission(store)
    conversation = Conversation(workspace_id=store.workspace.id, title="Plan")
    store.add_conversation(conversation)
    with pytest.raises(TransitionError):
        store.add_message(message(store, conversation, run.session.id))
    with pytest.raises(TransitionError):
        store.record_event(
            ExecutionEvent(
                workspace_id=store.workspace.id,
                kind=EventKind.ACTIVITY,
                summary="Planner acting",
                session_id=planner.id,
                mission_id=run.mission.id,
            )
        )
    store.close_session(planner.id)
    with pytest.raises(TransitionError):
        store.add_message(message(store, conversation, planner.id))


def test_messages_need_a_known_conversation(store: WorkspaceStore) -> None:
    planner = planning_session(store)
    unsaved = Conversation(workspace_id=store.workspace.id, title="Unsaved")
    with pytest.raises(ConflictError):
        store.add_message(message(store, unsaved, planner.id))


def test_closing_planning_leaves_execution_running(store: WorkspaceStore) -> None:
    planner, run = planning_session(store), running_mission(store)
    store.close_session(planner.id)
    assert store.get_session(run.session.id) == run.session
    assert store.get_mission(run.mission.id) == run.mission


def test_transfer_requires_two_open_sessions_of_different_kinds(store: WorkspaceStore) -> None:
    first, second = planning_session(store), planning_session(store)
    run = running_mission(store)
    ids = add_requirements(store)
    with pytest.raises(ValidationError):
        store.transfer_context(first.id, second.id, ids, actor=HUMAN)
    with pytest.raises(ValidationError):
        store.transfer_context(first.id, first.id, ids, actor=HUMAN)
    store.close_session(first.id)
    with pytest.raises(TransitionError):
        store.transfer_context(first.id, run.session.id, ids, actor=HUMAN)
    assert store.incoming_context(run.session.id) == ()


@pytest.mark.parametrize(
    ("count", "text"),
    [(DEFAULT_CONTEXT_ITEMS + 1, "r"), (DEFAULT_CONTEXT_ITEMS + 1, "x" * 2000), (0, "")],
)
def test_transfer_is_bounded_and_never_empty(store: WorkspaceStore, count: int, text: str) -> None:
    planner, run = planning_session(store), running_mission(store)
    ids = add_requirements(store, count, text or "r")
    before = store.list_events()
    with pytest.raises(ValidationError):
        store.transfer_context(planner.id, run.session.id, ids, actor=HUMAN)
    assert store.list_events() == before


def test_transfer_byte_budget_counts_document_size(store: WorkspaceStore) -> None:
    planner, run = planning_session(store), running_mission(store)
    document = DocumentReference(
        workspace_id=store.workspace.id,
        path="big.md",
        title="Big",
        sha256="0" * 64,
        size_bytes=DEFAULT_CONTEXT_BYTES + 1,
    )
    store.add_document(document)
    with pytest.raises(ValidationError, match="bytes"):
        store.transfer_context(planner.id, run.session.id, [document.id], actor=HUMAN)


def test_repeated_and_retired_items_are_refused(store: WorkspaceStore) -> None:
    planner, run = planning_session(store), running_mission(store)
    (record_id,) = add_requirements(store)
    with pytest.raises(ValidationError, match="repeat"):
        store.transfer_context(planner.id, run.session.id, [record_id, record_id], actor=HUMAN)
    store.move_record(record_id, RecordStatus.REJECTED, HUMAN)
    with pytest.raises(ValidationError, match="rejected"):
        store.transfer_context(planner.id, run.session.id, [record_id], actor=HUMAN)


def test_results_can_be_handed_back_to_planning(store: WorkspaceStore) -> None:
    planner, run = planning_session(store), running_mission(store)
    transfer = store.transfer_context(
        run.session.id, planner.id, [], actor=HUMAN, brief="Parser works; one edge case left"
    )
    assert store.incoming_context(planner.id) == (transfer,)
    assert store.incoming_context(run.session.id) == ()
