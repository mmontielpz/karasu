"""The mascot as a small, still Textual widget that fits whatever space it is given."""

from textual.color import Color
from textual.content import Content
from textual.style import Style
from textual.widget import Widget

from karusu.design import COLORS, DEFAULT_CANDIDATE, ColorDepth, render_mascot
from karusu.design.terminal import Line
from karusu.ui.state import MascotPresence, observe


def to_content(lines: tuple[Line, ...]) -> Content:
    """Terminal cells as Textual content. The text is never parsed as markup."""
    parts: list[str | tuple[str, Style]] = []
    for index, line in enumerate(lines):
        if index:
            parts.append("\n")
        for cell in line:
            colors = {
                name: Color.parse(COLORS[token])
                for name, token in (("foreground", cell.fg), ("background", cell.bg))
                if token is not None
            }
            parts.append((cell.char, Style(**colors)) if colors else cell.char)
    return Content.assemble(*parts)


class MascotView(Widget):
    """Shows one presence. It changes only when told to; it never animates."""

    DEFAULT_CSS = """
    MascotView {
        width: 22;
        height: 9;
    }
    """

    def __init__(
        self,
        presence: MascotPresence | None = None,
        *,
        candidate: str = DEFAULT_CANDIDATE,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        super().__init__(id=id, classes=classes)
        self.presence = presence or observe()
        self.candidate = candidate

    def show(self, presence: MascotPresence, *, candidate: str | None = None) -> None:
        self.presence = presence
        self.candidate = candidate or self.candidate
        self.refresh()

    def render(self) -> Content:
        console = self.app.console
        limited = self.app.no_color or console.color_system not in ("truecolor", "256")
        return to_content(
            render_mascot(
                self.presence.state,
                self.presence.caption,
                width=self.size.width,
                height=self.size.height,
                depth=ColorDepth.NONE if limited else ColorDepth.TRUECOLOR,
                unicode=console.encoding.lower().startswith("utf"),
                candidate=self.candidate,
            )
        )
