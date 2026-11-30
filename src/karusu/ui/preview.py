"""`python -m karusu.ui.preview`: review the theme and the raven in this terminal.

A design gallery, not the workspace: it shows the state definitions and observes nothing.
"""

from typing import ClassVar

from textual.app import App, ComposeResult
from textual.containers import ItemGrid, VerticalScroll
from textual.widgets import Footer, Static

from karusu.design import STATE_STYLES, TAGLINE, MascotState, SpriteSize
from karusu.ui.mascot import MascotView, wordmark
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
    .quiet {
        color: $text-muted;
    }
    #hero {
        width: 34;
        height: 12;
        margin-top: 1;
    }
    ItemGrid {
        height: auto;
        grid-rows: 9;
        grid-gutter: 1 2;
        margin: 1 0;
    }
    ItemGrid MascotView {
        width: 1fr;
    }
    """
    BINDINGS: ClassVar = [("q", "quit", "Quit")]

    def compose(self) -> ComposeResult:
        with VerticalScroll():
            yield Static(wordmark())
            yield Static(TAGLINE, classes="quiet")
            yield Static(NOTICE, classes="quiet")
            yield MascotView(MascotPresence(MascotState.IDLE, "KARUSU raven"), id="hero")
            with ItemGrid(min_column_width=26):
                for state in MascotState:
                    yield MascotView(
                        MascotPresence(state, state.value),
                        largest=SpriteSize.STANDARD,
                        id=f"state-{state}",
                    )
            yield Static(
                "\n".join(f"{s.symbol} {name}: {s.meaning}" for name, s in STATE_STYLES.items()),
                classes="quiet",
                markup=False,
            )
        yield Footer()

    def on_mount(self) -> None:
        self.register_theme(OBSIDIAN_ROSE)
        self.theme = THEME_NAME


if __name__ == "__main__":
    PreviewApp().run()
