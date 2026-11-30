"""`python -m karusu.ui.preview`: review the theme and mascot candidates in this terminal.

A design gallery, not the workspace: it shows the state definitions and observes nothing.
"""

from typing import ClassVar

from textual.app import App, ComposeResult
from textual.containers import ItemGrid, VerticalScroll
from textual.widgets import Footer, Static

from karusu.design import NAME, SPRITES, STATE_STYLES, TAGLINE, MascotState
from karusu.ui.mascot import MascotView
from karusu.ui.state import MascotPresence
from karusu.ui.theme import OBSIDIAN_ROSE, THEME_NAME

NOTICE = "Design preview: every state is shown as defined. Nothing is running."


class PreviewApp(App[None]):
    CSS = """
    Screen {
        background: $background;
    }
    VerticalScroll {
        padding: 1 2;
    }
    #brand {
        color: $accent;
        text-style: bold;
    }
    .quiet {
        color: $text-muted;
    }
    ItemGrid {
        height: auto;
        grid-rows: 9;
        grid-gutter: 1 2;
        margin-top: 1;
    }
    MascotView {
        width: 1fr;
    }
    """
    BINDINGS: ClassVar = [("c", "candidate", "Switch raven"), ("q", "quit", "Quit")]

    def __init__(self) -> None:
        super().__init__()
        self.candidates = list(SPRITES)

    def compose(self) -> ComposeResult:
        with VerticalScroll():
            yield Static(NAME, id="brand")
            yield Static(TAGLINE, classes="quiet")
            yield Static(NOTICE, classes="quiet")
            yield Static(self._heading(), id="candidate")
            with ItemGrid(min_column_width=22):
                for state in MascotState:
                    yield MascotView(
                        MascotPresence(state, state.value),
                        candidate=self.candidates[0],
                        id=f"state-{state}",
                    )
            yield Static(
                "\n".join(f"{s.symbol} {name}: {s.meaning}" for name, s in STATE_STYLES.items()),
                classes="quiet",
            )
        yield Footer()

    def on_mount(self) -> None:
        self.register_theme(OBSIDIAN_ROSE)
        self.theme = THEME_NAME

    def _heading(self) -> str:
        return f"\n{SPRITES[self.candidates[0]].title}"

    def action_candidate(self) -> None:
        self.candidates.append(self.candidates.pop(0))
        self.query_one("#candidate", Static).update(self._heading())
        for view in self.query(MascotView):
            view.show(view.presence, candidate=self.candidates[0])


if __name__ == "__main__":
    PreviewApp().run()
