"""The mascot as a small, still Textual widget that fits whatever space it is given."""

from textual.color import Color
from textual.content import Content
from textual.style import Style
from textual.widget import Widget

from karusu.design import NAME, PIXEL_COLORS, ColorDepth, SpriteSize, render_mascot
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
                name: Color.parse(PIXEL_COLORS[token])
                for name, token in (("foreground", cell.fg), ("background", cell.bg))
                if token is not None
            }
            parts.append((cell.char, Style(**colors)) if colors else cell.char)
    return Content.assemble(*parts)


def wordmark() -> Content:
    """The brand's `< KARUSU >` in terminal text, brackets in rose."""
    rose = Style(foreground=Color.parse(PIXEL_COLORS["accent"]), bold=True)
    name = Style(foreground=Color.parse(PIXEL_COLORS["text"]), bold=True)
    return Content.assemble(("<", rose), " ", (NAME, name), " ", (">", rose))


class MascotView(Widget):
    """Shows one presence. It changes only when told to; it never animates."""

    DEFAULT_CSS = """
    MascotView {
        width: 26;
        height: 9;
    }
    """

    def __init__(
        self,
        presence: MascotPresence | None = None,
        *,
        largest: SpriteSize = SpriteSize.LARGE,
        id: str | None = None,
        classes: str | None = None,
    ) -> None:
        super().__init__(id=id, classes=classes)
        self.presence = presence or observe()
        self.largest = largest

    def show(self, presence: MascotPresence) -> None:
        self.presence = presence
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
                largest=self.largest,
            )
        )
