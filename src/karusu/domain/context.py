"""Engineering document references and explicit, bounded context transfer."""

import re
from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum

from karusu.domain.common import (
    Actor,
    TransitionError,
    ValidationError,
    new_id,
    require_id,
    require_relative_path,
    require_text,
    require_type,
    require_utc,
    utc_now,
)
from karusu.domain.planning import RETIRED_STATUSES, Decision, PlanningRecord, Requirement
from karusu.domain.session import AgentSession, SessionStatus

MAX_DOCUMENT_BYTES = 256 * 1024
DEFAULT_CONTEXT_ITEMS = 32
DEFAULT_CONTEXT_BYTES = 64 * 1024
CONTEXT_ITEMS_CEILING = 128
CONTEXT_BYTES_CEILING = 256 * 1024
MAX_BRIEF_CHARS = 4000


@dataclass(frozen=True, kw_only=True)
class ContextLimits:
    """How much context may move at once. Configurable up to fixed ceilings."""

    max_items: int = DEFAULT_CONTEXT_ITEMS
    max_bytes: int = DEFAULT_CONTEXT_BYTES

    def __post_init__(self) -> None:
        for name, ceiling in (
            ("max_items", CONTEXT_ITEMS_CEILING),
            ("max_bytes", CONTEXT_BYTES_CEILING),
        ):
            value = getattr(self, name)
            if type(value) is not int or not 1 <= value <= ceiling:
                raise ValidationError(f"limits.{name} must be 1 to {ceiling}")

    def check(self, items: int, size_bytes: int) -> None:
        if items > self.max_items:
            raise ValidationError(f"context exceeds {self.max_items} items")
        if size_bytes > self.max_bytes:
            raise ValidationError(f"context exceeds {self.max_bytes} bytes")


@dataclass(frozen=True, kw_only=True)
class DocumentReference:
    """Points at one version of a Markdown file. The file, not this record, holds the text."""

    workspace_id: str
    path: str
    title: str
    sha256: str
    size_bytes: int
    id: str = field(default_factory=lambda: new_id("doc"))
    created_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_id(self.id, "doc", "document.id")
        require_id(self.workspace_id, "ws", "document.workspace_id")
        require_relative_path(self.path, "document.path")
        if not self.path.endswith(".md"):
            raise ValidationError("document.path must be a Markdown file")
        require_text(self.title, "document.title", 200)
        if not isinstance(self.sha256, str) or not re.fullmatch(r"[0-9a-f]{64}", self.sha256):
            raise ValidationError("document.sha256 must be a lowercase SHA-256 digest")
        if type(self.size_bytes) is not int or not 0 <= self.size_bytes <= MAX_DOCUMENT_BYTES:
            raise ValidationError(f"document.size_bytes must be 0 to {MAX_DOCUMENT_BYTES}")
        require_utc(self.created_at, "document.created_at")


class ContextItemKind(StrEnum):
    REQUIREMENT = "requirement"
    DECISION = "decision"
    DOCUMENT = "document"


_ITEM_PREFIX = {
    ContextItemKind.REQUIREMENT: "req",
    ContextItemKind.DECISION: "dec",
    ContextItemKind.DOCUMENT: "doc",
}

Transferable = Requirement | Decision | DocumentReference


@dataclass(frozen=True)
class ContextItem:
    kind: ContextItemKind
    record_id: str

    def __post_init__(self) -> None:
        require_type(self.kind, ContextItemKind, "item.kind")
        require_id(self.record_id, _ITEM_PREFIX[self.kind], "item.record_id")


@dataclass(frozen=True, kw_only=True)
class ContextTransfer:
    """What one session deliberately handed to a session of the other kind."""

    workspace_id: str
    source_session_id: str
    target_session_id: str
    actor: Actor
    items: tuple[ContextItem, ...]
    size_bytes: int
    brief: str = ""
    id: str = field(default_factory=lambda: new_id("ctx"))
    created_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_id(self.id, "ctx", "transfer.id")
        require_id(self.workspace_id, "ws", "transfer.workspace_id")
        require_id(self.source_session_id, "ses", "transfer.source_session_id")
        require_id(self.target_session_id, "ses", "transfer.target_session_id")
        require_type(self.actor, Actor, "transfer.actor")
        require_text(self.brief, "transfer.brief", MAX_BRIEF_CHARS, empty=True)
        require_utc(self.created_at, "transfer.created_at")
        object.__setattr__(self, "items", tuple(self.items))
        if self.source_session_id == self.target_session_id:
            raise ValidationError("context cannot be transferred to the same session")
        if not self.items and not self.brief.strip():
            raise ValidationError("a transfer needs at least one item or a brief")
        if len(set(self.items)) != len(self.items):
            raise ValidationError("a transfer cannot repeat an item")
        if type(self.size_bytes) is not int or self.size_bytes < 0:
            raise ValidationError("transfer.size_bytes must be a non-negative integer")
        # Stored transfers are held to the ceilings; `compose` applies the configured limits.
        ContextLimits(max_items=CONTEXT_ITEMS_CEILING, max_bytes=CONTEXT_BYTES_CEILING).check(
            len(self.items), self.size_bytes
        )

    @classmethod
    def compose(
        cls,
        source: AgentSession,
        target: AgentSession,
        records: Sequence[Transferable],
        *,
        actor: Actor,
        brief: str = "",
        limits: ContextLimits | None = None,
    ) -> "ContextTransfer":
        if source.workspace_id != target.workspace_id or any(
            record.workspace_id != source.workspace_id for record in records
        ):
            raise ValidationError("context cannot cross workspaces")
        if source.kind is target.kind:
            raise ValidationError("transfer connects a planning and an execution session")
        if SessionStatus.CLOSED in (source.status, target.status):
            raise TransitionError("transfer requires two open sessions")
        items = []
        size = len(brief.encode())
        for record in records:
            if isinstance(record, DocumentReference):
                kind, record_size = ContextItemKind.DOCUMENT, record.size_bytes
            elif isinstance(record, PlanningRecord):
                if record.status in RETIRED_STATUSES:
                    raise ValidationError(f"cannot transfer a {record.status} record")
                text = record.statement
                kind = ContextItemKind.REQUIREMENT
                if isinstance(record, Decision):
                    kind = ContextItemKind.DECISION
                    text += record.rationale
                record_size = len(text.encode())
            else:
                raise ValidationError("only requirements, decisions and documents transfer")
            items.append(ContextItem(kind, record.id))
            size += record_size
        (limits or ContextLimits()).check(len(items), size)
        return cls(
            workspace_id=source.workspace_id,
            source_session_id=source.id,
            target_session_id=target.id,
            actor=actor,
            items=tuple(items),
            size_bytes=size,
            brief=brief,
        )
