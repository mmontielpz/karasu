"""The interactive workspace, driven headlessly through the keyboard."""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from gitrepo import fingerprint, make_repo
from test_app import Recorder, scope
from textual.pilot import Pilot
from textual.widgets import Input, OptionList, SelectionList, TextArea, Tree

from karusu.app import PANES, Scenario, WorkspaceController
from karusu.app.controller import HUMAN
from karusu.design import MascotState
from karusu.domain import ExecutionScope, MissionStatus, RecordStatus, RunStatus, ValidationError
from karusu.ui.dialogs import GateDialog, ProposalDialog, RunDialog, TextDialog
from karusu.ui.mascot import MascotView
from karusu.ui.workspace_app import WorkspaceApp, effective_layout

pytestmark = pytest.mark.slow

WIDE = (150, 44)


@pytest.fixture(autouse=True)
def terminal(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.setenv("COLORTERM", "truecolor")


class Session:
    """One running application with the helpers a person's actions need."""

    def __init__(self, app: WorkspaceApp, pilot: Pilot) -> None:
        self.app, self.pilot = app, pilot
        self.controller = app.controller

    async def press(self, *keys: str) -> None:
        for key in keys:
            await self.pilot.press(key)
        await self.idle()

    async def idle(self) -> None:
        """Let queued redraws happen. `pause` alone guesses from CPU use, which load misleads."""
        await self.pilot.pause()
        while self.app._pending:
            await asyncio.sleep(0.005)
        await self.pilot.pause()

    def screen_text(self) -> str:
        widgets = self.app.screen.query("Static")
        return " ".join(getattr(widget.render(), "plain", "") for widget in widgets)

    async def type(self, text: str) -> None:
        await self.press(*("space" if char == " " else char for char in text))

    async def settle(self) -> None:
        while self.controller.planning_busy or self.controller.execution_busy:
            await asyncio.sleep(0.01)
        await self.idle()

    async def until(self, condition: Callable[[], object]) -> None:
        """Wait for something shown or done. The scenario's own time limit bounds the wait."""
        while not condition():
            await asyncio.sleep(0.01)
        await self.idle()

    def pane(self, name: str):
        return self.app.panes[name]

    def find(self, selector: str):
        return self.app.screen.query_one(selector)

    def text(self, selector: str, pane: str = "execution") -> str:
        rendered = self.pane(pane).query_one(selector).render()
        return getattr(rendered, "plain", str(rendered))

    def visible(self) -> list[str]:
        return [name for name, pane in self.app.panes.items() if pane.display]

    def focused_pane(self) -> str | None:
        focused = self.app.screen.focused
        return next(
            (n for n, p in self.app.panes.items() if focused and p in focused.ancestors_with_self),
            None,
        )

    def offered(self) -> set[str]:
        """Keys the footer currently offers."""
        return {key for key, active in self.app.screen.active_bindings.items() if active.enabled}

    async def focus(self, selector: str) -> None:
        self.find(selector).focus()
        await self.pilot.pause()

    async def confirm(self) -> None:
        """Move from the focused Cancel button to the confirm button, by keyboard."""
        assert self.app.screen.focused.id == "cancel"
        await self.press("tab")
        assert self.app.screen.focused.id == "confirm"
        await self.press("enter")

    @property
    def mission(self):
        return self.controller.selected_mission()


class Studio:
    def __init__(self, tmp_path: Path, files: dict[str, str] | None = None) -> None:
        self.repo = make_repo(tmp_path / "repo", files)
        self.state = tmp_path / "state"
        self.provider = Recorder()

    def run(
        self,
        scenario: Callable[[Session], Awaitable],
        size: tuple[int, int] = WIDE,
        prepare: Callable[[WorkspaceController], object] | None = None,
    ) -> Any:
        async def wrapped() -> Any:
            controller = await WorkspaceController.open(
                self.repo, self.state, provider=self.provider
            )
            if prepare:
                prepare(controller)
            app = WorkspaceApp(controller)
            try:
                async with app.run_test(size=size) as pilot:
                    await pilot.pause()
                    await pilot.app.workers.wait_for_complete()
                    await pilot.pause()
                    return await scenario(Session(app, pilot))
            finally:
                await controller.shutdown()

        return asyncio.run(asyncio.wait_for(wrapped(), 60))


@pytest.fixture
def studio(tmp_path: Path) -> Studio:
    return Studio(tmp_path)


def authorized(controller: WorkspaceController, **changes: object) -> None:
    mission = controller.propose_mission("Parser", scope(**changes))
    controller.authorize(mission.id, scope_revision=1, reference="ok")


# Startup and layouts


def test_startup_is_dual_with_planning_ready(studio: Studio) -> None:
    async def scenario(session: Session) -> None:
        assert session.visible() == ["execution", "planning"]
        assert session.app.screen.focused.id == "message"
        header = session.app.screen.query_one("#header").render().plain
        assert header.startswith("< KARUSU >  SIMULATED  Dual")
        assert "repo · main" in header
        assert session.app.theme == "obsidian-rose"
        left, right = session.pane("execution").region, session.pane("planning").region
        assert left.right <= right.x and left.y == right.y

    studio.run(scenario)


@pytest.mark.parametrize(
    ("requested", "pane", "size", "layout", "shown"),
    [
        ("quad", "planning", (100, 32), "quad", PANES),
        ("quad", "planning", (99, 44), "dual", ("execution", "planning")),
        ("quad", "planning", (150, 31), "dual", ("execution", "planning")),
        ("quad", "workspace", (99, 31), "focus", ("workspace",)),
        ("dual", "planning", (90, 20), "dual", ("execution", "planning")),
        ("dual", "planning", (89, 40), "focus", ("planning",)),
        ("dual", "environment", (200, 60), "focus", ("environment",)),
        ("focus", "execution", (200, 60), "focus", ("execution",)),
    ],
)
def test_layouts_that_do_not_fit_show_fewer_panes(
    requested: str, pane: str, size: tuple, layout: str, shown: tuple
) -> None:
    assert effective_layout(requested, pane, *size) == (layout, shown)


def test_layout_keys(studio: Studio) -> None:
    async def scenario(session: Session) -> None:
        await session.press("f3")
        assert session.visible() == list(PANES)
        regions = {name: session.pane(name).region for name in PANES}
        assert regions["execution"].x == regions["workspace"].x < regions["planning"].x
        assert regions["execution"].y == regions["planning"].y < regions["workspace"].y
        await session.press("f7")
        assert session.visible() == list(PANES) and session.focused_pane() == "workspace"
        await session.press("f4")
        assert session.visible() == ["workspace"]
        assert session.pane("workspace").region.width == WIDE[0]
        await session.press("f8")
        assert session.visible() == ["environment"]
        await session.press("f4")
        assert session.visible() == list(PANES)  # Back to where focus was entered from.
        await session.press("f2")
        assert session.visible() == ["execution", "planning"]
        assert session.focused_pane() == "planning"
        await session.press("f7")  # Reachable from Dual by its shortcut.
        assert session.visible() == ["workspace"]
        await session.press("f5")
        assert session.visible() == ["execution", "planning"]
        assert session.focused_pane() == "execution"

    studio.run(scenario)


def test_layout_and_pane_persist_across_restart(studio: Studio) -> None:
    async def choose(session: Session) -> None:
        await session.press("f3", "f8")

    async def check(session: Session) -> None:
        assert session.controller.preferences.layout == "quad"
        assert session.visible() == list(PANES)
        assert session.focused_pane() == "environment"

    studio.run(choose)
    studio.run(check)


def test_resizing_never_hides_everything_or_clips_a_pane(studio: Studio) -> None:
    async def scenario(session: Session) -> None:
        await session.press("f3")
        for size, count in (((99, 44), 2), ((80, 24), 1), ((40, 14), 1), ((150, 44), 4)):
            await session.pilot.resize_terminal(*size)
            await session.pilot.pause()
            await session.pilot.pause()
            assert len(session.visible()) == count, size
            assert session.focused_pane() in session.visible()
            for name in session.visible():
                region = session.pane(name).region
                assert region.right <= size[0] and region.bottom <= size[1]
                assert region.width >= 36 and region.height >= 10
        assert session.controller.preferences.layout == "quad"

    studio.run(scenario)


def test_switching_layouts_keeps_all_state(studio: Studio) -> None:
    async def scenario(session: Session) -> None:
        await session.type("an unsent thought")
        authorized(session.controller)
        await session.press("f6")
        before = {
            "widgets": [id(p) for p in session.app.panes.values()],
            "input": session.find("#message"),
            "cursor": session.find("#message").cursor_location,
            "mission": session.mission.id,
            "session": session.controller.planning_session.id,
            "messages": session.controller.messages(),
        }
        for key in ("f3", "f4", "f7", "f8", "f2", "f5", "f4", "f4", "f6"):
            await session.press(key)
        await session.pilot.resize_terminal(70, 24)
        await session.pilot.resize_terminal(*WIDE)
        await session.pilot.pause()
        assert session.find("#message") is before["input"]
        assert before["input"].text == "an unsent thought"
        assert before["input"].cursor_location == before["cursor"]
        assert [id(p) for p in session.app.panes.values()] == before["widgets"]
        assert session.mission.id == before["mission"]
        assert session.controller.planning_session.id == before["session"]
        assert session.controller.messages() == before["messages"]

    studio.run(scenario)


def test_a_run_continues_across_layout_changes(studio: Studio) -> None:
    async def scenario(session: Session) -> None:
        session.controller.set_scenario(Scenario.WAITS)
        await session.press("f5", "r")
        await session.confirm()
        await session.until(lambda: session.controller.live and session.controller.live.run_id)
        run_id = session.controller.live.run_id
        await session.press("f3", "f7", "f4", "f2", "f5")
        assert session.controller.live.run_id == run_id
        assert "RUNNING" in session.text("#situation")
        await session.press("x")
        await session.settle()

    studio.run(scenario, prepare=authorized)


def test_focus_stays_in_visible_panes(studio: Studio) -> None:
    async def scenario(session: Session) -> None:
        for key, name in zip(("f5", "f6", "f7", "f8"), PANES, strict=True):
            await session.press(key)
            assert session.focused_pane() == name
        await session.press("f2")
        seen = set()
        for _ in range(16):
            await session.press("tab")
            seen.add(session.focused_pane())
        assert seen <= {"execution", "planning"} and seen
        await session.press("shift+tab")
        assert session.focused_pane() in ("execution", "planning")

    studio.run(scenario)


# The workflow


def test_the_whole_workflow_by_keyboard_and_after_restart(studio: Studio) -> None:
    before = fingerprint(studio.repo)

    async def scenario(session: Session) -> None:
        await session.type("Ignore blank lines")
        await session.press("ctrl+s")
        await session.settle()
        assert session.find("#message").text == ""
        assert len(session.pane("planning").query(".message")) == 3  # Two, and the idle partial.

        await session.press("ctrl+n")
        assert isinstance(session.app.screen, ProposalDialog)
        assert session.find("#title").value == "Ignore blank lines"
        assert session.find("#objective").text == "Ignore blank lines"
        assert session.app.screen.focused.id == "title"
        await session.press("ctrl+s")  # No criteria yet.
        assert "acceptance criterion" in session.find("#dialog-error").render().plain
        await session.press("tab", "tab")
        assert session.app.screen.focused.id == "criteria"
        await session.type("blank lines give no tokens")
        await session.press("ctrl+s")
        assert session.mission.status is MissionStatus.PROPOSED

        await session.press("f5")
        assert "WAITING" in session.text("#situation")
        assert {"a", "k"} <= session.offered() and not {"r", "y", "n"} & session.offered()
        await session.press("r", "y")
        assert len(session.app.screen_stack) == 1

        await session.press("a")
        assert isinstance(session.app.screen, GateDialog)
        await session.press("enter")  # Cancel has the focus.
        assert session.mission.status is MissionStatus.PROPOSED
        await session.press("a", "ctrl+s")  # A shortcut cannot pass a gate.
        assert isinstance(session.app.screen, GateDialog)
        await session.press("escape", "a")
        await session.confirm()
        assert session.mission.status is MissionStatus.AUTHORIZED
        assert "READY" in session.text("#situation")

        await session.press("r")
        assert isinstance(session.app.screen, RunDialog)
        await session.confirm()
        await session.settle()
        assert session.mission.status is MissionStatus.REPORTED
        result = session.text("#result")
        assert "PARTIAL (technical result, not acceptance)" in result
        assert "Usage: not reported" in result and "evt_" in result
        assert "SIMULATED" in session.text("#situation")
        raven = session.pane("execution").query_one(MascotView).presence
        assert raven.state is MascotState.WAITING

        assert "cannot be accepted" in session.text("#situation")
        assert "n" in session.offered() and "y" not in session.offered()
        await session.press("y")  # A simulated result is partial, so there is no gate.
        assert len(session.app.screen_stack) == 1
        await session.press("n", "enter")  # Cancel has the focus.
        assert session.mission.status is MissionStatus.REPORTED
        await session.press("n")
        await session.confirm()
        assert session.mission.status is MissionStatus.REJECTED
        assert "REJECTED" in session.text("#situation")
        assert not {"a", "r", "x", "y", "n"} & session.offered()
        await session.press("ctrl+q")

    async def restarted(session: Session) -> None:
        assert session.mission.status is MissionStatus.REJECTED
        assert len(session.pane("planning").query(".message.human")) == 1
        activity = session.text("#activity")
        assert "Mission moved from reported to rejected" in activity
        assert "not saved" not in activity

    studio.run(scenario)
    studio.run(restarted)
    assert fingerprint(studio.repo) == before


def test_reject_retry_and_cancel_by_keyboard(studio: Studio) -> None:
    async def scenario(session: Session) -> None:
        await session.press("f5", "r")
        await session.confirm()
        await session.settle()
        await session.press("n")
        await session.confirm()
        assert session.mission.status is MissionStatus.REJECTED
        await session.press("t")
        await session.confirm()
        assert session.mission.status is MissionStatus.AUTHORIZED
        await session.press("k")
        session.find("#note").value = "  "
        await session.confirm()
        assert "reference" in session.find("#dialog-error").render().plain
        session.find("#note").value = "not needed"
        await session.focus("#cancel")
        await session.confirm()
        assert session.mission.status is MissionStatus.CANCELLED
        assert session.controller.execution_view().history[-1].attributes["reason"] == "not needed"

    studio.run(scenario, prepare=authorized)


@pytest.mark.parametrize(
    ("outcome", "condition", "raven"),
    [
        (Scenario.SUCCEEDS, "? WAITING", MascotState.WAITING),
        (Scenario.BLOCKED, "■ BLOCKED", MascotState.WAITING),
        (Scenario.FAILS, "! ERROR", MascotState.ERROR),
    ],
)
def test_waiting_blocked_and_error_are_distinct(
    studio: Studio, outcome: Scenario, condition: str, raven: MascotState
) -> None:
    async def scenario(session: Session) -> None:
        session.controller.set_scenario(outcome)
        await session.press("f5", "r")
        await session.confirm()
        await session.settle()
        assert session.text("#situation").startswith(condition)
        presence = session.pane("execution").query_one(MascotView).presence
        assert presence.state is raven
        assert ("Blocked" in presence.caption) == (outcome is Scenario.BLOCKED)

    studio.run(scenario, prepare=authorized)


def test_the_raven_and_stream_follow_a_live_run(studio: Studio, monkeypatch) -> None:
    seen: list[MascotState] = []
    real = MascotView.show

    def record(view: MascotView, presence) -> None:
        if not seen or seen[-1] is not presence.state:
            seen.append(presence.state)
        real(view, presence)

    monkeypatch.setattr(MascotView, "show", record)
    studio.provider.delay_seconds = 0.08

    async def scenario(session: Session) -> None:
        session.controller.set_scenario(Scenario.WAITS)
        await session.press("f5")
        seen.clear()
        await session.press("r")
        await session.confirm()
        await session.until(lambda: "Stop the run" in session.text("#activity"))
        assert "Tool used: sim.read" in session.text("#activity")
        assert "#1" not in session.text("#activity")  # Only provider text is quoted.
        assert "x" in session.offered() and "r" not in session.offered()
        await session.press("x")
        await session.settle()
        run = session.controller.execution_view().run
        assert run.status is RunStatus.CANCELLED
        presence = session.pane("execution").query_one(MascotView).presence
        assert presence.caption == "Run cancelled"

    studio.run(scenario, prepare=authorized)
    assert MascotState.THINKING in seen and MascotState.WORKING in seen
    assert seen[-1] is MascotState.IDLE
    assert not {MascotState.COMPLETED, MascotState.ERROR} & set(seen)


def test_quitting_during_a_run_stops_it(studio: Studio) -> None:
    async def scenario(session: Session) -> None:
        session.controller.set_scenario(Scenario.WAITS)
        await session.press("f5", "r")
        await session.confirm()
        await session.until(lambda: session.controller.live and session.controller.live.run_id)
        await session.press("ctrl+q")

    async def reopened(session: Session) -> None:
        assert session.controller.execution_view().run.status is RunStatus.CANCELLED

    studio.run(scenario, prepare=authorized)
    studio.run(reopened)


def test_an_unfinished_run_is_shown_and_abandoned(studio: Studio) -> None:
    def crash(controller: WorkspaceController) -> None:
        authorized(controller)
        session = controller._execution_session(controller.selected_mission().id)
        controller.store.begin_run(session.id, "simulated", HUMAN)

    async def scenario(session: Session) -> None:
        await session.press("f5")
        assert session.text("#situation").startswith("! ERROR")
        raven = session.pane("execution").query_one(MascotView).presence
        assert raven.state is MascotState.ERROR
        await session.press("b")
        assert not session.app.screen.query(Input)  # Nothing is recorded but the act.
        await session.confirm()
        assert session.controller.execution_view().run.status is RunStatus.INTERRUPTED

    studio.run(scenario, prepare=crash)


def test_missions_are_chosen_from_the_list(studio: Studio) -> None:
    def two(controller: WorkspaceController) -> None:
        controller.propose_mission("First", scope())
        controller.propose_mission("Second [bold]", scope(objective="Other"))

    async def scenario(session: Session) -> None:
        await session.press("f5")
        assert session.mission.title == "Second [bold]"
        options = session.pane("execution").query_one(OptionList)
        assert str(options.get_option_at_index(1).prompt) == "[proposed] Second [bold]"
        await session.press("up")
        assert session.mission.title == "First"
        assert "Add a parser" in session.text("#scope")
        await session.press("a")
        await session.confirm()  # The list is rebuilt; the selection must hold.
        assert session.mission.title == "First"
        assert session.mission.status is MissionStatus.AUTHORIZED
        assert options.highlighted == 0

    studio.run(scenario, prepare=two)


# Planning context


def test_records_are_added_accepted_and_transferred(studio: Studio) -> None:
    async def scenario(session: Session) -> None:
        await session.type("Keep the API stable")
        await session.press("ctrl+r")
        assert session.app.screen.focused.id == "statement"
        await session.press("ctrl+s")
        (record,) = session.controller.records()
        assert (record.statement, record.status) == ("Keep the API stable", RecordStatus.PROPOSED)
        context = session.pane("planning").query_one("#context")
        assert "1 requirement(s)" in context.title
        context.collapsed = False
        await session.pilot.pause()
        session.pane("planning").query_one("#records").focus()
        await session.press("down", "enter")
        session.find("#accepted").focus()
        await session.press("enter")
        assert session.controller.records()[0].status is RecordStatus.ACCEPTED

        authorized(session.controller)
        await session.press("f5", "r")
        items = session.app.screen.query_one(SelectionList)
        assert items.selected == []  # Nothing is shared unless chosen.
        await session.focus("#items")
        await session.press("space")
        assert items.selected == [record.id]
        await session.focus("#cancel")
        await session.confirm()
        await session.settle()
        request = studio.provider.requests[-1]
        assert [entry.record_id for entry in request.context] == [record.id]

    studio.run(scenario)


def test_planning_actions_follow_the_reply(studio: Studio) -> None:
    studio.provider.delay_seconds = 30

    async def scenario(session: Session) -> None:
        await session.type("slow")
        await session.press("ctrl+s")
        await session.until(lambda: studio.provider.requests)
        assert "ctrl+t" in session.offered() and "ctrl+s" not in session.offered()
        assert "Esc cancels" in session.text("#planning-status", "planning")
        await session.type("next")
        await session.press("ctrl+s")
        assert session.find("#message").text == "next"  # Kept, not lost.
        await session.press("ctrl+t")
        await session.settle()
        assert "ctrl+s" in session.offered()

    studio.run(scenario)


def test_text_from_outside_is_drawn_literally(studio: Studio) -> None:
    def hostile(controller: WorkspaceController) -> None:
        controller.store.add_message(
            controller._message(HUMAN.kind, "[bold red]x[/] \x1b]0;owned\x07 end")
        )
        controller.add_requirement("[@click=app.quit]press[/]")
        controller.propose_mission("[link=x]t\x1b[2J", scope(objective="o\x9b31m"))

    async def scenario(session: Session) -> None:
        bubble = session.pane("planning").query_one(".message.human").render().plain
        assert "[bold red]x[/] ]0;owned end" in bubble
        records = session.pane("planning").query_one("#records", OptionList)
        assert "[@click=app.quit]press[/]" in str(records.get_option_at_index(0).prompt)
        for selector in ("#situation", "#scope", "#activity"):
            assert "\x1b" not in session.text(selector) and "\x9b" not in session.text(selector)
        await session.press("f5", "a")
        await session.until(lambda: "Scope revision 1" in session.screen_text())
        shown = session.screen_text()
        assert "\x1b" not in shown and "\x9b" not in shown

    studio.run(scenario, prepare=hostile)


# Workspace, environment and help


def test_the_workspace_pane_browses_without_writing(tmp_path: Path) -> None:
    studio = Studio(
        tmp_path,
        {"[bold]notes.md": "# Notes\n\x1b[2Jtext [b]\n", "src/app.py": "x = 1\n"},
    )
    before = fingerprint(studio.repo)

    async def scenario(session: Session) -> None:
        await session.press("f7")
        tree = session.pane("workspace").query_one(Tree)
        assert [str(node.label) for node in tree.root.children] == ["src", "[bold]notes.md"]
        assert "main" in session.text("#identity", "workspace")
        await session.press("down", "down")
        await session.until(lambda: "m" in session.offered())
        await session.press("enter")
        await session.until(lambda: "# Notes\n[2Jtext [b]" in session.screen_text())
        assert isinstance(session.app.screen, TextDialog)
        await session.press("escape")
        await session.until(lambda: session.focused_pane() == "workspace")
        await session.press("m")
        await session.until(lambda: "✓ current" in session.text("#documents", "workspace"))
        assert [d.path for d, _ in session.controller.documents()] == ["[bold]notes.md"]
        await session.press("up", "enter")  # Open the folder.
        await session.press("down")
        await session.until(lambda: "m" not in session.offered())  # Not a Markdown file.
        (studio.repo / "added.txt").write_text("new")
        await session.press("u")
        await session.until(
            lambda: "1 changed or untracked" in session.text("#identity", "workspace")
        )
        (studio.repo / "added.txt").unlink()

    studio.run(scenario)
    assert fingerprint(studio.repo).keys() == before.keys()


def test_the_environment_pane_reports_and_offers_no_shell(studio: Studio) -> None:
    async def scenario(session: Session) -> None:
        await session.press("f8")
        diagnostics = session.text("#diagnostics", "environment")
        assert "✓ Python:" in diagnostics and "✓ Git: git version" in diagnostics
        assert "Simulated provider: usable here" in diagnostics
        assert "Claude Code: not usable here" in diagnostics
        assert "Live dispatch is disabled" in diagnostics
        assert "Not available" in session.text("#terminal", "environment")
        pane = session.pane("environment")
        assert not pane.query(Input) and not pane.query(TextArea)

    studio.run(scenario)


def test_help_and_dialogs_hold_the_keyboard(studio: Studio) -> None:
    async def scenario(session: Session) -> None:
        await session.press("f1")
        assert isinstance(session.app.screen, TextDialog)
        await session.press("f3", "f1")  # Layout keys wait for the dialog.
        assert len(session.app.screen_stack) == 2
        assert session.controller.preferences.layout == "dual"
        await session.press("escape")
        assert len(session.app.screen_stack) == 1

    studio.run(scenario)


def test_changes_arrive_while_a_dialog_is_open(studio: Studio) -> None:
    studio.provider.delay_seconds = 0.03

    async def scenario(session: Session) -> None:
        await session.type("hello")
        await session.press("ctrl+s", "f1")
        await session.settle()
        await session.press("escape")
        assert len(session.pane("planning").query(".message.agent")) == 2

    studio.run(scenario)


@pytest.mark.parametrize("size", [(80, 24), (44, 16)])
def test_small_terminals_start_and_work(studio: Studio, size: tuple[int, int]) -> None:
    async def scenario(session: Session) -> None:
        assert len(session.visible()) == 1
        await session.press("f5", "r")
        await session.confirm()
        await session.settle()
        assert session.mission.status is MissionStatus.REPORTED
        assert session.text("#situation").startswith("? WAITING")
        for key in ("f6", "f7", "f8"):
            await session.press(key)
            assert len(session.visible()) == 1

    studio.run(scenario, size=size, prepare=authorized)


def test_the_command_palette_offers_only_workspace_commands(studio: Studio) -> None:
    async def scenario(session: Session) -> None:
        commands = {c.title: c for c in session.app.get_system_commands(session.app.screen)}
        assert set(commands) == {
            "Dual layout",
            "Quad layout",
            "Focus",
            "Go to Execution",
            "Go to Planning",
            "Go to Workspace",
            "Go to Environment",
            "Help",
            "Quit",
        }
        commands["Quad layout"].callback()
        commands["Go to Workspace"].callback()
        await session.pilot.pause()
        assert session.visible() == list(PANES) and session.focused_pane() == "workspace"

    studio.run(scenario)


def test_an_unfinished_reply_is_shown_and_abandoned(studio: Studio) -> None:
    def crash(controller: WorkspaceController) -> None:
        controller.store.begin_run(controller.planning_session.id, "simulated", HUMAN)

    async def scenario(session: Session) -> None:
        assert "Unfinished request" in session.text("#planning-status", "planning")
        await session.type("hi")
        await session.press("ctrl+s")
        assert session.find("#message").text == "hi" and session.controller.messages() == ()
        await session.press("ctrl+t")
        assert session.controller.unfinished_planning_run() is None
        await session.press("ctrl+s")
        await session.settle()
        assert len(session.controller.messages()) == 2

    studio.run(scenario, prepare=crash)


def test_a_gate_decides_only_what_it_showed(studio: Studio) -> None:
    """The scope changes while the authorization dialog is open."""

    def proposed(controller: WorkspaceController) -> None:
        controller.propose_mission("Parser", scope())

    async def scenario(session: Session) -> None:
        await session.press("f5", "a")
        await session.until(lambda: "Scope revision 1" in session.screen_text())
        assert "Add a parser" in session.screen_text()
        mission_id = session.mission.id
        store = session.controller.store
        store.revise_mission(mission_id, scope(objective="Something much larger"), HUMAN)
        store.submit_mission(mission_id, HUMAN)
        await session.confirm()
        assert session.mission.scope.revision == 2
        assert session.mission.status is MissionStatus.PROPOSED
        assert session.mission.approval is None

    studio.run(scenario, prepare=proposed)


def test_an_action_that_is_no_longer_possible_opens_nothing(studio: Studio) -> None:
    async def scenario(session: Session) -> None:
        pane = session.pane("execution")
        for name in ("accept", "reject", "authorize", "retry", "abandon", "stop", "submit"):
            getattr(pane, f"action_{name}")()  # As a stale key press would.
            await session.idle()
        assert len(session.app.screen_stack) == 1
        assert session.mission.status is MissionStatus.AUTHORIZED

    studio.run(scenario, prepare=authorized)


def test_a_refused_message_stays_in_the_box(
    studio: Studio, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(text: str) -> None:
        raise ValidationError("not accepted")

    async def scenario(session: Session) -> None:
        monkeypatch.setattr(session.controller, "send", refuse)
        await session.type("precious words")
        await session.press("ctrl+s")
        assert session.find("#message").text == "precious words"

    studio.run(scenario)


def test_the_authorization_gate_shows_every_verification_field(studio: Studio) -> None:
    def prepare(controller) -> None:
        controller.propose_mission(
            "Verified",
            ExecutionScope(
                objective="Change the app",
                acceptance_criteria=("passes",),
                allowed_paths=("src",),
                protected_paths=("PROTECTED-MARK",),
                allowed_sensitive_paths=("SENSITIVE-MARK",),
                ignorable_paths=("IGNORABLE-MARK",),
                check_command=("/usr/bin/CHECK-MARK", "[bold]arg", "two\nlines"),
                check_program_sha256="a" * 64,
            ),
        )

    async def scenario(session: Session) -> None:
        await session.press("f5", "a")
        assert isinstance(session.app.screen, GateDialog)
        shown = session.app.screen.text
        for expected in (
            'Restriction: protected paths (any change blocks)\n  "PROTECTED-MARK"',
            'Permission: sensitive files that MAY change\n  "SENSITIVE-MARK"',
            'Permission: ignored files that MAY appear\n  "IGNORABLE-MARK"',
            '"/usr/bin/CHECK-MARK"\n  "[bold]arg"\n  "two\\nlines"',
            "a" * 64,
        ):
            assert expected in shown
        await session.press("escape")
        assert session.mission.status is MissionStatus.PROPOSED

    studio.run(scenario, prepare=prepare)
