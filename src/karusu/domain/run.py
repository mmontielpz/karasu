"""Provider runs: one bounded dispatch of a session to a provider, and what became of it."""

import math
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum
from typing import Self

from karusu.domain.common import (
    AuthorizationError,
    TransitionError,
    ValidationError,
    new_id,
    require_id,
    require_text,
    require_type,
    require_utc,
    utc_now,
)
from karusu.domain.session import ProviderRef


class RunStatus(StrEnum):
    RUNNING = "running"
    COMPLETED = "completed"  # The provider finished. This is not a mission outcome.
    FAILED = "failed"
    CANCELLED = "cancelled"
    TIMED_OUT = "timed_out"
    REVOKED = "revoked"  # Authority ended while the run was in progress.
    INTERRUPTED = "interrupted"  # Never reported back; closed explicitly.


class ErrorCode(StrEnum):
    UNAVAILABLE = "unavailable"
    UNAUTHENTICATED = "unauthenticated"
    UNSUPPORTED_CAPABILITY = "unsupported_capability"
    CONTINUATION_UNAVAILABLE = "continuation_unavailable"
    CONTEXT_REJECTED = "context_rejected"
    RATE_LIMITED = "rate_limited"
    PROTOCOL_ERROR = "protocol_error"
    PROVIDER_FAILURE = "provider_failure"
    POLICY_VIOLATION = "policy_violation"  # The provider exceeded what the run allows.


MAX_RUNS_PER_REVISION = 20  # Every execution run, follow-ups included.


class AttemptLimitError(AuthorizationError):
    """The approved scope allows no further execution attempts."""


@dataclass(frozen=True, kw_only=True)
class Usage:
    """Only what a provider reported. A missing figure stays unknown, never zero."""

    input_tokens: int | None = None
    output_tokens: int | None = None
    cost_usd: float | None = None
    duration_ms: int | None = None

    def __post_init__(self) -> None:
        for name in ("input_tokens", "output_tokens", "duration_ms"):
            value = getattr(self, name)
            if value is not None and (type(value) is not int or value < 0):
                raise ValidationError(f"usage.{name} must be a non-negative integer")
        cost = self.cost_usd
        if cost is not None and (
            type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0
        ):
            raise ValidationError("usage.cost_usd must be a non-negative number")
        if all(
            value is None
            for value in (self.input_tokens, self.output_tokens, cost, self.duration_ms)
        ):
            raise ValidationError("usage needs at least one reported figure")


@dataclass(frozen=True, kw_only=True)
class ProviderRun:
    """Run metadata. Prompts and provider output are deliberately not part of it."""

    workspace_id: str
    session_id: str
    provider: str
    mission_id: str | None = None
    scope_revision: int | None = None
    follow_up: bool = False  # Continues a completed run of the same session.
    status: RunStatus = RunStatus.RUNNING
    error: ErrorCode | None = None
    external_session_id: str | None = None
    usage: Usage | None = None
    id: str = field(default_factory=lambda: new_id("run"))
    started_at: datetime = field(default_factory=utc_now)
    finished_at: datetime | None = None

    def __post_init__(self) -> None:
        require_id(self.id, "run", "run.id")
        require_id(self.workspace_id, "ws", "run.workspace_id")
        require_id(self.session_id, "ses", "run.session_id")
        ProviderRef(provider=self.provider, external_id=self.external_session_id)
        require_type(self.status, RunStatus, "run.status")
        require_utc(self.started_at, "run.started_at")
        require_type(self.follow_up, bool, "run.follow_up")
        if (self.mission_id is None) != (self.scope_revision is None):
            raise ValidationError("a mission run names both mission and scope revision")
        if self.mission_id is not None:
            require_id(self.mission_id, "msn", "run.mission_id")
            require_type(self.scope_revision, int, "run.scope_revision")
        if (self.status is RunStatus.FAILED) != (self.error is not None):
            raise ValidationError("an error code is required for, and only for, failed runs")
        if self.error is not None:
            require_type(self.error, ErrorCode, "run.error")
        if self.usage is not None:
            require_type(self.usage, Usage, "run.usage")
        if self.external_session_id is not None:
            require_text(self.external_session_id, "run.external_session_id", 200)
        running = self.status is RunStatus.RUNNING
        if running != (self.finished_at is None):
            raise ValidationError("finished_at is required for, and only for, finished runs")
        if self.finished_at is not None:
            require_utc(self.finished_at, "run.finished_at")

    def finish(
        self,
        status: RunStatus,
        *,
        error: ErrorCode | None = None,
        external_session_id: str | None = None,
        usage: Usage | None = None,
        at: datetime | None = None,
    ) -> Self:
        if self.status is not RunStatus.RUNNING or status is RunStatus.RUNNING:
            raise TransitionError(f"run cannot move from {self.status} to {status}")
        return replace(
            self,
            status=status,
            error=error,
            external_session_id=external_session_id,
            usage=usage,
            finished_at=at or utc_now(),
        )
