"""Integration of the dispatcher, the store and the deterministic fake provider."""

import asyncio
import subprocess
import sys
from collections.abc import Callable, Coroutine
from dataclasses import replace
from pathlib import Path
from typing import Any

import pytest
from conftest import AGENT, HUMAN, authorized_mission, make_report, make_scope, planning_session

from karusu.dispatch import Dispatcher, RunResult, StreamEvent, StreamEventKind
from karusu.domain import (
    AgentSession,
    AttemptLimitError,
    AuthorizationError,
    ContextLimits,
    ErrorCode,
    EventKind,
    Mission,
    MissionStatus,
    Permission,
    ProviderRef,
    RecordStatus,
    Requirement,
    RunStatus,
    SessionKind,
    TransitionError,
    Usage,
    ValidationError,
    Workspace,
)
from karusu.providers import (
    AuthState,
    Availability,
    Capability,
    ProviderError,
    ProviderEvent,
    ProviderEventKind,
    ProviderOutcome,
)
from karusu.providers.fake import HANG, FakeProvider, full_status
from karusu.storage import ConflictError, WorkspaceStore, describe_document

TEXT = ProviderEvent(ProviderEventKind.TEXT, text="thinking out loud")
TOOL = ProviderEvent(ProviderEventKind.TOOL_USE, name="edit", text="raw tool input")
DENIED = ProviderEvent(ProviderEventKind.PERMISSION_DENIED, name="shell")
DONE = ProviderOutcome(text="final answer", external_session_id="ext-1")


def bounded(coroutine: Coroutine) -> Any:
    """Run a scenario, failing instead of hanging if a stop condition is broken."""
    return asyncio.run(asyncio.wait_for(coroutine, 10))


def execution_session(
    store: WorkspaceStore, mission: Mission | None = None, **changes: object
) -> AgentSession:
    mission = mission or authorized_mission(store)
    session = AgentSession(
        workspace_id=store.workspace.id,
        kind=SessionKind.EXECUTION,
        mission_id=mission.id,
        **changes,
    )
    store.add_session(session)
    return session


def mission_with(store: WorkspaceStore, **scope: object) -> Mission:
    mission = Mission(workspace_id=store.workspace.id, title="Task", scope=make_scope(**scope))
    store.add_mission(mission, AGENT)
    store.submit_mission(mission.id, AGENT)
    return store.authorize_mission(mission.id, HUMAN, scope_revision=1, reference="brief")


def dispatcher(store: WorkspaceStore, provider: FakeProvider, **options: object) -> Dispatcher:
    return Dispatcher(store, [provider], poll_seconds=0.005, **options)


def execute(
    store: WorkspaceStore, provider: FakeProvider, session: AgentSession, **options: object
) -> RunResult:
    coroutine = dispatcher(store, provider).execute(session.id, "fake", actor=AGENT, **options)
    return bounded(coroutine)


def plan(
    store: WorkspaceStore, provider: FakeProvider, session: AgentSession, **options: object
) -> RunResult:
    coroutine = dispatcher(store, provider).plan(
        session.id, "fake", "What should we build?", actor=HUMAN, **options
    )
    return bounded(coroutine)


# Discovery and capabilities


class BrokenProvider(FakeProvider):
    async def status(self):
        raise RuntimeError("secret internal detail")


class StuckProvider(FakeProvider):
    async def status(self):
        await asyncio.Event().wait()


def test_discovery_reports_every_provider_and_hides_failures(store: WorkspaceStore) -> None:
    providers = [
        FakeProvider(),
        BrokenProvider(provider_id="broken"),
        StuckProvider(provider_id="stuck"),
        FakeProvider(provider_id="liar", status=full_status("someone-else")),
    ]
    found = bounded(Dispatcher(store, providers, status_timeout_seconds=0.02).discover())
    assert [(s.provider, s.availability) for s in found] == [
        ("fake", Availability.AVAILABLE),
        ("broken", Availability.UNAVAILABLE),
        ("stuck", Availability.UNAVAILABLE),
        ("liar", Availability.UNAVAILABLE),
    ]
    assert "secret" not in " ".join(status.detail for status in found)


def test_provider_ids_are_unique(store: WorkspaceStore) -> None:
    with pytest.raises(ValidationError):
        Dispatcher(store, [FakeProvider(), FakeProvider()])


def without(capability: Capability) -> dict:
    return {"capabilities": frozenset(Capability) - {capability}}


@pytest.mark.parametrize(
    ("change", "continuing", "code"),
    [
        ({"availability": Availability.UNAVAILABLE}, False, ErrorCode.UNAVAILABLE),
        ({"availability": Availability.UNKNOWN}, False, ErrorCode.UNAVAILABLE),
        ({"auth": AuthState.UNAUTHENTICATED}, False, ErrorCode.UNAUTHENTICATED),
        (without(Capability.EXECUTION), False, ErrorCode.UNSUPPORTED_CAPABILITY),
        (without(Capability.PERMISSION_CONTROL), False, ErrorCode.UNSUPPORTED_CAPABILITY),
        (without(Capability.SESSION_CONTINUATION), True, ErrorCode.UNSUPPORTED_CAPABILITY),
        ({}, True, ErrorCode.CONTINUATION_UNAVAILABLE),
    ],
)
def test_unusable_providers_are_refused_without_consuming_an_attempt(
    store: WorkspaceStore, change: dict, continuing: bool, code: ErrorCode
) -> None:
    session = execution_session(store)
    provider = FakeProvider(status=replace(full_status(), **change))
    with pytest.raises(ProviderError) as error:
        execute(store, provider, session, continue_session=continuing)
    assert error.value.code is code
    assert provider.requests == [] and store.list_runs() == ()
    assert store.get_mission(session.mission_id).status is MissionStatus.AUTHORIZED


def test_unknown_authentication_is_left_to_the_provider(store: WorkspaceStore) -> None:
    provider = FakeProvider(status=replace(full_status(), auth=AuthState.UNKNOWN))
    assert execute(store, provider, execution_session(store)).status is RunStatus.COMPLETED


def test_unregistered_provider_is_refused(store: WorkspaceStore) -> None:
    session = execution_session(store)
    with pytest.raises(ProviderError):
        bounded(Dispatcher(store, []).execute(session.id, "fake", actor=AGENT))


# Authorization and permissions


def test_request_comes_from_the_approved_scope(store: WorkspaceStore) -> None:
    mission = mission_with(
        store,
        allowed_paths=("src",),
        constraints=("stdlib only",),
        exclusions=("no UI",),
        permissions=(Permission.WRITE_FILES,),
    )
    provider = FakeProvider()
    execute(store, provider, execution_session(store, mission))
    (request,) = provider.requests
    assert request.instruction == mission.scope.objective
    assert request.permissions == {Permission.WRITE_FILES}
    assert request.allowed_paths == ("src",)
    assert request.constraints == ("stdlib only",)
    assert request.exclusions == ("no UI",)
    assert request.context == () and request.continue_from is None


def test_permissions_default_to_read_only(store: WorkspaceStore) -> None:
    provider = FakeProvider()
    execute(store, provider, execution_session(store))
    plan(store, provider, planning_session(store))
    assert [request.permissions for request in provider.requests] == [frozenset(), frozenset()]


def test_provider_must_be_able_to_grant_the_approved_permissions(store: WorkspaceStore) -> None:
    mission = mission_with(store, permissions=(Permission.NETWORK_ACCESS,))
    provider = FakeProvider(
        status=replace(full_status(), permissions=frozenset({Permission.WRITE_FILES}))
    )
    with pytest.raises(ProviderError) as error:
        execute(store, provider, execution_session(store, mission))
    assert error.value.code is ErrorCode.UNSUPPORTED_CAPABILITY
    assert provider.requests == []


def test_planning_and_execution_entry_points_refuse_the_other_session(
    store: WorkspaceStore,
) -> None:
    provider = FakeProvider()
    with pytest.raises(AuthorizationError):
        execute(store, provider, planning_session(store))
    with pytest.raises(AuthorizationError):
        plan(store, provider, execution_session(store))
    assert provider.requests == []


@pytest.mark.parametrize(
    "revoke",
    [
        lambda store, mission: store.cancel_mission(mission.id, HUMAN),
        lambda store, mission: store.revise_mission(mission.id, make_scope(), AGENT),
    ],
)
def test_no_dispatch_without_current_authorization(store: WorkspaceStore, revoke: Callable) -> None:
    mission = authorized_mission(store)
    session = execution_session(store, mission)
    revoke(store, mission)
    provider = FakeProvider()
    with pytest.raises(TransitionError):
        execute(store, provider, session)
    assert provider.requests == []


def test_session_stays_with_its_provider(store: WorkspaceStore) -> None:
    session = execution_session(store, provider=ProviderRef(provider="other"))
    provider = FakeProvider()
    with pytest.raises(AuthorizationError):
        execute(store, provider, session)
    assert provider.requests == []


# Events and results


def test_events_are_ordered_normalized_and_only_metadata_is_persisted(
    store: WorkspaceStore, store_path: Path
) -> None:
    session = execution_session(store)
    seen: list[StreamEvent] = []
    outcome = replace(DONE, usage=Usage(input_tokens=10, output_tokens=3))
    result = execute(
        store, FakeProvider(TEXT, TOOL, DENIED, outcome), session, on_event=seen.append
    )
    assert [event.sequence for event in seen] == [1, 2, 3, 4, 5]
    assert [event.kind for event in seen] == [
        StreamEventKind.STARTED,
        StreamEventKind.TEXT,
        StreamEventKind.TOOL_USE,
        StreamEventKind.PERMISSION_DENIED,
        StreamEventKind.FINISHED,
    ]
    assert {event.run_id for event in seen} == {result.run.id}
    assert seen[-1].status is result.status is RunStatus.COMPLETED
    assert result.text == "final answer"
    assert result.denied_tools == ("shell",)
    assert result.run.usage == Usage(input_tokens=10, output_tokens=3)
    assert result.run.usage.cost_usd is None

    recorded = store.list_events(session_id=session.id)
    assert [event.kind for event in recorded][1:] == [
        EventKind.RUN_STARTED,
        EventKind.ACTIVITY,
        EventKind.ERROR,
        EventKind.RUN_FINISHED,
    ]
    assert recorded[2].summary == "Tool used: edit"
    store.close()
    stored = b"".join(path.read_bytes() for path in store_path.parent.iterdir())
    for private in (b"thinking out loud", b"raw tool input", b"final answer"):
        assert private not in stored


def test_unreported_usage_stays_unknown(store: WorkspaceStore) -> None:
    assert execute(store, FakeProvider(), execution_session(store)).run.usage is None
    with pytest.raises(ValidationError):
        Usage()


def test_completion_is_not_a_mission_outcome(store: WorkspaceStore) -> None:
    session = execution_session(store)
    execute(store, FakeProvider(), session)
    mission = store.get_mission(session.mission_id)
    assert (mission.status, mission.report) == (MissionStatus.RUNNING, None)


def test_result_text_is_bounded(store: WorkspaceStore) -> None:
    result = execute(
        store, FakeProvider(ProviderOutcome(text="x" * 70_000)), execution_session(store)
    )
    assert (len(result.text), result.truncated) == (64_000, True)


# Failures


@pytest.mark.parametrize(
    ("script", "code"),
    [
        ((ProviderOutcome(error=ErrorCode.RATE_LIMITED),), ErrorCode.RATE_LIMITED),
        ((ProviderError(ErrorCode.UNAUTHENTICATED),), ErrorCode.UNAUTHENTICATED),
        ((RuntimeError("vendor secret"),), ErrorCode.PROVIDER_FAILURE),
        ((TEXT,), ErrorCode.PROTOCOL_ERROR),
        (("not an event",), ErrorCode.PROTOCOL_ERROR),
    ],
)
def test_provider_failures_are_normalized(
    store: WorkspaceStore, script: tuple, code: ErrorCode
) -> None:
    provider = FakeProvider(*script)
    session = execution_session(store)
    result = execute(store, provider, session)
    assert (result.status, result.error) == (RunStatus.FAILED, code)
    assert result.run.status is RunStatus.FAILED and result.provider_stopped
    assert provider.stopped == 1
    assert all("vendor secret" not in str(event) for event in store.list_events())


def test_event_flood_is_a_protocol_error(
    store: WorkspaceStore, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("karusu.dispatch.MAX_EVENTS", 3)
    result = execute(store, FakeProvider(*[TEXT] * 20, DONE), execution_session(store))
    assert result.error is ErrorCode.PROTOCOL_ERROR


# Cancellation, timeout and revocation


def test_timeout_stops_the_provider(store: WorkspaceStore) -> None:
    provider = FakeProvider(TOOL, HANG)
    result = execute(store, provider, execution_session(store), timeout_seconds=0.2)
    assert (result.status, result.error, provider.stopped) == (RunStatus.TIMED_OUT, None, 1)
    assert result.run.status is RunStatus.TIMED_OUT


@pytest.mark.parametrize("seconds", [0, -1, 3601])
def test_timeout_is_bounded(store: WorkspaceStore, seconds: float) -> None:
    with pytest.raises(ValidationError):
        execute(store, FakeProvider(), execution_session(store), timeout_seconds=seconds)


def test_cancellation_stops_the_provider(store: WorkspaceStore) -> None:
    provider = FakeProvider(TOOL, HANG)
    session = execution_session(store)

    async def scenario() -> RunResult:
        cancel = asyncio.Event()

        def on_event(event: StreamEvent) -> None:
            if event.kind is StreamEventKind.TOOL_USE:
                cancel.set()

        return await dispatcher(store, provider).execute(
            session.id, "fake", actor=AGENT, cancel=cancel, on_event=on_event
        )

    result = bounded(scenario())
    assert (result.status, provider.stopped) == (RunStatus.CANCELLED, 1)
    assert result.run.status is RunStatus.CANCELLED


def test_cancellation_wins_over_a_late_completion(store: WorkspaceStore) -> None:
    session = execution_session(store)

    async def scenario() -> RunResult:
        cancel = asyncio.Event()
        provider = FakeProvider(cancel.set, DONE)
        return await dispatcher(store, provider).execute(
            session.id, "fake", actor=AGENT, cancel=cancel
        )

    result = bounded(scenario())
    assert (result.status, result.text) == (RunStatus.CANCELLED, "")
    assert result.run.external_session_id is None


def test_cancel_before_start_invokes_nothing(store: WorkspaceStore) -> None:
    provider = FakeProvider()
    session = execution_session(store)

    async def scenario() -> None:
        cancel = asyncio.Event()
        cancel.set()
        await dispatcher(store, provider).execute(session.id, "fake", actor=AGENT, cancel=cancel)

    with pytest.raises(TransitionError):
        bounded(scenario())
    assert provider.requests == [] and store.list_runs() == ()


def test_cancelling_the_calling_task_records_and_stops(store: WorkspaceStore) -> None:
    provider = FakeProvider(HANG)
    session = execution_session(store)

    async def scenario() -> None:
        task = asyncio.create_task(
            dispatcher(store, provider).execute(session.id, "fake", actor=AGENT)
        )
        while not provider.requests:
            await asyncio.sleep(0.001)
        task.cancel()
        await task

    with pytest.raises(asyncio.CancelledError):
        bounded(scenario())
    assert provider.stopped == 1
    assert [run.status for run in store.list_runs()] == [RunStatus.CANCELLED]


def test_failing_event_handler_does_not_leave_the_provider_running(
    store: WorkspaceStore,
) -> None:
    provider = FakeProvider(TOOL, HANG)

    def on_event(event: StreamEvent) -> None:
        if event.kind is StreamEventKind.TOOL_USE:
            raise KeyError("ui bug")

    with pytest.raises(KeyError):
        execute(store, provider, execution_session(store), on_event=on_event)
    assert provider.stopped == 1
    assert [run.status for run in store.list_runs()] == [RunStatus.INTERRUPTED]


@pytest.mark.parametrize("how", ["cancel", "revise", "close", "retire"])
def test_losing_authority_mid_run_stops_the_provider(store: WorkspaceStore, how: str) -> None:
    requirement = Requirement(workspace_id=store.workspace.id, statement="r")
    store.add_record(requirement)
    mission = mission_with(store, requirement_ids=(requirement.id,))
    session = execution_session(store, mission)
    revoke = {
        "cancel": lambda: store.cancel_mission(mission.id, HUMAN),
        "revise": lambda: store.revise_mission(mission.id, make_scope(), AGENT),
        "close": lambda: store.close_session(session.id),
        "retire": lambda: store.move_record(requirement.id, RecordStatus.REJECTED, HUMAN),
    }[how]
    provider = FakeProvider(lambda: revoke() and None, HANG)
    result = execute(store, provider, session, timeout_seconds=5)
    assert (result.status, provider.stopped) == (RunStatus.REVOKED, 1)
    assert result.run.status is RunStatus.REVOKED


class StubbornProvider(FakeProvider):
    """Ignores the first cancellation, as a badly behaved adapter might."""

    async def run(self, request):
        self.requests.append(request)
        try:
            await asyncio.sleep(10)
        except asyncio.CancelledError:
            await asyncio.sleep(0.3)
        yield DONE


def test_unconfirmed_stop_blocks_further_dispatch(store: WorkspaceStore) -> None:
    session = execution_session(store)
    provider = StubbornProvider()
    runner = dispatcher(store, provider, stop_grace_seconds=0.02)
    result = bounded(runner.execute(session.id, "fake", actor=AGENT, timeout_seconds=0.02))
    # An unconfirmed stop is never reported as a normal ending (KARUSU-010-R3).
    assert (result.status, result.provider_stopped) == (RunStatus.FAILED, False)
    assert result.run.status is RunStatus.RUNNING
    assert store.unconfirmed_cleanups() == (result.run.id,)
    with pytest.raises(TransitionError, match="unfinished"):
        execute(store, FakeProvider(), session)
    with pytest.raises(TransitionError, match="unfinished"):
        store.report_mission(session.mission_id, make_report())


# Single flight, attempts and restart


def test_one_run_at_a_time_per_mission(store: WorkspaceStore) -> None:
    mission = authorized_mission(store)
    first, second = execution_session(store, mission), execution_session(store, mission)
    provider = FakeProvider(HANG)

    async def scenario() -> None:
        runner = dispatcher(store, provider)
        task = asyncio.create_task(runner.execute(first.id, "fake", actor=AGENT))
        while not provider.requests:
            await asyncio.sleep(0.001)
        try:
            with pytest.raises(TransitionError, match="unfinished"):
                await runner.execute(second.id, "fake", actor=AGENT)
        finally:
            task.cancel()
            await asyncio.gather(task, return_exceptions=True)

    bounded(scenario())
    assert len(provider.requests) == 1


def test_attempts_are_bounded_per_approved_revision(store: WorkspaceStore) -> None:
    mission = mission_with(store, max_attempts=2)
    session = execution_session(store, mission)
    failing = FakeProvider(ProviderError(ErrorCode.PROVIDER_FAILURE))
    execute(store, failing, session)
    assert len(failing.requests) == 1  # Nothing is retried on its own.
    execute(store, failing, session)
    with pytest.raises(AttemptLimitError):
        execute(store, failing, session)
    assert len(failing.requests) == 2

    store.revise_mission(mission.id, make_scope(max_attempts=2), AGENT)
    store.submit_mission(mission.id, AGENT)
    with pytest.raises(TransitionError):
        execution_session(store, store.get_mission(mission.id))
    renewed = store.authorize_mission(mission.id, HUMAN, scope_revision=2, reference="again")
    execute(store, failing, execution_session(store, renewed))
    assert len(failing.requests) == 3


def test_human_retry_keeps_the_approval_and_the_attempt_count(store: WorkspaceStore) -> None:
    mission = mission_with(store, max_attempts=2)
    execute(store, FakeProvider(), execution_session(store, mission))
    store.report_mission(mission.id, make_report())
    store.reject_mission(
        mission.id, HUMAN, scope_revision=1, result_revision="abc123", reference="not yet"
    )
    with pytest.raises(AuthorizationError):
        store.retry_mission(mission.id, AGENT, scope_revision=1, reference="self")
    with pytest.raises(AuthorizationError):
        store.retry_mission(mission.id, HUMAN, scope_revision=2, reference="stale")
    retried = store.retry_mission(mission.id, HUMAN, scope_revision=1, reference="fix it")
    assert (retried.status, retried.approval) == (MissionStatus.AUTHORIZED, mission.approval)
    assert (retried.report, retried.acceptance) == (None, None)
    assert store.list_events(mission_id=mission.id)[-1].attributes["reason"] == "fix it"

    execute(store, FakeProvider(), execution_session(store, retried))
    store.report_mission(mission.id, make_report("def456"))
    store.reject_mission(
        mission.id, HUMAN, scope_revision=1, result_revision="def456", reference="no"
    )
    with pytest.raises(AttemptLimitError):
        store.retry_mission(mission.id, HUMAN, scope_revision=1, reference="once more")
    assert store.get_mission(mission.id).status is MissionStatus.REJECTED


RESTART = """
import asyncio, os, sys
from karusu.dispatch import Dispatcher
from karusu.domain import Actor, ActorKind
from karusu.providers.fake import FakeProvider
from karusu.storage import WorkspaceStore

store = WorkspaceStore.open(sys.argv[1])
runner = Dispatcher(store, [FakeProvider(lambda: os._exit(23))])
asyncio.run(runner.execute(sys.argv[2], "fake", actor=Actor(ActorKind.AGENT, "agent")))
"""


def test_nothing_executes_after_a_restart(store_path: Path, workspace: Workspace) -> None:
    with WorkspaceStore.create(store_path, workspace) as store:
        session = execution_session(store, mission_with(store, max_attempts=2))
    died = subprocess.run([sys.executable, "-c", RESTART, str(store_path), session.id], timeout=30)
    assert died.returncode == 23

    provider = FakeProvider()
    with WorkspaceStore.open(store_path) as store:
        events = store.list_events()
        runner = dispatcher(store, provider)
        bounded(runner.discover())
        (orphan,) = store.list_runs()
        assert orphan.status is RunStatus.RUNNING
        assert provider.requests == [] and store.list_events() == events

        with pytest.raises(TransitionError, match="unfinished"):
            execute(store, provider, session)
        with pytest.raises(AuthorizationError):
            store.abandon_run(orphan.id, AGENT)
        assert store.abandon_run(orphan.id, HUMAN).status is RunStatus.INTERRUPTED
        assert provider.requests == []

        execute(store, provider, session)  # The second and last approved attempt.
        with pytest.raises(AttemptLimitError):
            execute(store, provider, session)


def test_finished_runs_are_immutable(store: WorkspaceStore) -> None:
    result = execute(store, FakeProvider(), execution_session(store))
    with pytest.raises(TransitionError):
        store.finish_run(result.run.id, RunStatus.CANCELLED)


# Sessions, continuation and context


def test_continuation_is_explicit(store: WorkspaceStore) -> None:
    session = planning_session(store)
    provider = FakeProvider(DONE)
    plan(store, provider, session)
    plan(store, provider, session)
    plan(store, provider, session, continue_session=True)
    assert [request.continue_from for request in provider.requests] == [None, None, "ext-1"]


def test_planning_and_execution_provider_sessions_are_isolated(store: WorkspaceStore) -> None:
    planner = planning_session(store)
    executor = execution_session(store)
    plan(store, FakeProvider(DONE), planner)
    with pytest.raises(ProviderError) as error:
        execute(store, FakeProvider(), executor, continue_session=True)
    assert error.value.code is ErrorCode.CONTINUATION_UNAVAILABLE

    reused = execute(store, FakeProvider(DONE), executor)
    assert (reused.status, reused.error) == (RunStatus.FAILED, ErrorCode.PROTOCOL_ERROR)
    assert reused.text == "" and reused.run.external_session_id is None
    assert store.continuation_for(executor.id, "fake") is None
    assert store.continuation_for(planner.id, "fake") == "ext-1"
    with pytest.raises(ConflictError):
        run = store.begin_run(executor.id, "fake", AGENT)
        store.finish_run(run.id, RunStatus.COMPLETED, external_session_id="ext-1")


def test_planning_runs_persist_metadata_only(store: WorkspaceStore) -> None:
    session = planning_session(store)
    result = plan(store, FakeProvider(TEXT, TOOL, DONE), session)
    assert result.run.mission_id is None and result.text == "final answer"
    assert [e.kind for e in store.list_events(session_id=session.id)] == [
        EventKind.SESSION_OPENED,
        EventKind.RUN_STARTED,
        EventKind.RUN_FINISHED,
    ]
    assert store.list_conversations() == ()


def test_context_reaches_a_provider_only_when_named(store: WorkspaceStore) -> None:
    root = Path(store.workspace.repository.root)
    (root / "design.md").write_text("# Design\n", encoding="utf-8")
    planner, executor = planning_session(store), execution_session(store)
    requirement = Requirement(workspace_id=store.workspace.id, statement="Parse numbers")
    document = describe_document(store.workspace, "design.md", "Design")
    store.add_record(requirement)
    store.add_document(document)
    transfer = store.transfer_context(
        planner.id, executor.id, [requirement.id, document.id], actor=HUMAN, brief="Go"
    )
    provider = FakeProvider()
    execute(store, provider, executor)
    execute(store, provider, executor, transfer_ids=[transfer.id, transfer.id])
    bare, informed = provider.requests
    assert bare.context == () and bare.briefs == ()
    assert [(e.record_id, e.text, e.path) for e in informed.context] == [
        (requirement.id, "Parse numbers", None),
        (document.id, "Design", "design.md"),
    ]
    assert informed.briefs == ("Go",)
    started = [e for e in store.list_events() if e.kind is EventKind.RUN_STARTED]
    assert [e.attributes["context_bytes"] for e in started] == [0, transfer.size_bytes]


@pytest.mark.parametrize("problem", ["foreign", "retired", "changed", "oversized"])
def test_unsafe_context_is_refused(store: WorkspaceStore, problem: str) -> None:
    root = Path(store.workspace.repository.root)
    (root / "design.md").write_text("# Design\n", encoding="utf-8")
    planner, executor = planning_session(store), execution_session(store)
    other = execution_session(store)
    requirement = Requirement(workspace_id=store.workspace.id, statement="Parse numbers")
    document = describe_document(store.workspace, "design.md", "Design")
    store.add_record(requirement)
    store.add_document(document)
    target = other if problem == "foreign" else executor
    transfer = store.transfer_context(
        planner.id, target.id, [requirement.id, document.id], actor=HUMAN
    )
    if problem == "retired":
        store.move_record(requirement.id, RecordStatus.REJECTED, HUMAN)
    if problem == "changed":
        (root / "design.md").write_text("# Different\n", encoding="utf-8")
    limits = ContextLimits(max_items=1) if problem == "oversized" else None
    provider = FakeProvider()
    with pytest.raises(ProviderError) as error:
        bounded(
            dispatcher(store, provider, limits=limits).execute(
                executor.id, "fake", actor=AGENT, transfer_ids=[transfer.id]
            )
        )
    assert error.value.code is ErrorCode.CONTEXT_REJECTED
    assert provider.requests == [] and store.list_runs() == ()
