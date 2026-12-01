"""The workspace application layer: opening, governance, simulated runs and persistence."""

import asyncio
import json
import os
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from gitrepo import fingerprint, git, make_repo

from karusu.app import (
    Action,
    Condition,
    Scenario,
    WorkspaceController,
    WorkspaceError,
)
from karusu.app.controller import HUMAN
from karusu.app.location import (
    PREFERENCES,
    Preferences,
    default_state_directory,
    load_preferences,
    save_preferences,
    workspace_directory,
)
from karusu.app.providers import provider_reports
from karusu.domain import (
    ActorKind,
    AuthorizationError,
    EventKind,
    ExecutionScope,
    Mission,
    MissionStatus,
    Outcome,
    Permission,
    RecordStatus,
    RunStatus,
    SessionKind,
    SessionStatus,
    ValidationError,
)
from karusu.providers import ProviderStatus
from karusu.providers.simulated import SimulatedProvider
from karusu.repository import NotARepositoryError


class Recorder(SimulatedProvider):
    """Instant, and remembers every request it was given."""

    def __init__(self, delay: float = 0.0) -> None:
        super().__init__(delay_seconds=delay)
        self.requests = []

    async def run(self, request):
        self.requests.append(request)
        async for item in super().run(request):
            yield item


class Bench:
    def __init__(self, tmp_path: Path) -> None:
        self.repo = make_repo(tmp_path / "repo")
        self.state = tmp_path / "state"
        self.provider = Recorder()
        self.notices: list[tuple[str, str]] = []

    async def open(self, **options: object) -> WorkspaceController:
        controller = await WorkspaceController.open(
            self.repo, self.state, provider=self.provider, **options
        )
        controller.subscribe(lambda: None, lambda *notice: self.notices.append(notice))
        return controller


@pytest.fixture
def bench(tmp_path: Path) -> Bench:
    return Bench(tmp_path)


def run(bench: Bench, scenario: Callable[[WorkspaceController], Awaitable]) -> Any:
    """Open the workspace, run the scenario, always shut down, and never hang."""

    async def wrapped() -> Any:
        controller = await bench.open()
        try:
            return await scenario(controller)
        finally:
            await controller.shutdown()

    return asyncio.run(asyncio.wait_for(wrapped(), 30))


def scope(**changes: object) -> ExecutionScope:
    values: dict = {"objective": "Add a parser", "acceptance_criteria": ("tests pass",)}
    return ExecutionScope(**values | changes)


def authorized(controller: WorkspaceController, **changes: object) -> Mission:
    mission = controller.propose_mission("Parser", scope(**changes))
    controller.authorize(mission.id, scope_revision=1, reference="ok")
    return controller.store.get_mission(mission.id)


async def until(condition: Callable[[], bool]) -> None:
    while not condition():
        await asyncio.sleep(0.005)


def condition(controller: WorkspaceController) -> Condition:
    return controller.execution_view().situation.condition


def actions(controller: WorkspaceController) -> set[Action]:
    return set(controller.execution_view().situation.actions)


def decide(controller: WorkspaceController, method: str, mission_id: str) -> None:
    mission = controller.store.get_mission(mission_id)
    getattr(controller, method)(
        mission_id,
        scope_revision=mission.scope.revision,
        result_revision=mission.report.result_revision,
        reference="reviewed",
    )


# Opening and isolation


def test_opening_creates_private_state_outside_the_repository(bench: Bench) -> None:
    before = fingerprint(bench.repo)

    async def scenario(controller: WorkspaceController) -> None:
        assert controller.created
        assert controller.store.workspace.repository.root == str(bench.repo.resolve())
        assert controller.directory.is_relative_to(bench.state)
        assert (controller.directory.stat().st_mode & 0o777) == 0o700
        assert ((controller.directory / "workspace.db").stat().st_mode & 0o777) == 0o600
        assert condition(controller) is Condition.IDLE

    run(bench, scenario)
    assert fingerprint(bench.repo) == before


def test_reopening_returns_the_same_workspace_and_sessions(bench: Bench) -> None:
    async def identity(controller: WorkspaceController) -> tuple:
        return (
            controller.store.workspace.id,
            controller.planning_session.id,
            controller.conversation.id,
            controller.created,
        )

    first = run(bench, identity)
    second = run(bench, identity)
    assert first[:3] == second[:3]
    assert (first[3], second[3]) == (True, False)


def test_a_subdirectory_opens_the_same_workspace(bench: Bench) -> None:
    async def scenario() -> None:
        first = await bench.open()
        directory = first.directory
        await first.shutdown()
        second = await WorkspaceController.open(bench.repo / "src", bench.state)
        assert second.directory == directory
        await second.shutdown()

    asyncio.run(scenario())


def test_workspaces_are_isolated(bench: Bench, tmp_path: Path) -> None:
    other = make_repo(tmp_path / "elsewhere" / "repo")  # Same folder name, different path.

    async def scenario() -> None:
        first = await bench.open()
        first.send("private plan")
        await until(lambda: not first.planning_busy)
        first.add_requirement("only here")
        first.propose_mission("Mine", scope())
        second = await WorkspaceController.open(other, bench.state)
        assert second.directory != first.directory
        assert second.store.workspace.id != first.store.workspace.id
        assert (second.messages(), second.records(), second.missions()) == ((), (), ())
        await first.shutdown()
        await second.shutdown()

    asyncio.run(scenario())


def test_one_process_per_workspace(bench: Bench) -> None:
    async def scenario() -> None:
        first = await bench.open()
        with pytest.raises(WorkspaceError, match="already open"):
            await bench.open()
        await first.shutdown()
        await first.shutdown()  # Idempotent.
        await (await bench.open()).shutdown()

    asyncio.run(scenario())


def test_bad_locations_are_refused_without_creating_state(bench: Bench, tmp_path: Path) -> None:
    (tmp_path / "plain").mkdir()

    async def scenario() -> None:
        with pytest.raises(NotARepositoryError):
            await WorkspaceController.open(tmp_path / "plain", bench.state)
        with pytest.raises(WorkspaceError, match="outside the repository"):
            await WorkspaceController.open(bench.repo, bench.repo / ".state")

    asyncio.run(scenario())
    assert not bench.state.exists()
    assert not (bench.repo / ".state").exists()


def test_a_store_for_another_path_is_refused_and_released(bench: Bench, tmp_path: Path) -> None:
    other = make_repo(tmp_path / "other")

    async def scenario() -> None:
        first = await bench.open()
        source = first.directory
        await first.shutdown()
        target = workspace_directory(bench.state, other.resolve())
        source.rename(target)
        for _ in range(2):  # The refusal leaves no lock behind.
            with pytest.raises(WorkspaceError, match="different repository path"):
                await WorkspaceController.open(other, bench.state)

    asyncio.run(scenario())


def test_state_directory_follows_the_xdg_rules() -> None:
    assert default_state_directory({"XDG_STATE_HOME": "/x", "HOME": "/h"}) == Path("/x/karusu")
    for environment in ({"HOME": "/h"}, {"XDG_STATE_HOME": "relative", "HOME": "/h"}):
        assert default_state_directory(environment) == Path("/h/.local/state/karusu")


def test_preferences_survive_and_tolerate_damage(tmp_path: Path) -> None:
    assert load_preferences(tmp_path) == Preferences()
    chosen = Preferences(layout="quad", pane="workspace", mission_id="m", scenario="fails")
    save_preferences(tmp_path, chosen)
    assert load_preferences(tmp_path) == chosen
    assert [p.name for p in tmp_path.iterdir()] == [PREFERENCES]
    for content in ("not json", "[1]", json.dumps({"layout": "wide", "pane": 3, "extra": 1})):
        (tmp_path / PREFERENCES).write_text(content)
        assert load_preferences(tmp_path) == Preferences()


# Planning


def test_planning_records_both_sides_and_continues_the_session(bench: Bench) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        for text in ("first task", "second task"):
            task = controller.send(f"  {text}  ")
            with pytest.raises(ValidationError, match="wait"):
                controller.send("too soon")
            await task
        said = [(m.author, m.content.splitlines()[0]) for m in controller.messages()]
        assert said == [
            (ActorKind.HUMAN, "first task"),
            (ActorKind.AGENT, "Simulated planning reply. No model was called."),
            (ActorKind.HUMAN, "second task"),
            (ActorKind.AGENT, "Simulated planning reply. No model was called."),
        ]
        first, second = bench.provider.requests
        assert first.continue_from is None and second.continue_from.startswith("sim-")
        assert not controller.planning_busy and controller.planning_partial == ""

    run(bench, scenario)


def test_an_empty_message_is_refused(bench: Bench) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        with pytest.raises(ValidationError):
            controller.send("   ")
        assert controller.messages() == ()

    run(bench, scenario)


def test_a_stopped_reply_is_not_recorded(bench: Bench) -> None:
    bench.provider.delay_seconds = 30

    async def scenario(controller: WorkspaceController) -> None:
        task = controller.send("task")
        await until(lambda: bench.provider.requests)
        controller.stop_planning()
        await task
        assert [m.author for m in controller.messages()] == [ActorKind.HUMAN]
        assert controller.store.list_runs()[0].status is RunStatus.CANCELLED
        assert bench.notices == []  # The request's card alone reports it.

    run(bench, scenario)


# The governed workflow


def test_the_simulated_workflow_end_to_end_and_after_restart(bench: Bench) -> None:
    before = fingerprint(bench.repo)

    async def workflow(controller: WorkspaceController) -> str:
        await controller.send("Make the parser ignore blank lines")
        requirement = controller.add_requirement("Blank lines produce no tokens")
        mission = controller.propose_mission(
            "Blank lines", scope(requirement_ids=(requirement.id,))
        )
        assert mission.status is MissionStatus.PROPOSED
        assert actions(controller) == {Action.AUTHORIZE, Action.CANCEL}
        assert condition(controller) is Condition.WAITING
        with pytest.raises(ValidationError):
            controller.run(mission.id)  # Gate 1 has not been passed.
        with pytest.raises(AuthorizationError):
            controller.authorize(mission.id, scope_revision=2, reference="stale")
        controller.authorize(mission.id, scope_revision=1, reference="approved")
        assert condition(controller) is Condition.READY

        await controller.run(mission.id, record_ids=[requirement.id], brief="Keep it small")

        view = controller.execution_view()
        report = view.mission.report
        assert view.mission.status is MissionStatus.REPORTED  # Not accepted.
        assert report.outcome is Outcome.PARTIAL  # A simulation never passes.
        assert report.actor.kind is ActorKind.AGENT
        assert report.result_revision == f"simulated:{view.run.id}"
        assert "no acceptance criterion was checked" in report.summary
        assert view.run.status is RunStatus.COMPLETED and view.run.usage is None
        assert view.situation.condition is Condition.WAITING
        (check,) = [e for e in view.history if e.kind is EventKind.CHECK]
        assert check.attributes["unchanged"] is True
        assert check.attributes["head"] == git(bench.repo, "rev-parse", "HEAD").strip()
        with pytest.raises(AuthorizationError):
            controller.accept(mission.id, scope_revision=1, result_revision="other", reference="x")
        assert actions(controller) == {Action.REJECT, Action.CANCEL}
        with pytest.raises(AuthorizationError, match="cannot be accepted"):
            decide(controller, "accept", mission.id)
        decide(controller, "reject", mission.id)
        assert condition(controller) is Condition.REJECTED
        return mission.id

    mission_id = run(bench, workflow)

    async def after(controller: WorkspaceController) -> None:
        view = controller.execution_view()
        assert view.mission.id == mission_id
        assert view.mission.status is MissionStatus.REJECTED
        assert view.mission.acceptance.actor.kind is ActorKind.HUMAN
        assert view.mission.acceptance.reference == "reviewed"
        assert len(controller.messages()) == 2
        assert len(controller.records()) == 1
        assert [e.kind for e in view.history].count(EventKind.CHECK) == 1
        assert view.stream == ()  # Live provider text is never persisted.

    run(bench, after)
    assert fingerprint(bench.repo) == before


def test_planning_and_execution_share_only_what_is_transferred(bench: Bench) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        await controller.send("SECRET-PLANNING-THOUGHT")
        chosen = controller.add_requirement("chosen requirement")
        controller.add_requirement("UNCHOSEN requirement")
        mission = authorized(controller)
        await controller.run(mission.id, record_ids=[chosen.id], brief="the brief")
        request = bench.provider.requests[-1]
        assert request.kind is SessionKind.EXECUTION
        assert request.instruction == "Add a parser"  # The approved objective, nothing else.
        assert [entry.record_id for entry in request.context] == [chosen.id]
        assert request.briefs == ("the brief",)
        assert request.continue_from is None
        assert "SECRET" not in repr(request) and "UNCHOSEN" not in repr(request)
        sessions = {s.kind: s for s in controller.store.list_sessions()}
        assert sessions[SessionKind.EXECUTION].id != controller.planning_session.id
        assert sessions[SessionKind.EXECUTION].mission_id == mission.id
        assert controller.planning_session.mission_id is None

    run(bench, scenario)


def test_nothing_is_transferred_unless_chosen(bench: Bench) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        controller.add_requirement("stays in planning")
        await controller.run(authorized(controller).id)
        request = bench.provider.requests[-1]
        assert (request.context, request.briefs) == ((), ())

    run(bench, scenario)


def test_rejection_retry_and_the_attempt_budget(bench: Bench) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        mission = authorized(controller, max_attempts=2)
        await controller.run(mission.id)
        decide(controller, "reject", mission.id)
        assert condition(controller) is Condition.REJECTED
        assert actions(controller) == {Action.RETRY, Action.CANCEL}
        with pytest.raises(ValidationError):
            controller.run(mission.id)
        controller.retry(mission.id, scope_revision=1, reference="again")
        await controller.run(mission.id)
        assert controller.execution_view().attempts_used == 2
        decide(controller, "reject", mission.id)
        assert Action.RETRY not in actions(controller)
        with pytest.raises(AuthorizationError):
            controller.retry(mission.id, scope_revision=1, reference="third")

    run(bench, scenario)


def test_a_refused_permission_is_reported_blocked(bench: Bench) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        controller.set_scenario(Scenario.BLOCKED)
        mission = authorized(controller)
        await controller.run(mission.id)
        view = controller.execution_view()
        assert view.mission.report.outcome is Outcome.BLOCKED
        assert "sim.write" in view.mission.report.summary
        assert view.situation.condition is Condition.BLOCKED
        assert actions(controller) == {Action.REJECT, Action.CANCEL}
        assert any(e.summary == "Permission denied: sim.write" for e in view.history)

    run(bench, scenario)
    assert load_preferences(next((bench.state / "workspaces").iterdir())).scenario == "blocked"


def test_a_failed_run_is_an_error_and_exhaustion_blocks(bench: Bench) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        controller.set_scenario(Scenario.FAILS)
        mission = authorized(controller, max_attempts=2)
        await controller.run(mission.id)
        view = controller.execution_view()
        assert (view.run.status, view.mission.status) == (RunStatus.FAILED, MissionStatus.RUNNING)
        assert view.mission.report is None
        assert view.situation.condition is Condition.ERROR
        assert Action.RUN in view.situation.actions
        await controller.run(mission.id)
        assert condition(controller) is Condition.BLOCKED
        assert actions(controller) == {Action.CANCEL}
        with pytest.raises(ValidationError):
            controller.run(mission.id)

    run(bench, scenario)


def test_a_waiting_run_can_be_stopped(bench: Bench) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        controller.set_scenario(Scenario.WAITS)
        mission = authorized(controller)
        task = controller.run(mission.id)
        await until(lambda: len(controller.execution_view().stream) >= 4)
        assert condition(controller) is Condition.RUNNING
        assert actions(controller) == {Action.STOP, Action.CANCEL}
        with pytest.raises(ValidationError, match="in progress"):
            controller.run(mission.id)
        with pytest.raises(ValidationError, match="stop it instead"):
            controller.abandon_run(controller.live.run_id)
        controller.stop_run()
        await task
        view = controller.execution_view()
        assert view.run.status is RunStatus.CANCELLED and view.mission.report is None
        assert (view.live, view.situation.condition) == (False, Condition.READY)

    run(bench, scenario)


def test_other_missions_cannot_start_during_a_run(bench: Bench) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        controller.set_scenario(Scenario.WAITS)
        first, second = authorized(controller), authorized(controller)
        controller.run(first.id)
        controller.select_mission(second.id)
        assert Action.RUN not in actions(controller)
        assert not controller.execution_view().live

    run(bench, scenario)


@pytest.mark.parametrize("ending", ["cancel mission", "retire requirement"])
def test_withdrawn_authority_ends_the_run_without_a_report(bench: Bench, ending: str) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        controller.set_scenario(Scenario.WAITS)
        requirement = controller.add_requirement("needed")
        mission = authorized(controller, requirement_ids=(requirement.id,))
        task = controller.run(mission.id)
        await until(lambda: controller.live and controller.live.run_id)
        if ending == "cancel mission":
            controller.cancel_mission(mission.id, reason="no longer wanted")
            expected = MissionStatus.CANCELLED
        else:
            controller.move_record(requirement.id, RecordStatus.REJECTED)
            expected = MissionStatus.DRAFT
        await task
        after = controller.store.get_mission(mission.id)
        assert (after.status, after.report) == (expected, None)
        assert (after.approval is None) == (expected is MissionStatus.DRAFT)
        assert controller.store.list_runs()[-1].status is RunStatus.REVOKED
        if expected is MissionStatus.DRAFT:
            assert actions(controller) == {Action.SUBMIT, Action.CANCEL}
            controller.submit(mission.id)
            assert condition(controller) is Condition.WAITING

    run(bench, scenario)


def test_a_cancel_reason_is_recorded(bench: Bench) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        mission = authorized(controller)
        controller.cancel_mission(mission.id, reason="superseded by another plan")
        last = controller.execution_view().history[-1]
        assert last.attributes["reason"] == "superseded by another plan"
        assert condition(controller) is Condition.CANCELLED

    run(bench, scenario)


def test_quitting_stops_live_work(bench: Bench) -> None:
    async def scenario() -> None:
        bench.provider.scenario = Scenario.WAITS
        controller = await bench.open()
        controller.set_scenario(Scenario.WAITS)
        mission = authorized(controller)
        task = controller.run(mission.id)
        await until(lambda: controller.live and controller.live.run_id)
        await asyncio.wait_for(controller.shutdown(), 5)
        assert task.done()
        reopened = await bench.open()
        view = reopened.execution_view()
        assert view.run.status is RunStatus.CANCELLED
        assert view.mission.status is MissionStatus.RUNNING
        await reopened.shutdown()

    asyncio.run(scenario())


def test_nothing_is_redrawn_once_shutdown_begins(bench: Bench) -> None:
    async def scenario() -> None:
        controller = await bench.open()
        controller.set_scenario(Scenario.WAITS)
        mission = authorized(controller)
        controller.run(mission.id)
        await until(lambda: controller.live and controller.live.run_id)
        redraws: list[bool] = []
        controller.subscribe(lambda: redraws.append(controller.closed))
        await controller.shutdown()
        await asyncio.sleep(0.05)
        assert redraws == []

    asyncio.run(asyncio.wait_for(scenario(), 20))


def test_an_unfinished_run_waits_for_a_person(bench: Bench) -> None:
    async def crash(controller: WorkspaceController) -> str:
        mission = authorized(controller)
        session = controller._execution_session(mission.id)
        return controller.store.begin_run(session.id, "simulated", mission.approval.actor).id

    run_id = run(bench, crash)  # Leaves the run open, as a crash would.

    async def recover(controller: WorkspaceController) -> None:
        view = controller.execution_view()
        assert view.run.status is RunStatus.RUNNING and not view.live
        assert view.situation.condition is Condition.ERROR
        assert actions(controller) == {Action.ABANDON, Action.CANCEL}
        with pytest.raises(ValidationError):
            controller.run(view.mission.id)
        controller.abandon_run(run_id)
        assert condition(controller) is Condition.ERROR
        await controller.run(view.mission.id)
        assert condition(controller) is Condition.WAITING

    run(bench, recover)


def test_an_unfinished_reply_can_be_abandoned(bench: Bench) -> None:
    async def crash(controller: WorkspaceController) -> None:
        controller.store.begin_run(controller.planning_session.id, "simulated", HUMAN)

    run(bench, crash)

    async def recover(controller: WorkspaceController) -> None:
        stale = controller.unfinished_planning_run()
        assert stale is not None
        with pytest.raises(ValidationError, match="abandon"):
            controller.send("blocked until then")
        assert controller.messages() == ()
        controller.abandon_run(stale.id)
        assert controller.unfinished_planning_run() is None
        await controller.send("again")
        assert len(controller.messages()) == 2

    run(bench, recover)


def test_a_repository_change_during_a_run_is_recorded(bench: Bench) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        mission = authorized(controller)
        task = controller.run(mission.id)
        await until(lambda: controller.live and controller.live.run_id)
        (bench.repo / "made-elsewhere.txt").write_text("someone else")
        await task
        (check,) = [e for e in controller.execution_view().history if e.kind is EventKind.CHECK]
        assert check.attributes["unchanged"] is False
        assert "differed" in check.summary

    bench.provider.delay_seconds = 0.05
    run(bench, scenario)


def test_a_scope_with_permissions_runs_only_in_simulation(bench: Bench) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        mission = authorized(controller, permissions=(Permission.WRITE_FILES,))
        await controller.run(mission.id)
        assert bench.provider.requests[-1].permissions == {Permission.WRITE_FILES}
        assert controller.execution_view().mission.report.outcome is Outcome.PARTIAL

    before = fingerprint(bench.repo)
    run(bench, scenario)
    assert fingerprint(bench.repo) == before


# Documents


def test_documents_are_referenced_and_changes_noticed(bench: Bench) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        document = controller.add_document("README.md")
        with pytest.raises(ValidationError, match="already referenced"):
            controller.add_document("README.md")
        assert controller.documents() == ((document, True),)
        assert document in controller.transferable()
        (bench.repo / "README.md").write_text("# Changed\n")
        assert controller.documents() == ((document, False),)
        assert document not in controller.transferable()
        with pytest.raises(ValidationError):
            controller.add_document("src/app.py")

    run(bench, scenario)


def test_a_refresh_failure_keeps_the_last_snapshot(bench: Bench) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        files = controller.repository.files
        os.rename(bench.repo / ".git", bench.repo.parent / "moved.git")
        await controller.refresh_repository()
        assert controller.repository.files == files and controller.repository_problem
        os.rename(bench.repo.parent / "moved.git", bench.repo / ".git")
        await controller.refresh_repository()
        assert controller.repository_problem == ""

    run(bench, scenario)


# Providers


def test_discovery_never_runs_the_vendor_tool(bench: Bench, tmp_path: Path) -> None:
    marker = tmp_path / "ran"
    bin_directory = tmp_path / "bin"
    bin_directory.mkdir()
    for name in ("claude", "codex"):
        tool = bin_directory / name
        tool.write_text(f"#!/bin/sh\necho ran > '{marker}'\n")
        tool.chmod(0o755)

    async def scenario(controller: WorkspaceController) -> None:
        statuses: tuple[ProviderStatus, ...] = (await controller.provider.status(),)
        simulated, claude_report, codex_report = provider_reports(statuses, str(bin_directory))
        assert (simulated.label, simulated.usable) == ("Simulated provider", True)
        for vendor in (claude_report, codex_report):
            assert (vendor.installed, vendor.usable, vendor.capabilities) == (True, False, ())
            assert "not run" in vendor.readiness and "disabled" in vendor.readiness
        absent_reports = provider_reports(statuses, str(tmp_path))[1:]
        assert all(not r.installed and "Not found" in r.readiness for r in absent_reports)
        await controller.refresh_environment()
        assert controller.environment and len(controller.providers) == 3

    run(bench, scenario)
    assert not marker.exists()


def test_the_only_dispatchable_provider_is_the_simulation(bench: Bench) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        statuses = await controller._dispatcher.discover()
        assert [status.provider for status in statuses] == ["simulated"]
        assert not any(
            s.provider.provider != "simulated"
            for s in controller.store.list_sessions(status=SessionStatus.OPEN)
        )

    run(bench, scenario)
