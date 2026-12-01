"""Keyboard use, the conversation timeline and the activity pane, with offline doubles."""

import asyncio
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any

import pytest
from cli_double import init, result
from test_live_planning import Bench, bounded
from textual.widgets import Checkbox, Collapsible, Static

from karusu.app import WorkspaceController
from karusu.domain import RunStatus, ValidationError
from karusu.ui.dialogs import ReviewDialog
from karusu.ui.timeline import Composer, RequestCard, split_plan
from karusu.ui.workspace_app import WorkspaceApp

pytestmark = pytest.mark.slow

SIZES = [(80, 24), (150, 44)]
FULL = (
    '{"summary": "A small parser.", "steps": ["Read input", "Parse it"], '
    '"risks": ["Ambiguity"], "constraints": ["No new dependency"], '
    '"acceptance_criteria": ["Tests pass"]}'
)


@pytest.fixture
def bench(tmp_path: Path) -> Bench:
    return Bench(tmp_path)


class Screen:
    """A running workspace driven only by keys."""

    def __init__(self, app: WorkspaceApp, pilot: Any, controller: WorkspaceController) -> None:
        self.app, self.pilot, self.controller = app, pilot, controller

    async def press(self, *keys: str) -> None:
        for key in keys:
            await self.pilot.press(key)
            await self.pilot.pause()

    async def until(self, condition: Callable[[], object]) -> None:
        for _ in range(500):
            if condition():
                return
            await self.pilot.pause(0.01)
        raise AssertionError("the condition never held")

    @property
    def box(self) -> Composer:
        return self.app.panes["planning"].query_one(Composer)

    @property
    def cards(self) -> list[RequestCard]:
        return list(self.app.panes["planning"].query(RequestCard))

    def text(self, selector: str, pane: str = "planning") -> str:
        return str(self.app.panes[pane].query_one(selector, Static).render())

    def card_text(self, card: RequestCard) -> str:
        return "\n".join(str(widget.render()) for widget in card.query(Static))

    async def say(self, text: str) -> None:
        self.box.load_text(text)
        self.box.focus()
        await self.press("enter")

    async def live(self) -> None:
        await self.press("ctrl+o")
        await self.controller._checking
        await self.pilot.pause()

    async def ask_live(self, text: str) -> None:
        await self.say(text)
        await self.until(lambda: isinstance(self.app.screen, ReviewDialog))
        await self.review_and_send()

    async def review_and_send(self) -> None:
        """By keyboard only: read to the end, mark it reviewed, then send."""
        box = self.app.screen.query_one("#reviewed", Checkbox)
        for _ in range(60):
            await self.pilot.pause(0.12)
            if not box.disabled:
                break
            await self.press("pagedown")
        assert self.app.screen.focused.id == "cancel"
        await self.press("tab", "space", "tab", "enter")


def drive(
    bench: Bench,
    scenario: Callable[[Screen], Awaitable[None]],
    size: tuple[int, int] = (150, 44),
    *,
    live: bool = True,
) -> None:
    async def run() -> None:
        controller = (
            await bench.open()
            if live
            else await WorkspaceController.open(bench.repository, bench.state)
        )
        app = WorkspaceApp(controller)
        try:
            async with app.run_test(size=size) as pilot:
                await pilot.pause()
                await app.workers.wait_for_complete()
                screen = Screen(app, pilot, controller)
                await screen.press("f6")
                await scenario(screen)
        finally:
            await controller.shutdown()

    bounded(run())


@pytest.mark.parametrize("size", SIZES)
def test_enter_sends_and_new_lines_have_their_own_keys(bench: Bench, size: tuple) -> None:
    async def scenario(screen: Screen) -> None:
        screen.box.focus()
        await screen.press("o", "n", "e", "ctrl+j", "t", "w", "o", "shift+enter", "x")
        assert screen.box.text == "one\ntwo\nx" and screen.controller.messages() == ()
        await screen.press("enter")
        await screen.until(lambda: len(screen.controller.messages()) == 2)
        assert screen.controller.messages()[0].content == "one\ntwo\nx"
        assert screen.box.text == ""
        await screen.press("enter")  # Nothing typed: nothing sent.
        assert len(screen.controller.messages()) == 2

    drive(bench, scenario, size, live=False)


@pytest.mark.parametrize("size", SIZES)
def test_two_enters_never_send_a_live_request(bench: Bench, size: tuple) -> None:
    async def scenario(screen: Screen) -> None:
        await screen.live()
        await screen.say("Plan a parser")
        assert isinstance(screen.app.screen, ReviewDialog)
        await screen.press("enter")  # Cancel is focused.
        assert not isinstance(screen.app.screen, ReviewDialog)
        assert bench.cli.runs == [] and screen.controller.messages() == ()
        assert screen.box.text == "Plan a parser"

    drive(bench, scenario, size)


@pytest.mark.parametrize("size", SIZES)
def test_escape_closes_a_dialog_first_then_cancels_only_what_runs(
    bench: Bench, size: tuple
) -> None:
    bench.cli.configure(stream=(init(),), hang=True)

    async def scenario(screen: Screen) -> None:
        await screen.live()
        await screen.press("escape")  # Idle: nothing happens.
        assert screen.controller.store.list_runs() == () and screen.controller.planner.live
        await screen.say("Plan a parser")
        await screen.press("escape")  # The dialog only.
        assert bench.cli.runs == [] and screen.box.text == "Plan a parser"
        await screen.press("enter")
        await screen.review_and_send()
        await screen.until(lambda: bench.cli.runs)
        assert "Esc cancels" in screen.text("#planning-status")
        await screen.press("escape")
        await screen.until(lambda: not screen.controller.planning_busy)
        await screen.pilot.pause()
        assert screen.controller.store.list_runs()[-1].status is RunStatus.CANCELLED
        assert "Cancelled" in screen.card_text(screen.cards[-1])
        assert "cleanup" not in screen.card_text(screen.cards[-1]).split("Provider")[0].lower()
        assert "Cleanup   confirmed" in screen.card_text(screen.cards[-1])  # In Details.

    drive(bench, scenario, size)
    bench.cli.kill_leftovers()


@pytest.mark.parametrize("size", SIZES)
def test_a_plan_is_a_compact_card_opened_from_the_keyboard(bench: Bench, size: tuple) -> None:
    bench.cli.configure(stream=(init(), result(result=FULL)))

    async def scenario(screen: Screen) -> None:
        await screen.live()
        await screen.ask_live("Plan a parser")
        await screen.until(lambda: screen.cards and screen.cards[-1].entry.message)
        (card,) = screen.cards
        sections = list(card.query(Collapsible))
        assert [s.title for s in sections] == [
            "Steps (2)",
            "Risks (1)",
            "Constraints (1)",
            "Acceptance criteria (1)",
            "Details",
        ]
        assert all(section.collapsed for section in sections)
        assert "A small parser." in screen.card_text(card)
        sections[0].query_one("CollapsibleTitle").focus()
        await screen.press("enter")
        assert not sections[0].collapsed and "Parse it" in screen.card_text(card)
        screen.controller.preferences.pane = "planning"
        screen.box.focus()
        screen.app._refresh()
        await screen.pilot.pause()
        assert not sections[0].collapsed  # A redraw keeps what was opened.

    drive(bench, scenario, size)


def test_the_activity_pane_shows_recorded_facts_only(bench: Bench) -> None:
    bench.cli.configure(stream=(init(),), hang=True)

    async def scenario(screen: Screen) -> None:
        await screen.live()
        pane = screen.app.panes["execution"]
        await screen.ask_live("Plan a parser")
        await screen.until(lambda: bench.cli.runs)
        shown = screen.text("#planning-facts", "execution")
        assert pane.border_title == "Activity · F5"
        for stated in ("Running", "Live planning, no tools", "checked at the end"):
            assert stated in shown
        details = screen.text("#planning-details", "execution")
        assert "Claude Code" in details and "Model     unknown" in details
        await screen.press("escape")
        await screen.until(lambda: not screen.controller.planning_busy)
        await screen.pilot.pause()
        shown = screen.text("#planning-facts", "execution")
        assert "Cancelled" in shown and "Cleanup confirmed" in shown
        assert "Nothing was saved" not in shown  # The card alone explains the outcome.
        details = screen.text("#planning-details", "execution")
        for stated in ("claude-sonnet-5-5", "confirmed in", "Usage     unknown", "Record"):
            assert stated in details
        assert "Reason    cancelled" in details

    drive(bench, scenario)
    bench.cli.kill_leftovers()


def test_every_ending_is_restored_without_running_the_provider(bench: Bench) -> None:
    async def live_session() -> None:
        controller = await bench.open()
        controller.next_planner()
        await controller._checking
        for stream in ((init(), result(result=FULL)), (init(), result(result="no plan"))):
            bench.cli.configure(stream=stream)
            await controller.send("Plan", controller.confirm("Plan"))
        bench.cli.configure(stream=(init(),), hang=True)
        task = controller.send("Plan", controller.confirm("Plan"))
        while len(bench.cli.runs) < 3:
            await asyncio.sleep(0.01)
        controller.stop_planning()
        await task
        await controller.shutdown()

    bounded(live_session())
    calls = len(bench.cli.calls)

    async def scenario(screen: Screen) -> None:
        assert [card.entry.state for card in screen.cards] == [
            "completed",
            "failed",
            "cancelled",
        ]
        texts = [screen.card_text(card) for card in screen.cards]
        assert all("Claude Code" in text and "Cleanup   confirmed" in text for text in texts)
        assert "not a JSON object" in texts[1] and "Cancelled by you" in texts[2]
        earlier = screen.app.panes["execution"].query_one("#planning-earlier-box", Collapsible)
        assert earlier.title == "Earlier (2)"

    drive(bench, scenario, live=False)
    assert len(bench.cli.calls) == calls


def test_an_unconfirmed_cleanup_stays_visible_and_blocks_until_resolved(bench: Bench) -> None:
    async def live_session() -> None:
        controller = await bench.open()
        controller._dispatcher._cleanup_limit = -1.0  # Nothing confirms in time.
        controller.next_planner()
        await controller._checking
        await controller.send("Plan", controller.confirm("Plan"))
        assert "NOT confirmed" in controller.planning_outcome
        assert [m.content for m in controller.messages()] == ["Plan"]
        with pytest.raises(ValidationError, match="blocked"):
            controller.send("Again", controller.confirm("Again"))
        await controller.shutdown()

        again = await bench.open()
        again.next_planner()
        await again._checking
        assert again.cleanup_blocked
        with pytest.raises(ValidationError, match="blocked"):
            again.send("Again", again.confirm("Again"))
        await again.shutdown()

    bounded(live_session())

    async def scenario(screen: Screen) -> None:
        (card,) = screen.cards
        assert card.entry.state == "cleanup_unconfirmed"
        assert "Cleanup NOT confirmed" in screen.card_text(card)
        assert "Completed" not in screen.card_text(card)
        assert "blocked" in screen.text("#planning-status")
        screen.box.focus()
        await screen.pilot.pause()
        active = screen.app.screen.active_bindings
        footer = {k for k, a in active.items() if a.enabled and a.binding.show}
        assert "ctrl+t" in footer and "ctrl+s" not in footer  # Only what applies.
        await screen.press("ctrl+t")  # Looks for processes; only that lifts the block.
        assert not screen.controller.cleanup_blocked
        assert screen.controller.store.list_runs()[-1].status is RunStatus.RUNNING
        await screen.press("ctrl+t")
        assert screen.controller.store.list_runs()[-1].status is RunStatus.INTERRUPTED
        assert "Cleanup unconfirmed" in screen.card_text(screen.cards[-1])

    drive(bench, scenario, live=False)


def test_a_confirmation_is_bound_to_the_text_it_was_given_for(bench: Bench) -> None:
    async def scenario() -> None:
        controller = await bench.open()
        try:
            controller.next_planner()
            await controller._checking
            with pytest.raises(ValidationError, match="confirm"):
                controller.send("Plan")
            with pytest.raises(ValidationError, match="confirm"):
                controller.send("Other", controller.confirm("Plan"))
            assert controller.messages() == () and bench.cli.runs == []
        finally:
            await controller.shutdown()

    bounded(scenario())


def test_saved_plans_split_into_the_sections_they_were_checked_with() -> None:
    text = "Short.\n\nSteps\n  1. A\n\nRisks\n  - B\n\n[Claude Code · x]"
    assert split_plan(text) == (
        "Short.",
        [("Steps", ["1. A"]), ("Risks", ["- B"])],
        "Claude Code · x",
    )


@pytest.mark.parametrize("size", SIZES)
def test_leaving_planning_never_leaves_the_hidden_box_taking_keys(
    bench: Bench, size: tuple
) -> None:
    async def scenario(screen: Screen) -> None:
        await screen.say("First request")
        await screen.until(lambda: len(screen.controller.messages()) == 2)
        screen.box.focus()
        await screen.press("f5")
        pane = screen.app.panes["execution"]
        assert pane.border_title == "Activity · F5"  # No mission: planning stays visible.
        assert screen.app.focused is pane.query_one("#planning-activity")
        await screen.press("x", "enter")
        assert screen.box.text == "" and len(screen.controller.messages()) == 2
        await screen.press("f6")
        assert screen.app.focused is screen.box

    drive(bench, scenario, size, live=False)
