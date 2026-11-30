"""Structured execution events: short summaries and scalar attributes, never raw output."""

import re
from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import datetime
from enum import StrEnum
from types import MappingProxyType

from karusu.domain.common import (
    Actor,
    AuthorizationError,
    ValidationError,
    new_id,
    require_id,
    require_text,
    require_type,
    require_utc,
    utc_now,
)
from karusu.domain.mission import Mission, MissionStatus
from karusu.domain.session import AgentSession, SessionKind

MAX_ATTRIBUTES = 16
_SECRET_KEY = re.compile(r"password|passwd|secret|token|credential|api_?key|authorization")


class EventKind(StrEnum):
    MISSION_CREATED = "mission_created"
    MISSION_TRANSITIONED = "mission_transitioned"
    SESSION_OPENED = "session_opened"
    SESSION_CLOSED = "session_closed"
    CONTEXT_TRANSFERRED = "context_transferred"
    RUN_STARTED = "run_started"
    RUN_FINISHED = "run_finished"
    ACTIVITY = "activity"
    CHECK = "check"
    ERROR = "error"


# The only kinds a caller may report. The rest are written alongside the change they describe.
ACTIVITY_KINDS = frozenset({EventKind.ACTIVITY, EventKind.CHECK, EventKind.ERROR})


@dataclass(frozen=True, kw_only=True)
class ExecutionEvent:
    workspace_id: str
    kind: EventKind
    summary: str
    session_id: str | None = None
    mission_id: str | None = None
    attributes: Mapping[str, str | int | bool] = field(default_factory=dict)
    id: str = field(default_factory=lambda: new_id("evt"))
    occurred_at: datetime = field(default_factory=utc_now)
    sequence: int | None = None

    def __post_init__(self) -> None:
        require_id(self.id, "evt", "event.id")
        require_id(self.workspace_id, "ws", "event.workspace_id")
        require_type(self.kind, EventKind, "event.kind")
        require_text(self.summary, "event.summary", 500)
        require_utc(self.occurred_at, "event.occurred_at")
        if self.session_id is not None:
            require_id(self.session_id, "ses", "event.session_id")
        if self.mission_id is not None:
            require_id(self.mission_id, "msn", "event.mission_id")
        require_type(self.attributes, Mapping, "event.attributes")
        attributes = dict(self.attributes)
        if len(attributes) > MAX_ATTRIBUTES:
            raise ValidationError(f"event.attributes exceeds {MAX_ATTRIBUTES} entries")
        for key, value in attributes.items():
            if not isinstance(key, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,63}", key):
                raise ValidationError("event attribute keys must be short snake_case names")
            if _SECRET_KEY.search(key):
                raise ValidationError(f"event attribute '{key}' may hold a credential")
            if isinstance(value, str):
                require_text(value, f"event.attributes.{key}", 500, empty=True)
            elif not isinstance(value, int):
                raise ValidationError("event attribute values must be str, int or bool")
        object.__setattr__(self, "attributes", MappingProxyType(attributes))


def require_activity_allowed(
    event: ExecutionEvent, session: AgentSession, mission: Mission
) -> None:
    """Activity is accepted only from a running mission's own open execution session."""
    if event.kind not in ACTIVITY_KINDS:
        raise AuthorizationError(f"{event.kind} events cannot be reported directly")
    session.require_open(SessionKind.EXECUTION)
    if not (
        event.session_id == session.id and event.mission_id == session.mission_id == mission.id
    ):
        raise AuthorizationError("event does not belong to this session and mission")
    if mission.status is not MissionStatus.RUNNING:
        raise AuthorizationError("activity requires a running, authorized mission")


def mission_event(
    before: Mission | None, after: Mission, actor: Actor, *, reason: str = ""
) -> ExecutionEvent:
    """The audit record for creating a mission or changing its state."""
    attributes: dict[str, str | int | bool] = {
        "to": after.status.value,
        "scope_revision": after.scope.revision,
        "actor_kind": actor.kind.value,
        "actor_name": actor.name,
    }
    if before is None:
        kind, summary = EventKind.MISSION_CREATED, "Mission created"
    else:
        kind = EventKind.MISSION_TRANSITIONED
        summary = f"Mission moved from {before.status} to {after.status}"
        attributes["from"] = before.status.value
    if after.status is MissionStatus.AUTHORIZED and after.approval:
        attributes["reference"] = after.approval.reference
    if after.status is MissionStatus.REPORTED and after.report:
        attributes["outcome"] = after.report.outcome.value
        attributes["result_revision"] = after.report.result_revision
        attributes["report_summary"] = after.report.summary
    if after.acceptance and after.report:
        attributes["reference"] = after.acceptance.reference
        attributes["result_revision"] = after.report.result_revision
    if reason:
        attributes["reason"] = reason
    return ExecutionEvent(
        workspace_id=after.workspace_id,
        mission_id=after.id,
        kind=kind,
        summary=summary,
        attributes=attributes,
        occurred_at=after.updated_at,
    )
