from collections.abc import Callable
from dataclasses import replace

import pytest
from conftest import AGENT, HUMAN, make_report, make_scope

from karusu.domain import (
    MISSION_TRANSITIONS,
    AgentSession,
    AuthorizationError,
    HumanDecision,
    Mission,
    MissionStatus,
    Outcome,
    SessionKind,
    TransitionError,
)

S = MissionStatus
WS = "ws_" + "0" * 32


def draft() -> Mission:
    return Mission(workspace_id=WS, title="Parser", scope=make_scope())


def execution_session(mission: Mission, **changes: object) -> AgentSession:
    values: dict = {"workspace_id": WS, "kind": SessionKind.EXECUTION, "mission_id": mission.id}
    return AgentSession(**values | changes)


def authorize(mission: Mission) -> Mission:
    return mission.authorize(HUMAN, scope_revision=mission.scope.revision, reference="brief")


def decision_args(mission: Mission) -> dict:
    return {
        "scope_revision": mission.scope.revision,
        "result_revision": "abc123",
        "reference": "review",
    }


OPERATIONS: dict[str, Callable[[Mission], Mission]] = {
    "revise": lambda m: m.revise(make_scope(objective="Changed")),
    "submit": Mission.submit,
    "authorize": authorize,
    "start": lambda m: m.start(execution_session(m)),
    "report": lambda m: m.record_report(make_report()),
    "accept": lambda m: m.accept(HUMAN, **decision_args(m)),
    "reject": lambda m: m.reject(HUMAN, **decision_args(m)),
    "cancel": lambda m: m.cancel(HUMAN),
    "retry": lambda m: m.retry(HUMAN, scope_revision=m.scope.revision),
}

# Written out independently of the implementation's table.
ALLOWED: dict[MissionStatus, dict[str, MissionStatus]] = {
    S.DRAFT: {"revise": S.DRAFT, "submit": S.PROPOSED, "cancel": S.CANCELLED},
    S.PROPOSED: {"revise": S.DRAFT, "authorize": S.AUTHORIZED, "cancel": S.CANCELLED},
    S.AUTHORIZED: {"revise": S.DRAFT, "start": S.RUNNING, "cancel": S.CANCELLED},
    S.RUNNING: {"revise": S.DRAFT, "report": S.REPORTED, "cancel": S.CANCELLED},
    S.REPORTED: {
        "revise": S.DRAFT,
        "accept": S.ACCEPTED,
        "reject": S.REJECTED,
        "cancel": S.CANCELLED,
    },
    S.REJECTED: {"revise": S.DRAFT, "retry": S.AUTHORIZED, "cancel": S.CANCELLED},
    S.ACCEPTED: {},
    S.CANCELLED: {},
}

PATHS: dict[MissionStatus, tuple[str, ...]] = {
    S.DRAFT: (),
    S.PROPOSED: ("submit",),
    S.AUTHORIZED: ("submit", "authorize"),
    S.RUNNING: ("submit", "authorize", "start"),
    S.REPORTED: ("submit", "authorize", "start", "report"),
    S.ACCEPTED: ("submit", "authorize", "start", "report", "accept"),
    S.REJECTED: ("submit", "authorize", "start", "report", "reject"),
    S.CANCELLED: ("cancel",),
}


def mission_in(status: MissionStatus) -> Mission:
    mission = draft()
    for name in PATHS[status]:
        mission = OPERATIONS[name](mission)
    assert mission.status is status
    return mission


@pytest.mark.parametrize("operation", OPERATIONS)
@pytest.mark.parametrize("status", MissionStatus)
def test_every_status_and_operation(status: MissionStatus, operation: str) -> None:
    mission = mission_in(status)
    expected = ALLOWED[status].get(operation)
    if expected is None:
        with pytest.raises(TransitionError):
            OPERATIONS[operation](mission)
    else:
        assert OPERATIONS[operation](mission).status is expected


def test_transition_table_matches_the_operations() -> None:
    expected = {status: frozenset(results.values()) for status, results in ALLOWED.items()}
    assert expected == MISSION_TRANSITIONS


@pytest.mark.parametrize(
    ("status", "operation"),
    [
        (S.PROPOSED, lambda m: m.authorize(AGENT, scope_revision=1, reference="self")),
        (S.REPORTED, lambda m: m.accept(AGENT, **decision_args(m))),
        (S.REPORTED, lambda m: m.reject(AGENT, **decision_args(m))),
        (S.RUNNING, lambda m: m.cancel(AGENT)),
        (S.REJECTED, lambda m: m.retry(AGENT, scope_revision=1)),
    ],
)
def test_agents_cannot_pass_human_gates(status: MissionStatus, operation: Callable) -> None:
    with pytest.raises(AuthorizationError):
        operation(mission_in(status))


def test_authorization_is_bound_to_the_reviewed_scope_revision() -> None:
    revised = mission_in(S.PROPOSED).revise(make_scope(objective="Wider")).submit()
    assert revised.scope.revision == 2
    with pytest.raises(AuthorizationError):
        revised.authorize(HUMAN, scope_revision=1, reference="stale")


def test_revising_authorized_work_removes_the_authorization() -> None:
    revised = mission_in(S.RUNNING).revise(make_scope(allowed_paths=("src",)))
    assert (revised.status, revised.approval) == (S.DRAFT, None)
    with pytest.raises(TransitionError):
        revised.start(execution_session(revised))


@pytest.mark.parametrize("changes", [{"scope_revision": 2}, {"result_revision": "other"}])
def test_acceptance_names_the_reviewed_result(changes: dict) -> None:
    mission = mission_in(S.REPORTED)
    with pytest.raises(AuthorizationError):
        mission.accept(HUMAN, **decision_args(mission) | changes)


def test_a_passing_report_is_not_acceptance() -> None:
    mission = mission_in(S.REPORTED)
    assert mission.report is not None and mission.report.outcome is Outcome.PASS
    assert mission.acceptance is None


def test_start_requires_the_missions_own_open_execution_session() -> None:
    mission = mission_in(S.AUTHORIZED)
    for session in [
        AgentSession(workspace_id=WS, kind=SessionKind.PLANNING),
        execution_session(draft()),
        execution_session(mission).close(),
        execution_session(mission, workspace_id="ws_" + "1" * 32),
    ]:
        with pytest.raises(AuthorizationError):
            mission.start(session)


@pytest.mark.parametrize("status", [S.AUTHORIZED, S.RUNNING, S.REPORTED, S.ACCEPTED])
def test_authorized_states_cannot_be_constructed_without_approval(status: MissionStatus) -> None:
    with pytest.raises(AuthorizationError):
        replace(mission_in(status), approval=None)


def test_approval_cannot_be_forged_onto_a_draft_or_another_revision() -> None:
    approval = HumanDecision(actor=HUMAN, scope_revision=2, reference="x")
    with pytest.raises(AuthorizationError):
        replace(draft(), approval=approval)
    with pytest.raises(AuthorizationError):
        replace(mission_in(S.AUTHORIZED), approval=approval)
