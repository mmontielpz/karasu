from dataclasses import FrozenInstanceError
from datetime import datetime, timedelta, timezone

import pytest
from conftest import make_scope

from karusu.domain import (
    MAX_MESSAGE_CHARS,
    Actor,
    ActorKind,
    AgentSession,
    Conversation,
    Decision,
    DocumentReference,
    EventKind,
    ExecutionEvent,
    Message,
    ProviderRef,
    RecordStatus,
    RepositoryContext,
    Requirement,
    SessionKind,
    TransitionError,
    ValidationError,
    Workspace,
)

WS = "ws_" + "0" * 32
SES = "ses_" + "0" * 32
MSN = "msn_" + "0" * 32
CONV = "conv_" + "0" * 32


def test_identifiers_are_stable_unique_and_typed() -> None:
    first = Requirement(workspace_id=WS, statement="a")
    second = Requirement(workspace_id=WS, statement="a")
    assert first.id != second.id
    assert first.id.startswith("req_")
    with pytest.raises(ValidationError):
        Requirement(workspace_id=WS, statement="a", id=Decision(workspace_id=WS, statement="b").id)
    with pytest.raises(ValidationError):
        Requirement(workspace_id="workspace", statement="a")


def test_contracts_are_immutable() -> None:
    record = Requirement(workspace_id=WS, statement="a")
    with pytest.raises(FrozenInstanceError):
        record.statement = "b"  # type: ignore[misc]


@pytest.mark.parametrize(
    "moment",
    [datetime(2026, 1, 1), datetime(2026, 1, 1, tzinfo=timezone(timedelta(hours=2)))],
)
def test_timestamps_must_be_utc(moment: datetime) -> None:
    with pytest.raises(ValidationError, match="UTC"):
        Requirement(workspace_id=WS, statement="a", created_at=moment)


@pytest.mark.parametrize("statement", ["", "   ", "x" * 2001, None])
def test_text_must_be_present_and_bounded(statement: object) -> None:
    with pytest.raises(ValidationError):
        Requirement(workspace_id=WS, statement=statement)  # type: ignore[arg-type]


def test_repository_root_must_be_absolute() -> None:
    with pytest.raises(ValidationError, match="absolute"):
        RepositoryContext(root="relative/repo")
    with pytest.raises(ValidationError):
        Workspace(name="demo", repository="/repo")  # type: ignore[arg-type]


@pytest.mark.parametrize("path", ["/etc/passwd", "../x", "a/../../x", "a//b", "./a", "a\\b"])
def test_scope_paths_stay_inside_the_repository(path: str) -> None:
    with pytest.raises(ValidationError):
        make_scope(allowed_paths=(path,))


@pytest.mark.parametrize(
    "changes",
    [
        {"acceptance_criteria": ()},
        {"acceptance_criteria": "tests pass"},
        {"objective": ""},
        {"constraints": tuple("c" for _ in range(51))},
        {"requirement_ids": ("dec_" + "0" * 32,)},
        {"revision": 0},
    ],
)
def test_execution_scope_must_be_bounded(changes: dict) -> None:
    with pytest.raises(ValidationError):
        make_scope(**changes)


def test_sessions_separate_planning_from_execution() -> None:
    with pytest.raises(ValidationError):
        AgentSession(workspace_id=WS, kind=SessionKind.PLANNING, mission_id=MSN)
    with pytest.raises(ValidationError):
        AgentSession(workspace_id=WS, kind=SessionKind.EXECUTION)
    session = AgentSession(workspace_id=WS, kind=SessionKind.PLANNING)
    closed = session.close()
    with pytest.raises(TransitionError):
        closed.close()
    with pytest.raises(TransitionError):
        closed.require_open(SessionKind.PLANNING)


def test_provider_reference_is_neutral_but_well_formed() -> None:
    assert ProviderRef(provider="any-provider", external_id="abc").provider == "any-provider"
    with pytest.raises(ValidationError):
        ProviderRef(provider="Not A Slug")


def test_record_transitions() -> None:
    record = Decision(workspace_id=WS, statement="Use SQLite")
    accepted = record.move_to(RecordStatus.ACCEPTED)
    replacement = Decision(workspace_id=WS, statement="Use something else")
    superseded = accepted.move_to(RecordStatus.SUPERSEDED, superseded_by=replacement.id)
    assert superseded.superseded_by == replacement.id
    for current, target in [
        (accepted, RecordStatus.PROPOSED),
        (accepted, RecordStatus.REJECTED),
        (superseded, RecordStatus.ACCEPTED),
        (record.move_to(RecordStatus.REJECTED), RecordStatus.ACCEPTED),
    ]:
        with pytest.raises(TransitionError):
            current.move_to(target)
    with pytest.raises(ValidationError):
        accepted.move_to(RecordStatus.SUPERSEDED)
    with pytest.raises(ValidationError):
        accepted.move_to(RecordStatus.SUPERSEDED, superseded_by=accepted.id)


def test_messages_are_bounded() -> None:
    values = {
        "workspace_id": WS,
        "conversation_id": CONV,
        "session_id": SES,
        "author": ActorKind.AGENT,
    }
    Message(**values, content="x" * MAX_MESSAGE_CHARS)
    with pytest.raises(ValidationError):
        Message(**values, content="x" * (MAX_MESSAGE_CHARS + 1))


# Assembled at run time so the repository never contains a credential-shaped literal.
CREDENTIALS = [
    "-----BEGIN " + "OPENSSH PRIVATE KEY-----",
    "ghp_" + "a" * 36,
    "github_pat_" + "a" * 40,
    "sk-" + "a" * 40,
    "AKIA" + "A" * 16,
    "Authorization: Bearer " + "a" * 30,
    "https://" + "user:pw@example.com/repo.git",
    "https://" + "tokenvalue@example.com/repo.git",
    "postgres://" + "user:pw@localhost/db",
]


@pytest.mark.parametrize("secret", CREDENTIALS)
def test_recognised_credentials_are_rejected_without_being_echoed(secret: str) -> None:
    builders = [
        lambda: Conversation(workspace_id=WS, title=secret[:200]),
        lambda: RepositoryContext(root="/repo", remote_url=secret),
        lambda: ExecutionEvent(
            workspace_id=WS, kind=EventKind.ACTIVITY, summary="s", attributes={"detail": secret}
        ),
        lambda: Actor(ActorKind.HUMAN, secret[:100]),
    ]
    for build in builders:
        with pytest.raises(ValidationError) as error:
            build()
        assert secret not in str(error.value)


@pytest.mark.parametrize(
    "text",
    ["git@github.com:org/repo.git", "ssh://git@host/repo", "the task-runner-for-large-batches"],
)
def test_ordinary_text_is_not_mistaken_for_a_credential(text: str) -> None:
    RepositoryContext(root="/repo", remote_url=text)


@pytest.mark.parametrize(
    "attributes",
    [
        {"api_key": "x"},
        {"access_token": "x"},
        {"Bad Key": "x"},
        {"output": "x" * 501},
        {"ratio": 0.5},
        {"nested": {"a": 1}},
        {f"k{index}": 1 for index in range(17)},
    ],
)
def test_events_hold_only_small_scalar_attributes(attributes: dict) -> None:
    with pytest.raises(ValidationError):
        ExecutionEvent(workspace_id=WS, kind=EventKind.ACTIVITY, summary="s", attributes=attributes)


def test_event_attributes_cannot_be_changed_afterwards() -> None:
    source = {"files": 1}
    event = ExecutionEvent(workspace_id=WS, kind=EventKind.ACTIVITY, summary="s", attributes=source)
    source["files"] = 2
    assert event.attributes["files"] == 1
    with pytest.raises(TypeError):
        event.attributes["files"] = 3  # type: ignore[index]


@pytest.mark.parametrize("changes", [{"path": "notes.txt"}, {"sha256": "abc"}, {"size_bytes": -1}])
def test_document_references_are_validated(changes: dict) -> None:
    values: dict = {
        "workspace_id": WS,
        "path": "docs/a.md",
        "title": "A",
        "sha256": "0" * 64,
        "size_bytes": 1,
    }
    DocumentReference(**values)
    with pytest.raises(ValidationError):
        DocumentReference(**values | changes)
