"""What a mission needs from the person now, and which actions the domain would allow.

This only describes stored state. The domain and the store decide again when an action is
taken; nothing here grants authority.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from enum import StrEnum

from karusu.domain import (
    MAX_RUNS_PER_REVISION,
    Mission,
    MissionStatus,
    Outcome,
    ProviderRun,
    RunStatus,
)


class Condition(StrEnum):
    IDLE = "idle"
    DRAFT = "draft"
    WAITING = "waiting"  # A human gate.
    READY = "ready"
    RUNNING = "running"
    BLOCKED = "blocked"  # Cannot proceed as approved.
    ERROR = "error"  # Something failed.
    ACCEPTED = "accepted"
    REJECTED = "rejected"
    CANCELLED = "cancelled"


class Action(StrEnum):
    SUBMIT = "submit"
    AUTHORIZE = "authorize"
    RUN = "run"
    STOP = "stop"
    ACCEPT = "accept"
    REJECT = "reject"
    RETRY = "retry"
    CANCEL = "cancel"
    ABANDON = "abandon"


@dataclass(frozen=True)
class MissionSituation:
    condition: Condition
    headline: str
    actions: frozenset[Action] = frozenset()


def assess(
    mission: Mission | None,
    run: ProviderRun | None = None,
    *,
    live: bool = False,
    attempts_used: int = 0,
    runs_made: int = 0,
    busy: bool = False,
) -> MissionSituation:
    """`run` is the mission's latest run. `live` says this process is driving that mission now;
    `busy` says it is driving some other mission.
    """
    if mission is None:
        return MissionSituation(Condition.IDLE, "No mission yet. Draft one from planning.")
    status = mission.status
    terminal = status in (MissionStatus.ACCEPTED, MissionStatus.CANCELLED)
    cancel = set() if terminal else {Action.CANCEL}

    def situation(condition: Condition, headline: str, *actions: Action) -> MissionSituation:
        return MissionSituation(condition, headline, frozenset(actions) | cancel)

    if live:
        return situation(Condition.RUNNING, "Simulated run in progress.", Action.STOP)
    if run is not None and run.status is RunStatus.RUNNING:
        return situation(
            Condition.ERROR,
            "A run is unfinished and not being tracked. Abandon it to continue.",
            Action.ABANDON,
        )
    attempts_left = attempts_used < mission.scope.max_attempts and runs_made < MAX_RUNS_PER_REVISION
    start = (Action.RUN,) if attempts_left and not busy else ()
    if status is MissionStatus.DRAFT:
        return situation(Condition.DRAFT, "Draft. Submit it for approval.", Action.SUBMIT)
    if status is MissionStatus.PROPOSED:
        return situation(Condition.WAITING, "Waiting for your authorization.", Action.AUTHORIZE)
    if status is MissionStatus.AUTHORIZED:
        if not attempts_left:
            return situation(Condition.BLOCKED, "No approved attempts are left.")
        return situation(Condition.READY, "Authorized. Ready to run.", *start)
    if status is MissionStatus.RUNNING:
        current = run if run and run.scope_revision == mission.scope.revision else None
        if current is None:
            ended, condition = "No run yet.", Condition.READY
        elif current.status is RunStatus.COMPLETED:
            ended, condition = "A run finished without a recorded report.", Condition.ERROR
        elif current.status in (RunStatus.CANCELLED, RunStatus.REVOKED):
            ended, condition = f"Run {current.status.value}.", Condition.READY
        else:
            reason = f": {current.error.value.replace('_', ' ')}" if current.error else ""
            ended = f"Run {current.status.value.replace('_', ' ')}{reason}."
            condition = Condition.ERROR
        if not attempts_left:
            return situation(Condition.BLOCKED, f"{ended} No approved attempts are left.")
        return situation(condition, f"{ended} Run again or cancel.", *start)
    if status is MissionStatus.REPORTED:
        if mission.report.outcome is Outcome.BLOCKED:
            return situation(
                Condition.BLOCKED, "Reported blocked. It cannot be accepted.", Action.REJECT
            )
        if mission.report.outcome is Outcome.PARTIAL:
            return situation(
                Condition.WAITING, "Reported partial. It cannot be accepted.", Action.REJECT
            )
        if mission.scope.check_command:
            return situation(
                Condition.WAITING,
                "Passed. Accepting needs a recheck, which the workspace cannot run.",
                Action.REJECT,
            )
        return situation(
            Condition.WAITING, "Waiting for your acceptance.", Action.ACCEPT, Action.REJECT
        )
    if status is MissionStatus.REJECTED:
        if attempts_used >= mission.scope.max_attempts:
            return situation(Condition.REJECTED, "Rejected. No approved attempts are left.")
        return situation(Condition.REJECTED, "Rejected. You may allow a retry.", Action.RETRY)
    if status is MissionStatus.ACCEPTED:
        return MissionSituation(Condition.ACCEPTED, "Accepted by you.")
    return MissionSituation(Condition.CANCELLED, "Cancelled.")


def latest_run(runs: Sequence[ProviderRun], mission_id: str) -> ProviderRun | None:
    return next((run for run in reversed(runs) if run.mission_id == mission_id), None)
