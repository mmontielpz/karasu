"""The interactive workspace: four panes, three layouts, one set of state."""

from collections.abc import Iterable
from functools import partial
from typing import ClassVar

from textual.app import App, ComposeResult, SystemCommand
from textual.binding import Binding
from textual.containers import Container
from textual.content import Content
from textual.screen import Screen
from textual.widgets import Footer, Static

from karusu.app import PANES, WorkspaceController
from karusu.ui.dialogs import TextDialog
from karusu.ui.mascot import wordmark
from karusu.ui.panes import (
    EnvironmentPane,
    ExecutionPane,
    Pane,
    PlanningPane,
    WorkspacePane,
)
from karusu.ui.styles import WORKSPACE_CSS
from karusu.ui.text import clean, one_line
from karusu.ui.theme import OBSIDIAN_ROSE, THEME_NAME

# Below these terminal sizes a layout shows fewer panes rather than clipping them.
DUAL_MIN_WIDTH = 90
QUAD_MIN_WIDTH = 100
QUAD_MIN_HEIGHT = 32
_SIDE_BY_SIDE = ("execution", "planning")

HELP = """Layouts
  F2  Dual: execution and planning
  F3  Quad: execution, planning, workspace, environment
  F4  Focus the current pane, or return

Panes
  F5 Execution   F6 Planning   F7 Workspace   F8 Environment
  Tab and Shift+Tab move between controls.

Planning
  Enter send        Ctrl+J new line (Shift+Enter where the terminal reports it)
  Esc cancel the running request          Ctrl+S also sends
  Ctrl+N propose a mission   Ctrl+R add a requirement or decision
  Ctrl+T stop, check processes or abandon    Ctrl+O choose the planner and check it
  Tab to a plan section or Details, Enter opens it
  Live send: read to the end (PgDn), mark it reviewed (Space), then Send

Activity (F5)
  v switches between planning and the selected mission

Execution (when focus is in the pane; only possible actions are listed below)
  s submit     a authorize     r run          x stop run
  y accept     n reject        t allow retry  k cancel mission
  b abandon an unfinished run  o change the simulated outcome

Workspace and Environment
  u refresh    Enter preview a file    m reference a Markdown file

Ctrl+P commands    Ctrl+Q quit

Execution is simulated and the repository is only read. Planning is simulated too, unless
you start with --live-planning and choose the live planner: then each request is sent only
after you confirm it. Your name in records is declared, not authenticated."""


def effective_layout(
    requested: str, pane: str, width: int, height: int
) -> tuple[str, tuple[str, ...]]:
    """The layout that fits, and which panes it shows."""
    mode = requested
    if mode == "quad" and (width < QUAD_MIN_WIDTH or height < QUAD_MIN_HEIGHT):
        mode = "dual"
    if mode == "dual" and (width < DUAL_MIN_WIDTH or pane not in _SIDE_BY_SIDE):
        mode = "focus"
    visible = {"quad": PANES, "dual": _SIDE_BY_SIDE, "focus": (pane,)}[mode]
    return mode, visible


class WorkspaceApp(App[None]):
    TITLE = "KARUSU"
    CSS = WORKSPACE_CSS
    # Priority, so the layout keys also work while typing.
    BINDINGS: ClassVar = [
        Binding("f1", "help", "Help", priority=True),
        Binding("f2", "layout('dual')", "Dual", priority=True, show=False),
        Binding("f3", "layout('quad')", "Quad", priority=True, show=False),
        Binding("f4", "toggle_focus", "Focus", priority=True, show=False),
        Binding("f5", "pane('execution')", "Execution", priority=True, show=False),
        Binding("f6", "pane('planning')", "Planning", priority=True, show=False),
        Binding("f7", "pane('workspace')", "Workspace", priority=True, show=False),
        Binding("f8", "pane('environment')", "Environment", priority=True, show=False),
        Binding("ctrl+q", "quit", "Quit", priority=True, show=False),
        # Not priority: an open dialog takes Escape first.
        Binding("escape", "cancel_planning", "Cancel", show=False),
    ]

    def __init__(self, controller: WorkspaceController) -> None:
        super().__init__()
        self.controller = controller
        self._previous_layout = "dual"
        self._pending = False
        self._started = False

    def compose(self) -> ComposeResult:
        yield Static("", id="header", markup=False)
        self.panes: dict[str, Pane] = {
            pane.NAME: pane
            for pane in (
                ExecutionPane(self.controller),
                PlanningPane(self.controller),
                WorkspacePane(self.controller),
                EnvironmentPane(self.controller),
            )
        }
        # Grid order gives Quad its places: execution and planning above the other two.
        yield Container(*self.panes.values(), id="grid")
        yield Footer(compact=True, show_command_palette=False)

    def on_mount(self) -> None:
        self.register_theme(OBSIDIAN_ROSE)
        self.theme = THEME_NAME
        self.controller.subscribe(self._schedule_refresh, self._notice)
        self.call_after_refresh(self._begin)

    def _begin(self) -> None:
        self._started = True
        self.apply_layout(focus=True)
        self._refresh()
        self.run_worker(self.controller.refresh_repository(), group="repository")
        self.run_worker(self.controller.refresh_environment(), group="environment")
        if self.controller.created:
            self.notify(
                "New workspace. Agents are simulated until you choose a live planner.", markup=False
            )

    def _notice(self, message: str, severity: str) -> None:
        self.notify(clean(message), severity=severity, markup=False)

    def _schedule_refresh(self) -> None:
        """Coalesce bursts of changes into one redraw."""
        if self._started and not self._pending:
            self._pending = True
            self.call_later(self._refresh)

    def _refresh(self) -> None:
        self._pending = False
        if not self._started or self.controller.closed:
            return
        for pane in self.panes.values():
            pane.refresh_view()
        self._show_header()

    def _show_header(self) -> None:
        snapshot = self.controller.repository
        layout, visible = self._effective()
        requested = self.controller.preferences.layout
        shown = requested.title()
        if layout != requested:
            shown += f" → {' + '.join(name.title() for name in visible)}"
        branch = snapshot.branch or "detached"
        head = snapshot.head[:8] if snapshot.head else "no commits"
        # What matters most comes first, since a narrow terminal cuts the end.
        self.query_one_default("#header").update(
            Content.assemble(
                wordmark(),
                "  ",
                (
                    "LIVE PLANNING · SIMULATED EXECUTION"
                    if self.controller.planner.live
                    else "SIMULATED",
                    f"bold {self.get_css_variables()['warning']}",
                ),
                f"  {shown}  {one_line(snapshot.name, 30)} · {one_line(branch, 30)} · {head}",
            )
        )

    def query_one_default(self, selector: str) -> Static:
        """Query the workspace itself, even while a dialog is on top."""
        return self.screen_stack[0].query_one(selector, Static)

    # Layout

    def _effective(self) -> tuple[str, tuple[str, ...]]:
        preferences = self.controller.preferences
        return effective_layout(
            preferences.layout, preferences.pane, self.size.width, self.size.height
        )

    def apply_layout(self, *, focus: bool = False) -> None:
        if not self._started:
            return
        layout, visible = self._effective()
        grid = self.screen_stack[0].query_one("#grid")
        grid.set_classes(layout)
        for name, pane in self.panes.items():
            pane.display = name in visible
        focused = self.screen_stack[0].focused
        lost = focused is None or not any(
            pane.display and pane in focused.ancestors_with_self for pane in self.panes.values()
        )
        if focus or lost:
            self.panes[self.controller.preferences.pane].primary().focus()
        self._show_header()

    def on_resize(self) -> None:
        if self._started:
            self.call_after_refresh(self.apply_layout)

    def pane_focused(self, name: str) -> None:
        preferences = self.controller.preferences
        if self._started and preferences.pane != name and self.panes[name].display:
            preferences.pane = name
            self.controller.save_preferences()
            self._schedule_refresh()

    def _choose(self, *, layout: str | None = None, pane: str | None = None) -> None:
        if len(self.screen_stack) > 1:  # A dialog is open; finish it first.
            return
        preferences = self.controller.preferences
        preferences.layout = layout or preferences.layout
        preferences.pane = pane or preferences.pane
        self.controller.save_preferences()
        self._refresh()  # What a pane shows may depend on which one is chosen.
        self.apply_layout(focus=True)

    def action_layout(self, layout: str) -> None:
        pane = self.controller.preferences.pane
        if layout == "dual" and pane not in _SIDE_BY_SIDE:
            pane = "planning"
        self._choose(layout=layout, pane=pane)

    def action_toggle_focus(self) -> None:
        current = self.controller.preferences.layout
        if current == "focus":
            self._choose(layout=self._previous_layout)
        else:
            self._previous_layout = current
            self._choose(layout="focus")

    def action_pane(self, name: str) -> None:
        self._choose(pane=name)

    def action_cancel_planning(self) -> None:
        """Cancel the running planning request. With none running, Escape does nothing."""
        if len(self.screen_stack) == 1:
            self.controller.stop_planning()

    def action_help(self) -> None:
        if len(self.screen_stack) == 1:
            self.push_screen(TextDialog("KARUSU keys", HELP))

    def get_system_commands(self, screen: Screen) -> Iterable[SystemCommand]:
        """Only KARUSU's own commands: no theme switching and no screenshot files."""
        for name, summary in (("dual", "Execution and planning"), ("quad", "All four panes")):
            yield SystemCommand(
                f"{name.title()} layout", summary, partial(self.action_layout, name)
            )
        yield SystemCommand("Focus", "Focus the current pane, or return", self.action_toggle_focus)
        for name in PANES:
            yield SystemCommand(
                f"Go to {name.title()}", "Show and focus the pane", partial(self.action_pane, name)
            )
        yield SystemCommand("Help", "Keys and how this version behaves", self.action_help)
        yield SystemCommand("Quit", "Stop live work and leave", self.action_quit)

    # Lifecycle

    async def action_quit(self) -> None:
        await self._finish()
        self.exit()

    async def on_unmount(self) -> None:
        await self._finish()

    async def _finish(self) -> None:
        self._started = False  # No more redraws or layout changes.
        await self.controller.shutdown()
