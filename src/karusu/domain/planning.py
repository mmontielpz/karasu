"""Planning conversations, requirements and decisions."""

from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from typing import ClassVar, Self

from karusu.domain.common import (
    ActorKind,
    TransitionError,
    ValidationError,
    new_id,
    require_id,
    require_text,
    require_type,
    require_utc,
    utc_now,
)

MAX_MESSAGE_CHARS = 16_000


class RecordStatus(StrEnum):
    PROPOSED = "proposed"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    SUPERSEDED = "superseded"


RECORD_TRANSITIONS: dict[RecordStatus, frozenset[RecordStatus]] = {
    RecordStatus.PROPOSED: frozenset(
        {RecordStatus.ACCEPTED, RecordStatus.REJECTED, RecordStatus.SUPERSEDED}
    ),
    RecordStatus.ACCEPTED: frozenset({RecordStatus.SUPERSEDED}),
    RecordStatus.REJECTED: frozenset(),
    RecordStatus.SUPERSEDED: frozenset(),
}

RETIRED_STATUSES = frozenset({RecordStatus.REJECTED, RecordStatus.SUPERSEDED})


@dataclass(frozen=True, kw_only=True)
class PlanningRecord:
    """A requirement or decision. Its wording never changes; a new record supersedes it."""

    prefix: ClassVar[str]

    id: str
    workspace_id: str
    statement: str
    status: RecordStatus = RecordStatus.PROPOSED
    superseded_by: str | None = None
    document_id: str | None = None
    created_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_id(self.id, self.prefix, "record.id")
        require_id(self.workspace_id, "ws", "record.workspace_id")
        require_text(self.statement, "record.statement", 2000)
        require_type(self.status, RecordStatus, "record.status")
        require_utc(self.created_at, "record.created_at")
        if self.document_id is not None:
            require_id(self.document_id, "doc", "record.document_id")
        if (self.status is RecordStatus.SUPERSEDED) != (self.superseded_by is not None):
            raise ValidationError("superseded_by is required for, and only for, superseded records")
        if self.superseded_by is not None:
            require_id(self.superseded_by, self.prefix, "record.superseded_by")
            if self.superseded_by == self.id:
                raise ValidationError("a record cannot supersede itself")

    def move_to(self, status: RecordStatus, *, superseded_by: str | None = None) -> Self:
        if status not in RECORD_TRANSITIONS[self.status]:
            raise TransitionError(f"record cannot move from {self.status} to {status}")
        return replace(self, status=status, superseded_by=superseded_by)


@dataclass(frozen=True, kw_only=True)
class Requirement(PlanningRecord):
    prefix: ClassVar[str] = "req"

    id: str = field(default_factory=lambda: new_id("req"))


@dataclass(frozen=True, kw_only=True)
class Decision(PlanningRecord):
    prefix: ClassVar[str] = "dec"

    id: str = field(default_factory=lambda: new_id("dec"))
    rationale: str = ""

    def __post_init__(self) -> None:
        super().__post_init__()
        require_text(self.rationale, "decision.rationale", 4000, empty=True)


@dataclass(frozen=True, kw_only=True)
class Conversation:
    workspace_id: str
    title: str
    id: str = field(default_factory=lambda: new_id("conv"))
    created_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_id(self.id, "conv", "conversation.id")
        require_id(self.workspace_id, "ws", "conversation.workspace_id")
        require_text(self.title, "conversation.title", 200)
        require_utc(self.created_at, "conversation.created_at")


@dataclass(frozen=True, kw_only=True)
class Message:
    """One bounded turn, written by a planning session. `sequence` is set by persistence."""

    workspace_id: str
    conversation_id: str
    session_id: str
    author: ActorKind
    content: str
    id: str = field(default_factory=lambda: new_id("msg"))
    created_at: datetime = field(default_factory=utc_now)
    sequence: int | None = None

    def __post_init__(self) -> None:
        require_id(self.id, "msg", "message.id")
        require_id(self.workspace_id, "ws", "message.workspace_id")
        require_id(self.conversation_id, "conv", "message.conversation_id")
        require_id(self.session_id, "ses", "message.session_id")
        require_type(self.author, ActorKind, "message.author")
        require_text(self.content, "message.content", MAX_MESSAGE_CHARS)
        require_utc(self.created_at, "message.created_at")
