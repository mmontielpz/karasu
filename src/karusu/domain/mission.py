"""Missions, bounded execution scope, lifecycle and human authorization."""

from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum

from karusu.domain.common import (
    Actor,
    ActorKind,
    AuthorizationError,
    TransitionError,
    ValidationError,
    new_id,
    require_id,
    require_relative_path,
    require_text,
    require_type,
    require_utc,
    text_tuple,
    utc_now,
)
from karusu.domain.session import AgentSession, SessionKind, SessionStatus


class MissionStatus(StrEnum):
    DRAFT = "draft"
    PROPOSED = "proposed"
    AUTHORIZED = "authorized"
    RUNNING = "running"
    REPORTED = "reported"
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


_S = MissionStatus

DEFAULT_MAX_ATTEMPTS = 3  # The first attempt and two retries.
MAX_ATTEMPTS_CEILING = 10


class Permission(StrEnum):
    """What execution may do beyond reading. Nothing is granted unless the scope lists it."""

    WRITE_FILES = "write_files"
    RUN_COMMANDS = "run_commands"
    NETWORK_ACCESS = "network_access"


MISSION_TRANSITIONS: dict[MissionStatus, frozenset[MissionStatus]] = {
    _S.DRAFT: frozenset({_S.DRAFT, _S.PROPOSED, _S.CANCELLED}),
    _S.PROPOSED: frozenset({_S.DRAFT, _S.AUTHORIZED, _S.CANCELLED}),
    _S.AUTHORIZED: frozenset({_S.DRAFT, _S.RUNNING, _S.CANCELLED}),
    _S.RUNNING: frozenset({_S.DRAFT, _S.REPORTED, _S.CANCELLED}),
    _S.REPORTED: frozenset({_S.DRAFT, _S.ACCEPTED, _S.REJECTED, _S.CANCELLED}),
    _S.REJECTED: frozenset({_S.DRAFT, _S.AUTHORIZED, _S.CANCELLED}),
    _S.ACCEPTED: frozenset(),
    _S.CANCELLED: frozenset(),
}

# Which records each status carries: (approval, report, acceptance). None means optional.
_REQUIRED_RECORDS: dict[MissionStatus, tuple[bool | None, bool | None, bool]] = {
    _S.DRAFT: (False, False, False),
    _S.PROPOSED: (False, False, False),
    _S.AUTHORIZED: (True, False, False),
    _S.RUNNING: (True, False, False),
    _S.REPORTED: (True, True, False),
    _S.ACCEPTED: (True, True, True),
    _S.REJECTED: (True, True, True),
    _S.CANCELLED: (None, None, False),
}


class Outcome(StrEnum):
    """Technical result. It never implies human acceptance."""

    PASS = "pass"
    PARTIAL = "partial"
    BLOCKED = "blocked"


@dataclass(frozen=True, kw_only=True)
class ExecutionScope:
    """What one mission may do. Declarative: it does not confine a process."""

    objective: str
    acceptance_criteria: tuple[str, ...]
    allowed_paths: tuple[str, ...] = ()
    exclusions: tuple[str, ...] = ()
    constraints: tuple[str, ...] = ()
    requirement_ids: tuple[str, ...] = ()
    permissions: tuple[Permission, ...] = ()
    max_attempts: int = DEFAULT_MAX_ATTEMPTS
    revision: int = 1
    # Verification contract, approved with the rest of the scope. Path patterns follow the
    # external verifier. `protected_paths` restricts; the two `allowed`/`ignorable` lists permit.
    # `check_command` is one argument vector that the host runs, never a shell, and
    # `check_program_sha256` is the content of its program as approved.
    protected_paths: tuple[str, ...] = ()
    allowed_sensitive_paths: tuple[str, ...] = ()
    ignorable_paths: tuple[str, ...] = ()
    check_command: tuple[str, ...] = ()
    check_program_sha256: str = ""

    def __post_init__(self) -> None:
        require_text(self.objective, "scope.objective", 2000)
        for name in (
            "acceptance_criteria",
            "allowed_paths",
            "exclusions",
            "constraints",
            "requirement_ids",
            "protected_paths",
            "allowed_sensitive_paths",
            "ignorable_paths",
            "check_command",
        ):
            object.__setattr__(self, name, text_tuple(getattr(self, name), f"scope.{name}"))
        if not self.acceptance_criteria:
            raise ValidationError("scope needs at least one acceptance criterion")
        for name in (
            "allowed_paths",
            "protected_paths",
            "allowed_sensitive_paths",
            "ignorable_paths",
        ):
            for path in getattr(self, name):
                require_relative_path(path, f"scope.{name}")
        require_type(self.check_program_sha256, str, "scope.check_program_sha256")
        digest = self.check_program_sha256
        if bool(self.check_command) != bool(digest) or (
            digest and (len(digest) != 64 or digest.strip("0123456789abcdef"))
        ):
            raise ValidationError(
                "a check command needs the lowercase SHA-256 of its program, and only then"
            )
        for requirement_id in self.requirement_ids:
            require_id(requirement_id, "req", "scope.requirement_ids")
        object.__setattr__(self, "permissions", tuple(self.permissions))
        for permission in self.permissions:
            require_type(permission, Permission, "scope.permissions")
        if len(set(self.permissions)) != len(self.permissions):
            raise ValidationError("scope.permissions cannot repeat")
        if type(self.max_attempts) is not int or not 1 <= self.max_attempts <= MAX_ATTEMPTS_CEILING:
            raise ValidationError(f"scope.max_attempts must be 1 to {MAX_ATTEMPTS_CEILING}")
        if type(self.revision) is not int or self.revision < 1:
            raise ValidationError("scope.revision must be a positive integer")


@dataclass(frozen=True, kw_only=True)
class HumanDecision:
    """A human gate: plan approval or acceptance, tied to one scope revision."""

    actor: Actor
    scope_revision: int
    reference: str
    decided_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_type(self.actor, Actor, "decision.actor")
        if self.actor.kind is not ActorKind.HUMAN:
            raise AuthorizationError("only a human can authorize, accept or reject")
        require_type(self.scope_revision, int, "decision.scope_revision")
        require_text(self.reference, "decision.reference", 500)
        require_utc(self.decided_at, "decision.decided_at")


@dataclass(frozen=True, kw_only=True)
class MissionReport:
    actor: Actor
    outcome: Outcome
    result_revision: str
    summary: str
    reported_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_type(self.actor, Actor, "report.actor")
        require_type(self.outcome, Outcome, "report.outcome")
        require_text(self.result_revision, "report.result_revision", 200)
        require_text(self.summary, "report.summary", 500)
        require_utc(self.reported_at, "report.reported_at")


@dataclass(frozen=True, kw_only=True)
class Mission:
    """Immutable mission state. Each lifecycle method returns the next state."""

    workspace_id: str
    title: str
    scope: ExecutionScope
    status: MissionStatus = MissionStatus.DRAFT
    approval: HumanDecision | None = None
    report: MissionReport | None = None
    acceptance: HumanDecision | None = None
    id: str = field(default_factory=lambda: new_id("msn"))
    created_at: datetime = field(default_factory=utc_now)
    updated_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_id(self.id, "msn", "mission.id")
        require_id(self.workspace_id, "ws", "mission.workspace_id")
        require_text(self.title, "mission.title", 200)
        require_type(self.scope, ExecutionScope, "mission.scope")
        require_type(self.status, MissionStatus, "mission.status")
        require_utc(self.created_at, "mission.created_at")
        require_utc(self.updated_at, "mission.updated_at")
        records = (
            ("approval", self.approval, HumanDecision),
            ("report", self.report, MissionReport),
            ("acceptance", self.acceptance, HumanDecision),
        )
        for (name, value, kind), required in zip(
            records, _REQUIRED_RECORDS[self.status], strict=True
        ):
            if value is not None:
                require_type(value, kind, f"mission.{name}")
            if required is not None and required != (value is not None):
                expectation = "requires" if required else "cannot have"
                raise AuthorizationError(f"{self.status} mission {expectation} {name}")
        for decision in (self.approval, self.acceptance):
            if decision is not None and decision.scope_revision != self.scope.revision:
                raise AuthorizationError("decision does not match the current scope revision")

    @property
    def permits_execution_sessions(self) -> bool:
        return self.status in (MissionStatus.AUTHORIZED, MissionStatus.RUNNING)

    def revise(self, scope: ExecutionScope, *, at: datetime | None = None) -> "Mission":
        """Replace the scope. Any approval, report and acceptance stop applying."""
        self._require_transition(MissionStatus.DRAFT)
        return self._to(
            MissionStatus.DRAFT,
            at,
            scope=replace(scope, revision=self.scope.revision + 1),
            approval=None,
            report=None,
            acceptance=None,
        )

    def submit(self, *, at: datetime | None = None) -> "Mission":
        self._require_transition(MissionStatus.PROPOSED)
        return self._to(MissionStatus.PROPOSED, at)

    def authorize(
        self, actor: Actor, *, scope_revision: int, reference: str, at: datetime | None = None
    ) -> "Mission":
        """Gate 1: a human approves the scope revision they reviewed."""
        self._require_status(MissionStatus.PROPOSED, MissionStatus.AUTHORIZED)
        at = at or utc_now()
        approval = HumanDecision(
            actor=actor, scope_revision=scope_revision, reference=reference, decided_at=at
        )
        return self._to(MissionStatus.AUTHORIZED, at, approval=approval)

    def retry(self, actor: Actor, *, scope_revision: int, at: datetime | None = None) -> "Mission":
        """A human allows more work on a rejected result, under the unchanged approval."""
        self._require_status(MissionStatus.REJECTED, MissionStatus.AUTHORIZED)
        if actor.kind is not ActorKind.HUMAN:
            raise AuthorizationError("only a human can allow a retry")
        if scope_revision != self.scope.revision:
            raise AuthorizationError("retry does not match the current scope revision")
        return self._to(MissionStatus.AUTHORIZED, at, report=None, acceptance=None)

    def start(self, session: AgentSession, *, at: datetime | None = None) -> "Mission":
        self._require_transition(MissionStatus.RUNNING)
        if (
            session.kind is not SessionKind.EXECUTION
            or session.status is not SessionStatus.OPEN
            or session.mission_id != self.id
            or session.workspace_id != self.workspace_id
        ):
            raise AuthorizationError("start requires this mission's open execution session")
        return self._to(MissionStatus.RUNNING, at)

    def record_report(self, report: MissionReport) -> "Mission":
        self._require_transition(MissionStatus.REPORTED)
        return self._to(MissionStatus.REPORTED, report.reported_at, report=report)

    def accept(
        self,
        actor: Actor,
        *,
        scope_revision: int,
        result_revision: str,
        reference: str,
        at: datetime | None = None,
    ) -> "Mission":
        """Gate 2: a human accepts the identified result."""
        return self._decide(
            MissionStatus.ACCEPTED, actor, scope_revision, result_revision, reference, at
        )

    def reject(
        self,
        actor: Actor,
        *,
        scope_revision: int,
        result_revision: str,
        reference: str,
        at: datetime | None = None,
    ) -> "Mission":
        return self._decide(
            MissionStatus.REJECTED, actor, scope_revision, result_revision, reference, at
        )

    def cancel(self, actor: Actor, *, at: datetime | None = None) -> "Mission":
        self._require_transition(MissionStatus.CANCELLED)
        if actor.kind is not ActorKind.HUMAN:
            raise AuthorizationError("only a human can cancel a mission")
        return self._to(MissionStatus.CANCELLED, at, acceptance=None)

    def _decide(
        self,
        target: MissionStatus,
        actor: Actor,
        scope_revision: int,
        result_revision: str,
        reference: str,
        at: datetime | None,
    ) -> "Mission":
        self._require_transition(target)
        at = at or utc_now()
        decision = HumanDecision(
            actor=actor, scope_revision=scope_revision, reference=reference, decided_at=at
        )
        if self.report is None or self.report.result_revision != result_revision:
            raise AuthorizationError("decision does not match the reported result revision")
        if target is MissionStatus.ACCEPTED and self.report.outcome is not Outcome.PASS:
            raise AuthorizationError(f"a {self.report.outcome} result cannot be accepted")
        return self._to(target, at, acceptance=decision)

    def _require_status(self, source: MissionStatus, target: MissionStatus) -> None:
        if self.status is not source:
            raise TransitionError(f"mission cannot move from {self.status} to {target}")

    def _require_transition(self, target: MissionStatus) -> None:
        if target not in MISSION_TRANSITIONS[self.status]:
            raise TransitionError(f"mission cannot move from {self.status} to {target}")

    def _to(self, target: MissionStatus, at: datetime | None, **changes: object) -> "Mission":
        return replace(self, status=target, updated_at=at or utc_now(), **changes)
