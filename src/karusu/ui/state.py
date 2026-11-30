"""Choose the mascot state from what is actually known about a run and its mission.

Nothing is estimated. A run counts as active only while this process is driving it, and a
finished run is never presented as an accepted mission.
"""

from dataclasses import dataclass

from karusu.design import MascotState
from karusu.dispatch import StreamEventKind
from karusu.domain import (
    Mission,
    MissionStatus,
    Outcome,
    ProviderRun,
    RunStatus,
    ValidationError,
)


@dataclass(frozen=True)
class MascotPresence:
    state: MascotState
    caption: str


_MISSION = {
    MissionStatus.DRAFT: (MascotState.IDLE, "Mission in draft"),
    MissionStatus.PROPOSED: (MascotState.WAITING, "Plan awaits your approval"),
    MissionStatus.AUTHORIZED: (MascotState.IDLE, "Mission authorized, not running"),
    MissionStatus.REPORTED: (MascotState.WAITING, "Report awaits your acceptance"),
    MissionStatus.ACCEPTED: (MascotState.COMPLETED, "Mission accepted"),
    MissionStatus.REJECTED: (MascotState.IDLE, "Mission rejected"),
    MissionStatus.CANCELLED: (MascotState.IDLE, "Mission cancelled"),
}
_FINISHED_RUN = {
    RunStatus.COMPLETED: (MascotState.COMPLETED, "Run finished"),
    RunStatus.FAILED: (MascotState.ERROR, "Run failed"),
    RunStatus.TIMED_OUT: (MascotState.ERROR, "Run timed out"),
    RunStatus.INTERRUPTED: (MascotState.ERROR, "Run interrupted"),
    RunStatus.CANCELLED: (MascotState.IDLE, "Run cancelled"),
    RunStatus.REVOKED: (MascotState.IDLE, "Run stopped: authority ended"),
}
_LIVE_RUN = {
    StreamEventKind.STARTED: (MascotState.THINKING, "Waiting for the provider"),
    StreamEventKind.TEXT: (MascotState.THINKING, "Receiving a reply"),
    StreamEventKind.TOOL_USE: (MascotState.WORKING, "Using a tool"),
    StreamEventKind.PERMISSION_DENIED: (MascotState.THINKING, "Permission denied, still running"),
}


def observe(
    *,
    run: ProviderRun | None = None,
    mission: Mission | None = None,
    live: bool = False,
    last_event: StreamEventKind | None = None,
) -> MascotPresence:
    """The presence for one session's focus.

    `run` is its latest run and `mission` the mission it serves, if any. `live` says this
    process is driving that run right now, and `last_event` is the latest event it received.
    """
    if run is not None and mission is not None and run.mission_id != mission.id:
        raise ValidationError("the run does not belong to this mission")
    if run is not None and run.status is RunStatus.RUNNING:
        if not live:  # Left by a crash, or the provider's stop could not be confirmed.
            return MascotPresence(MascotState.ERROR, "Run unfinished, not being tracked")
        known = _LIVE_RUN.get(last_event, (MascotState.THINKING, "Run in progress"))
        return MascotPresence(*known)
    if mission is not None:
        if mission.status is MissionStatus.REPORTED and mission.report.outcome is Outcome.BLOCKED:
            return MascotPresence(MascotState.WAITING, "Blocked: your decision needed")
        if mission.status is not MissionStatus.RUNNING:
            return MascotPresence(*_MISSION[mission.status])
        if run is not None and run.scope_revision != mission.scope.revision:
            run = None  # It belongs to a scope that no longer applies.
    if run is None:
        caption = "Idle" if mission is None else "Mission running, no active run"
        return MascotPresence(MascotState.IDLE, caption)
    state, caption = _FINISHED_RUN[run.status]
    if run.error is not None:
        caption = f"{caption}: {run.error.value.replace('_', ' ')}"
    return MascotPresence(state, caption)
