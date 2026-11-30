"""Environment: read-only diagnostics and provider readiness."""

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.widget import Widget
from textual.widgets import Static

from karusu.app import EnvironmentReport, Fact
from karusu.ui.panes.base import Pane
from karusu.ui.text import clean

TERMINAL_NOTICE = (
    "Not available in this version.\n"
    "KARUSU runs no commands from here; a terminal needs its own safety design."
)
TERMINAL_SHORT_NOTICE = "Integrated terminal: not available in this version."
SHORT_PANE_ROWS = 24


def _facts(facts: tuple[Fact, ...]) -> str:
    marks = {True: "✓", False: "!", None: "·"}
    return "\n".join(f"{marks[f.ok]} {f.label}: {clean(f.value)}" for f in facts)


def diagnostics_text(report: EnvironmentReport | None, providers: tuple) -> str:
    if report is None:
        return "Looking…"
    lines = ["Runtime", _facts(report.runtime), "", "Project", _facts(report.project), ""]
    lines.append("Providers")
    for provider in providers:
        mark = "✓" if provider.usable else "·"
        state = "usable here" if provider.usable else "not usable here"
        lines.append(f"{mark} {provider.label}: {state}")
        lines.append(f"    {clean(provider.readiness)}")
        if provider.capabilities:
            lines.append(f"    Capabilities: {', '.join(provider.capabilities)}")
    return "\n".join(lines)


class EnvironmentPane(Pane):
    NAME = "environment"
    TITLE = "Environment"
    KEY = "F8"
    BINDINGS: ClassVar = [Binding("u", "refresh", "Refresh")]

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="diagnostics-box"):
            yield Static("", id="diagnostics", markup=False)
        terminal = Static(TERMINAL_NOTICE, id="terminal", classes="quiet", markup=False)
        terminal.border_title = "Integrated terminal"
        yield terminal

    def on_mount(self) -> None:
        self.refresh_view()

    def primary(self) -> Widget:
        return self.query_one("#diagnostics-box", VerticalScroll)

    def refresh_view(self) -> None:
        self.query_one("#diagnostics", Static).update(
            diagnostics_text(self.controller.environment, self.controller.providers)
        )

    def on_resize(self) -> None:
        """In a short pane the terminal's place shrinks to a line, leaving diagnostics room."""
        short = self.size.height < SHORT_PANE_ROWS
        terminal = self.query_one("#terminal", Static)
        terminal.set_class(short, "short")
        terminal.update(TERMINAL_SHORT_NOTICE if short else TERMINAL_NOTICE)

    def action_refresh(self) -> None:
        self.app.run_worker(
            self.controller.refresh_environment(), group="environment", exclusive=True
        )
