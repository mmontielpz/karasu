"""Agent sessions and provider references."""

import re
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from typing import Self

from karusu.domain.common import (
    TransitionError,
    ValidationError,
    new_id,
    require_id,
    require_text,
    require_type,
    require_utc,
    utc_now,
)


class SessionKind(StrEnum):
    PLANNING = "planning"
    EXECUTION = "execution"


class SessionStatus(StrEnum):
    OPEN = "open"
    CLOSED = "closed"


@dataclass(frozen=True, kw_only=True)
class ProviderRef:
    """Opaque pointer to a provider and, optionally, its own session. Never a credential."""

    provider: str
    external_id: str | None = None

    def __post_init__(self) -> None:
        require_text(self.provider, "provider.provider", 64)
        if not re.fullmatch(r"[a-z0-9][a-z0-9-]*", self.provider):
            raise ValidationError("provider.provider must be a lowercase slug")
        if self.external_id is not None:
            require_text(self.external_id, "provider.external_id", 200)


@dataclass(frozen=True, kw_only=True)
class AgentSession:
    """A planning session, or an execution session bound to exactly one mission."""

    workspace_id: str
    kind: SessionKind
    mission_id: str | None = None
    provider: ProviderRef | None = None
    status: SessionStatus = SessionStatus.OPEN
    id: str = field(default_factory=lambda: new_id("ses"))
    created_at: datetime = field(default_factory=utc_now)
    closed_at: datetime | None = None

    def __post_init__(self) -> None:
        require_id(self.id, "ses", "session.id")
        require_id(self.workspace_id, "ws", "session.workspace_id")
        require_type(self.kind, SessionKind, "session.kind")
        require_type(self.status, SessionStatus, "session.status")
        require_utc(self.created_at, "session.created_at")
        if (self.kind is SessionKind.EXECUTION) != (self.mission_id is not None):
            raise ValidationError("execution sessions, and only those, are bound to a mission")
        if self.mission_id is not None:
            require_id(self.mission_id, "msn", "session.mission_id")
        if self.provider is not None:
            require_type(self.provider, ProviderRef, "session.provider")
        if (self.status is SessionStatus.CLOSED) != (self.closed_at is not None):
            raise ValidationError("closed_at is required for, and only for, closed sessions")
        if self.closed_at is not None:
            require_utc(self.closed_at, "session.closed_at")

    def close(self, *, at: datetime | None = None) -> Self:
        if self.status is not SessionStatus.OPEN:
            raise TransitionError("session is already closed")
        return replace(self, status=SessionStatus.CLOSED, closed_at=at or utc_now())

    def require_open(self, kind: SessionKind) -> None:
        if self.kind is not kind or self.status is not SessionStatus.OPEN:
            raise TransitionError(f"operation requires an open {kind} session")
