"""Mascot state mapping, the Textual theme and headless rendering."""

import asyncio
from collections.abc import Coroutine
from dataclasses import replace
from itertools import product
from typing import Any

import pytest
from conftest import (
    AGENT,
    HUMAN,
    authorized_mission,
    make_report,
    planning_session,
    running_mission,
)
from textual.app import App, ComposeResult
from textual.geometry import Region

from karusu.design import (
    COLORS,
    NAME,
    PIXEL_COLORS,
    ColorDepth,
    MascotState,
    SpriteSize,
    render_mascot,
)
from karusu.dispatch import Dispatcher, StreamEvent, StreamEventKind
from karusu.domain import (
    AgentSession,
    ErrorCode,
    Mission,
    MissionStatus,
    ProviderRun,
    RunStatus,
    SessionKind,
    ValidationError,
)
from karusu.providers import ProviderEvent, ProviderEventKind, ProviderOutcome
from karusu.providers.fake import FakeProvider
from karusu.storage import WorkspaceStore
from karusu.ui import OBSIDIAN_ROSE, THEME_NAME, MascotPresence, observe
from karusu.ui.mascot import MascotView, to_content, wordmark
from karusu.ui.preview import NOTICE, PreviewApp


def bounded(coroutine: Coroutine) -> Any:
    return asyncio.run(asyncio.wait_for(coroutine, 20))


def a_run(
    status: RunStatus = RunStatus.RUNNING, mission: Mission | None = None, **changes: object
) -> ProviderRun:
    run = ProviderRun(
        workspace_id=mission.workspace_id if mission else "ws_" + "0" * 32,
        session_id="ses_" + "1" * 32,
        provider="fake",
        mission_id=mission.id if mission else None,
        scope_revision=mission.scope.revision if mission else None,
        **changes,
    )
    if status is RunStatus.RUNNING:
        return run
    error = ErrorCode.RATE_LIMITED if status is RunStatus.FAILED else None
    return run.finish(status, error=error)


def mission_in(store: WorkspaceStore, status: MissionStatus) -> Mission:
    if status in (MissionStatus.DRAFT, MissionStatus.PROPOSED):
        mission = authorized_mission(store)
        return replace(mission, status=status, approval=None)
    if status is MissionStatus.AUTHORIZED:
        return authorized_mission(store)
    mission = running_mission(store).mission
    if status is MissionStatus.RUNNING:
        return mission
    if status is MissionStatus.CANCELLED:
        return mission.cancel(HUMAN)
    reported = mission.record_report(make_report())
    if status is MissionStatus.REPORTED:
        return reported
    decide = reported.accept if status is MissionStatus.ACCEPTED else reported.reject
    return decide(HUMAN, scope_revision=1, result_revision="abc123", reference="review")


# State mapping


def test_with_nothing_to_observe_the_raven_is_idle() -> None:
    assert observe() == MascotPresence(MascotState.IDLE, "Idle")
    assert observe(live=True, last_event=StreamEventKind.TOOL_USE).state is MascotState.IDLE


@pytest.mark.parametrize(
    ("event", "state"),
    [
        (None, MascotState.THINKING),
        (StreamEventKind.STARTED, MascotState.THINKING),
        (StreamEventKind.TEXT, MascotState.THINKING),
        (StreamEventKind.TOOL_USE, MascotState.WORKING),
        (StreamEventKind.PERMISSION_DENIED, MascotState.THINKING),
        (StreamEventKind.FINISHED, MascotState.THINKING),  # The store has not closed it yet.
    ],
)
def test_a_live_run_follows_its_latest_event(
    event: StreamEventKind | None, state: MascotState
) -> None:
    assert observe(run=a_run(), live=True, last_event=event).state is state


@pytest.mark.parametrize("event", [None, *StreamEventKind])
def test_an_untracked_unfinished_run_is_never_shown_as_active(
    event: StreamEventKind | None,
) -> None:
    presence = observe(run=a_run(), last_event=event)
    assert presence == MascotPresence(MascotState.ERROR, "Run unfinished, not being tracked")


@pytest.mark.parametrize(
    ("status", "state", "caption"),
    [
        (RunStatus.COMPLETED, MascotState.COMPLETED, "Run finished"),
        (RunStatus.FAILED, MascotState.ERROR, "Run failed: rate limited"),
        (RunStatus.TIMED_OUT, MascotState.ERROR, "Run timed out"),
        (RunStatus.INTERRUPTED, MascotState.ERROR, "Run interrupted"),
        (RunStatus.CANCELLED, MascotState.IDLE, "Run cancelled"),
        (RunStatus.REVOKED, MascotState.IDLE, "Run stopped: authority ended"),
    ],
)
def test_finished_runs(status: RunStatus, state: MascotState, caption: str) -> None:
    # Stale activity from the finished stream changes nothing.
    presence = observe(run=a_run(status), live=True, last_event=StreamEventKind.TOOL_USE)
    assert presence == MascotPresence(state, caption)


@pytest.mark.parametrize(
    ("status", "state"),
    [
        (MissionStatus.DRAFT, MascotState.IDLE),
        (MissionStatus.PROPOSED, MascotState.WAITING),
        (MissionStatus.AUTHORIZED, MascotState.IDLE),
        (MissionStatus.RUNNING, MascotState.IDLE),
        (MissionStatus.REPORTED, MascotState.WAITING),
        (MissionStatus.ACCEPTED, MascotState.COMPLETED),
        (MissionStatus.REJECTED, MascotState.IDLE),
        (MissionStatus.CANCELLED, MascotState.IDLE),
    ],
)
def test_missions_without_a_run(
    store: WorkspaceStore, status: MissionStatus, state: MascotState
) -> None:
    mission = mission_in(store, status)
    assert mission.status is status
    assert observe(mission=mission).state is state


@pytest.mark.parametrize(("mission_status", "run_status"), list(product(MissionStatus, RunStatus)))
def test_no_combination_overstates_progress(
    store: WorkspaceStore, mission_status: MissionStatus, run_status: RunStatus
) -> None:
    mission = mission_in(store, mission_status)
    run = a_run(run_status, mission)
    for live, event in product((True, False), (None, *StreamEventKind)):
        presence = observe(run=run, mission=mission, live=live, last_event=event)
        active = presence.state in (MascotState.THINKING, MascotState.WORKING)
        assert active == (live and run_status is RunStatus.RUNNING)
        if presence.state is MascotState.WORKING:
            assert event is StreamEventKind.TOOL_USE
        if presence.state is MascotState.COMPLETED:
            accepted = mission_status is MissionStatus.ACCEPTED
            finished = (mission_status, run_status) == (MissionStatus.RUNNING, RunStatus.COMPLETED)
            assert accepted or finished
            assert ("accepted" in presence.caption) == accepted
        assert not any(char.isdigit() or char == "%" for char in presence.caption)


def test_a_run_from_a_superseded_scope_is_ignored(store: WorkspaceStore) -> None:
    mission = mission_in(store, MissionStatus.RUNNING)
    old = a_run(RunStatus.FAILED, mission)
    revised = replace(
        mission,
        scope=replace(mission.scope, revision=2),
        approval=replace(mission.approval, scope_revision=2),
    )
    assert observe(run=old, mission=mission).state is MascotState.ERROR
    assert observe(run=old, mission=revised).state is MascotState.IDLE


def test_a_foreign_run_is_refused(store: WorkspaceStore) -> None:
    mission = mission_in(store, MissionStatus.RUNNING)
    with pytest.raises(ValidationError):
        observe(run=a_run(), mission=mission)


def follow(
    store: WorkspaceStore, session: AgentSession, provider: FakeProvider
) -> list[MascotState]:
    """The states a UI would show while dispatching, taken only from events and the store."""
    seen: list[MascotState] = []

    def on_event(event: StreamEvent) -> None:
        run = store.get_run(event.run_id)
        mission = store.get_mission(run.mission_id) if run.mission_id else None
        live = event.kind is not StreamEventKind.FINISHED
        presence = observe(run=run, mission=mission, live=live, last_event=event.kind)
        seen.append(presence.state)

    dispatcher = Dispatcher(store, [provider], poll_seconds=0.005)
    if session.kind is SessionKind.PLANNING:
        call = dispatcher.plan(session.id, "fake", "Plan", actor=HUMAN, on_event=on_event)
    else:
        call = dispatcher.execute(session.id, "fake", actor=AGENT, on_event=on_event)
    bounded(call)
    return seen


def test_states_follow_a_dispatched_run(store: WorkspaceStore) -> None:
    provider = FakeProvider(
        ProviderEvent(ProviderEventKind.TEXT, text="reading"),
        ProviderEvent(ProviderEventKind.TOOL_USE, name="read"),
        ProviderEvent(ProviderEventKind.TEXT, text="done reading"),
        ProviderOutcome(text="plan"),
    )
    assert follow(store, planning_session(store), provider) == [
        MascotState.THINKING,
        MascotState.THINKING,
        MascotState.WORKING,
        MascotState.THINKING,
        MascotState.COMPLETED,
    ]


def test_states_follow_a_failed_execution_run(store: WorkspaceStore) -> None:
    session = running_mission(store).session
    provider = FakeProvider(ProviderOutcome(error=ErrorCode.PROVIDER_FAILURE))
    assert follow(store, session, provider) == [MascotState.THINKING, MascotState.ERROR]


# Theme


def css_variables() -> dict[str, str]:
    async def scenario() -> dict[str, str]:
        app = App()
        async with app.run_test():
            app.register_theme(OBSIDIAN_ROSE)
            app.theme = THEME_NAME
            return app.get_css_variables()

    return bounded(scenario())


def test_textual_resolves_the_exact_palette() -> None:
    variables = css_variables()
    expected = {
        "background": "background",
        "surface": "surface",
        "panel": "elevated",
        "foreground": "text",
        "foreground-muted": "text-muted",
        "text-muted": "text-muted",
        "primary": "accent",
        "secondary": "text-muted",
        "accent": "accent",
        "success": "success",
        "warning": "warning",
        "error": "error",
        "border": "accent",
        "border-blurred": "border",
        "footer-key-foreground": "accent",
    }
    assert {name: variables[name] for name in expected} == {
        name: COLORS[token] for name, token in expected.items()
    }


def test_the_theme_is_dark_and_uses_only_palette_values() -> None:
    assert OBSIDIAN_ROSE.dark
    values = [*OBSIDIAN_ROSE.variables.values()]
    values += [
        getattr(OBSIDIAN_ROSE, name)
        for name in (
            "primary",
            "secondary",
            "accent",
            "foreground",
            "background",
            "surface",
            "panel",
            "success",
            "warning",
            "error",
        )
    ]
    assert set(values) <= set(COLORS.values())


# Rendering in Textual


class OneMascot(App[None]):
    CSS = "MascotView { width: 100%; height: 100%; }"

    def __init__(
        self, presence: MascotPresence | None = None, largest: SpriteSize = SpriteSize.LARGE
    ) -> None:
        super().__init__()
        self.view = MascotView(presence, largest=largest)

    def compose(self) -> ComposeResult:
        yield self.view

    def on_mount(self) -> None:
        self.register_theme(OBSIDIAN_ROSE)
        self.theme = THEME_NAME


@pytest.fixture
def truecolor(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.delenv("NO_COLOR", raising=False)
    monkeypatch.setenv("TERM", "xterm-256color")
    monkeypatch.setenv("COLORTERM", "truecolor")


def drawn(view: MascotView) -> list[str]:
    return [line.rstrip() for line in view.render().plain.split("\n")]


def on_screen(view: MascotView) -> list[str]:
    """The lines Textual has actually painted, which are cached until a refresh."""
    region = Region(0, 0, view.size.width, view.size.height)
    return [strip.text.rstrip() for strip in view.render_lines(region)]


def foregrounds(view: MascotView) -> set[str]:
    return {
        span.style.foreground.hex
        for span in view.render().spans
        if span.style.foreground is not None
    }


@pytest.mark.usefixtures("truecolor")
def test_the_widget_adapts_to_its_size() -> None:
    presence = MascotPresence(MascotState.WAITING, "Plan awaits your approval")

    async def scenario() -> None:
        app = OneMascot(presence)
        async with app.run_test(size=(40, 14)) as pilot:
            for size, rows in (
                ((40, 14), 12),
                ((30, 11), 9),
                ((23, 6), 5),
                ((12, 3), 1),
                ((40, 14), 12),
            ):
                await pilot.resize_terminal(*size)
                await pilot.pause()
                expected = render_mascot(
                    presence.state, presence.caption, width=size[0], height=size[1]
                )
                assert len(drawn(app.view)) == rows == len(expected)
                assert all(len(line) <= size[0] for line in drawn(app.view))
                assert drawn(app.view)[-1].startswith("? ")

    bounded(scenario())


@pytest.mark.usefixtures("truecolor")
@pytest.mark.parametrize(("largest", "rows"), list(zip(SpriteSize, (12, 9, 5), strict=True)))
def test_the_widget_respects_its_size_limit(largest: SpriteSize, rows: int) -> None:
    async def scenario() -> None:
        app = OneMascot(largest=largest)
        async with app.run_test(size=(80, 30)):
            assert len(drawn(app.view)) == rows

    bounded(scenario())


@pytest.mark.usefixtures("truecolor")
def test_the_widget_shows_what_it_is_given_in_palette_colors() -> None:
    async def scenario() -> None:
        app = OneMascot()
        async with app.run_test(size=(40, 12)) as pilot:
            assert "· Idle" in on_screen(app.view)
            app.view.show(MascotPresence(MascotState.ERROR, "[b]Run failed[/b]"))
            await pilot.pause()
            assert "! [b]Run failed[/b]" in on_screen(app.view)  # Never parsed as markup.
            assert "· Idle" not in on_screen(app.view)
            used = foregrounds(app.view)
            assert COLORS["error"] in used
            assert used <= set(PIXEL_COLORS.values())
            assert PIXEL_COLORS["raven-steel"] in used

    bounded(scenario())


def test_the_wordmark_has_rose_brackets_around_the_name() -> None:
    content = wordmark()
    assert content.plain == f"< {NAME} >"
    colors = {content.plain[s.start : s.end]: s.style.foreground.hex for s in content.spans}
    assert colors == {"<": COLORS["accent"], NAME: COLORS["text"], ">": COLORS["accent"]}


def test_content_keeps_cells_and_colors() -> None:
    lines = render_mascot(MascotState.IDLE, "Idle", width=26, height=9)
    content = to_content(lines)
    assert content.plain.split("\n") == ["".join(cell.char for cell in line) for line in lines]


@pytest.mark.parametrize(
    "environment",
    [{"NO_COLOR": "1", "COLORTERM": "truecolor"}, {"TERM": "xterm", "COLORTERM": ""}],
    ids=["no-color", "sixteen-colors"],
)
def test_the_widget_falls_back_to_a_silhouette(
    monkeypatch: pytest.MonkeyPatch, environment: dict
) -> None:
    monkeypatch.delenv("NO_COLOR", raising=False)
    for name, value in environment.items():
        monkeypatch.setenv(name, value)

    async def scenario() -> None:
        app = OneMascot()
        async with app.run_test(size=(40, 12)):
            assert foregrounds(app.view) == set()
            silhouette = render_mascot(
                MascotState.IDLE, "Idle", width=40, height=12, depth=ColorDepth.NONE
            )
            assert drawn(app.view) == [
                "".join(cell.char for cell in line).rstrip() for line in silhouette
            ]

    bounded(scenario())


@pytest.mark.usefixtures("truecolor")
@pytest.mark.parametrize("size", [(120, 44), (80, 24), (30, 20)])
def test_the_preview_is_honest_responsive_and_keyboard_driven(size: tuple[int, int]) -> None:
    async def scenario() -> None:
        app = PreviewApp()
        async with app.run_test(size=size) as pilot:
            assert app.theme == THEME_NAME
            hero, *views = app.query(MascotView)
            assert (hero.largest, len(drawn(hero)) > 1) == (SpriteSize.LARGE, True)
            assert [view.presence.state for view in views] == list(MascotState)
            assert all(view.largest is SpriteSize.STANDARD for view in views)
            assert all(view.size.width <= size[0] and view.size.height == 9 for view in views)
            assert "Nothing is running" in NOTICE
            await pilot.press("q")
        assert app.return_code == 0

    bounded(scenario())
