"""The minimum sufficient interface: review before sending, one owner per fact, keys."""

from pathlib import Path

import pytest
from cli_double import init, result
from test_app import scope
from test_live_planning import Bench
from test_planning_experience import FULL, SIZES, Screen, drive
from textual.widgets import Button, Checkbox, Collapsible, Static

from karusu.ui.dialogs import ReviewDialog
from karusu.ui.timeline import split_plan

pytestmark = pytest.mark.slow


@pytest.fixture
def bench(tmp_path: Path):
    made = Bench(tmp_path)
    yield made
    made.cli.kill_leftovers()


def shown(screen: Screen, pane: str) -> str:
    widgets = screen.app.panes[pane].query(Static)
    return "\n".join(str(w.render()) for w in widgets if w.region.area)


def offered(screen: Screen) -> dict[str, str]:
    """What the footer shows now, by key."""
    active = screen.app.screen.active_bindings
    return {
        key: found.binding.description
        for key, found in active.items()
        if found.binding.show and found.enabled
    }


def gate(screen: Screen) -> tuple[bool, bool]:
    dialog = screen.app.screen
    return (
        dialog.query_one("#reviewed", Checkbox).disabled,
        dialog.query_one("#confirm", Button).disabled,
    )


@pytest.mark.parametrize("size", SIZES)
def test_a_long_request_cannot_be_sent_until_all_of_it_was_shown(bench: Bench, size: tuple) -> None:
    async def scenario(screen: Screen) -> None:
        await screen.live()
        await screen.say("\n".join(f"line {n}" for n in range(80)))
        assert isinstance(screen.app.screen, ReviewDialog)
        assert screen.app.focused.id == "cancel" and gate(screen) == (True, True)
        body = screen.app.screen.query_one("#dialog-body")
        assert body.region.height >= (15 if size[1] == 24 else 30)
        body.scroll_end(animate=False)  # Jumping to the end skips the middle.
        await screen.pilot.pause(0.25)
        assert gate(screen) == (True, True)
        body.scroll_home(animate=False)
        await screen.pilot.pause(0.25)
        for _ in range(60):
            if not gate(screen)[0]:
                break
            await screen.press("pagedown")
            await screen.pilot.pause(0.12)
        assert gate(screen) == (False, True), "seen, but not yet marked as reviewed"
        await screen.press("tab", "space")
        assert gate(screen) == (False, False)
        assert str(screen.app.screen.query_one("#reviewed", Checkbox).label) == "Reviewed"
        await screen.pilot.resize_terminal(size[0] - 10, size[1])
        await screen.pilot.pause(0.25)
        assert gate(screen)[1] and not screen.app.screen.query_one("#reviewed", Checkbox).value
        assert bench.cli.runs == []
        await screen.press("escape")
        assert bench.cli.runs == [] and screen.controller.messages() == ()

    drive(bench, scenario, size)


@pytest.mark.parametrize("size", SIZES)
def test_the_gate_shows_the_text_and_boundaries_and_enter_sends_nothing(
    bench: Bench, size: tuple
) -> None:
    async def scenario(screen: Screen) -> None:
        await screen.live()
        await screen.say("Plan a parser")
        dialog = screen.app.screen
        visible = "\n".join(str(w.render()) for w in dialog.query(Static) if w.region.area)
        for stated in ("Send to Claude Code?", "no usage or cost cap", "repository", "No tools"):
            assert stated in visible
        assert "Plan a parser" in visible
        assert dialog.query_one(Collapsible).collapsed  # Exact wording on demand.
        dialog.query_one("CollapsibleTitle").focus()
        await screen.press("enter")
        await screen.pilot.pause(0.25)
        assert not dialog.query_one(Collapsible).collapsed and gate(screen)[1]
        dialog.query_one("#cancel", Button).focus()
        await screen.press("enter", "enter", "enter")
        assert bench.cli.runs == []

    drive(bench, scenario, size)


@pytest.mark.parametrize("size", SIZES)
def test_after_a_run_planning_details_stay_three_keys_away_with_a_mission(
    bench: Bench, size: tuple
) -> None:
    bench.cli.configure(stream=(init(), result(result=FULL)))

    async def scenario(screen: Screen) -> None:
        screen.controller.propose_mission("Parser", scope())
        await screen.live()
        await screen.ask_live("Plan a parser")
        await screen.until(lambda: not screen.controller.planning_busy)
        await screen.pilot.pause(0.2)
        pane = screen.app.panes["execution"]
        await screen.press("f5")
        assert screen.app.focused is pane.query_one("#planning-activity")
        assert "Completed" in shown(screen, "execution")
        assert "a" not in offered(screen) and "s" not in offered(screen)
        await screen.press("tab", "enter")
        await screen.pilot.pause()
        details = str(pane.query_one("#planning-details", Static).render())
        for stated in ("claude-sonnet-5-5", "test-double", "in 100", "confirmed", "run_"):
            assert stated in details
        assert not pane.query_one("#planning-details-box", Collapsible).collapsed
        await screen.press("v")  # The person's choice moves the subject.
        assert pane.border_title == "Execution · F5"
        assert screen.app.focused in pane.query("*")
        await screen.press("v")
        assert pane.border_title == "Activity · F5"

    drive(bench, scenario, size)


@pytest.mark.parametrize("size", SIZES)
def test_the_footer_offers_only_what_applies_and_one_surface_explains(
    bench: Bench, size: tuple
) -> None:
    bench.cli.configure(stream=(init(),), hang=True)

    async def scenario(screen: Screen) -> None:
        await screen.live()
        idle = offered(screen)
        assert set(idle) == {"ctrl+s", "ctrl+j", "ctrl+o", "f1"}, idle
        await screen.ask_live("Plan a parser")
        await screen.until(lambda: bench.cli.runs)
        assert set(offered(screen)) == {"escape", "f1"}, offered(screen)
        await screen.press("f5")
        assert screen.app.focused in screen.app.panes["execution"].query("*")
        await screen.press("f6", "escape")
        await screen.until(lambda: not screen.controller.planning_busy)
        await screen.pilot.pause(0.2)
        planning = shown(screen, "planning")
        assert planning.count("Cancelled by you") == 1
        assert planning.count("Nothing was saved") == 1
        assert screen.text("#planning-status") == "Claude Code ready · each send is confirmed"
        assert "cleanup" not in planning.lower()  # Confirmed cleanup is silent on the card.

    drive(bench, scenario, size)


def test_a_summary_named_like_a_section_is_kept() -> None:
    text = "Risks\n\nSteps\n  1. a\n\nRisks\n  - b\n\n[x]"
    assert split_plan(text) == ("Risks", [("Steps", ["1. a"]), ("Risks", ["- b"])], "x")
