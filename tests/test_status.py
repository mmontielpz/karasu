"""The offered actions must agree with the domain: no second governance engine."""

from collections.abc import Callable
from itertools import product

import pytest
from conftest import AGENT, HUMAN, make_report, make_scope

from karusu.app.status import Action, Condition, assess, latest_run
from karusu.domain import (
    MAX_RUNS_PER_REVISION,
    AgentSession,
    DomainError,
    ErrorCode,
    Mission,
    MissionStatus,
    Outcome,
    ProviderRun,
    RunStatus,
    SessionKind,
)
from karusu.storage import StorageError, WorkspaceStore

DECISION = {"scope_revision": 1, "result_revision": "abc123", "reference": "r"}


def mission_in(store: WorkspaceStore, status: MissionStatus, **changes: object) -> Mission:
    """A stored mission brought to `status` through the store's own operations."""
    mission = Mission(workspace_id=store.workspace.id, title="M", scope=make_scope(**changes))
    store.add_mission(mission, AGENT)
    if status is MissionStatus.DRAFT:
        return mission
    if status is MissionStatus.CANCELLED:
        return store.cancel_mission(mission.id, HUMAN)
    store.submit_mission(mission.id, AGENT)
    if status is MissionStatus.PROPOSED:
        return store.get_mission(mission.id)
    store.authorize_mission(mission.id, HUMAN, scope_revision=1, reference="r")
    if status is MissionStatus.AUTHORIZED:
        return store.get_mission(mission.id)
    session = execution_session(store, mission.id)
    store.start_mission(mission.id, session.id, AGENT)
    if status is MissionStatus.RUNNING:
        return store.get_mission(mission.id)
    store.report_mission(mission.id, make_report())
    if status is MissionStatus.ACCEPTED:
        store.accept_mission(mission.id, HUMAN, **DECISION)
    if status is MissionStatus.REJECTED:
        store.reject_mission(mission.id, HUMAN, **DECISION)
    return store.get_mission(mission.id)


def execution_session(store: WorkspaceStore, mission_id: str) -> AgentSession:
    session = AgentSession(
        workspace_id=store.workspace.id, kind=SessionKind.EXECUTION, mission_id=mission_id
    )
    store.add_session(session)
    return session


def start_run(store: WorkspaceStore, mission_id: str) -> ProviderRun:
    session = execution_session(store, mission_id)
    return store.begin_run(session.id, "fake", HUMAN)


ATTEMPTS: dict[Action, Callable[[WorkspaceStore, str], object]] = {
    Action.SUBMIT: lambda s, m: s.submit_mission(m, HUMAN),
    Action.AUTHORIZE: lambda s, m: s.authorize_mission(m, HUMAN, scope_revision=1, reference="r"),
    Action.RUN: start_run,
    Action.ACCEPT: lambda s, m: s.accept_mission(m, HUMAN, **DECISION),
    Action.REJECT: lambda s, m: s.reject_mission(m, HUMAN, **DECISION),
    Action.RETRY: lambda s, m: s.retry_mission(m, HUMAN, scope_revision=1, reference="r"),
    Action.CANCEL: lambda s, m: s.cancel_mission(m, HUMAN),
}


@pytest.mark.parametrize(
    ("status", "action"), list(product(MissionStatus, ATTEMPTS)), ids=lambda v: str(v)
)
def test_an_action_is_offered_exactly_when_the_store_allows_it(
    store: WorkspaceStore, status: MissionStatus, action: Action
) -> None:
    mission = mission_in(store, status)
    offered = action in assess(mission).actions
    try:
        ATTEMPTS[action](store, mission.id)
        allowed = True
    except (DomainError, StorageError):
        allowed = False
    assert offered == allowed


def test_no_mission_offers_nothing() -> None:
    situation = assess(None)
    assert (situation.condition, situation.actions) == (Condition.IDLE, frozenset())


@pytest.mark.parametrize(
    ("status", "condition"),
    [
        (RunStatus.FAILED, Condition.ERROR),
        (RunStatus.TIMED_OUT, Condition.ERROR),
        (RunStatus.INTERRUPTED, Condition.ERROR),
        (RunStatus.COMPLETED, Condition.ERROR),  # Finished, but nothing was reported.
        (RunStatus.CANCELLED, Condition.READY),
        (RunStatus.REVOKED, Condition.READY),
    ],
)
def test_how_the_latest_run_ended(
    store: WorkspaceStore, status: RunStatus, condition: Condition
) -> None:
    mission = mission_in(store, MissionStatus.RUNNING)
    run = start_run(store, mission.id)
    error = ErrorCode.PROVIDER_FAILURE if status is RunStatus.FAILED else None
    run = store.finish_run(run.id, status, error=error)
    situation = assess(mission, run, attempts_used=1, runs_made=1)
    assert (situation.condition, Action.RUN in situation.actions) == (condition, True)
    exhausted = assess(mission, run, attempts_used=mission.scope.max_attempts)
    assert exhausted.condition is Condition.BLOCKED
    assert Action.RUN not in exhausted.actions


def test_limits_and_other_work_withhold_run(store: WorkspaceStore) -> None:
    mission = mission_in(store, MissionStatus.AUTHORIZED)
    assert Action.RUN in assess(mission).actions
    assert Action.RUN not in assess(mission, busy=True).actions
    capped = assess(mission, runs_made=MAX_RUNS_PER_REVISION)
    assert (capped.condition, Action.RUN in capped.actions) == (Condition.BLOCKED, False)


def test_an_open_run_must_be_dealt_with_first(store: WorkspaceStore) -> None:
    mission = mission_in(store, MissionStatus.RUNNING)
    run = start_run(store, mission.id)
    assert assess(mission, run).actions == {Action.ABANDON, Action.CANCEL}
    live = assess(mission, run, live=True)
    assert (live.condition, live.actions) == (Condition.RUNNING, {Action.STOP, Action.CANCEL})


@pytest.mark.parametrize(
    ("outcome", "condition"),
    [(Outcome.BLOCKED, Condition.BLOCKED), (Outcome.PARTIAL, Condition.WAITING)],
)
def test_only_a_pass_offers_acceptance(
    store: WorkspaceStore, outcome: Outcome, condition: Condition
) -> None:
    mission = mission_in(store, MissionStatus.RUNNING)
    reported = store.report_mission(mission.id, make_report(outcome=outcome))
    situation = assess(reported)
    assert situation.condition is condition
    assert Action.REJECT in situation.actions and Action.ACCEPT not in situation.actions


def test_the_latest_run_of_a_mission(store: WorkspaceStore) -> None:
    first = mission_in(store, MissionStatus.AUTHORIZED)
    second = mission_in(store, MissionStatus.AUTHORIZED)
    one = start_run(store, first.id)
    two = start_run(store, second.id)
    runs = store.list_runs()
    assert latest_run(runs, first.id).id == one.id
    assert latest_run(runs, second.id).id == two.id
    assert latest_run(runs, "msn_absent") is None
