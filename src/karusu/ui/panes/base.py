"""What the four workspace panes share."""

from collections.abc import Callable

from textual.containers import Vertical
from textual.widget import Widget

from karusu.app import EXPECTED_ERRORS, WorkspaceController
from karusu.ui.text import clean


class Pane(Vertical):
    """One workspace capability. It is mounted once and only shown or hidden, so its state,
    such as typed text, selection and scroll position, survives every layout change.
    """

    NAME = ""
    TITLE = ""
    KEY = ""

    def __init__(self, controller: WorkspaceController) -> None:
        super().__init__(id=f"pane-{self.NAME}", classes="pane")
        self.controller = controller
        self.border_title = f"{self.TITLE} · {self.KEY}"

    def primary(self) -> Widget:
        """Where focus lands when the pane is chosen."""
        raise NotImplementedError

    def refresh_view(self) -> None:
        raise NotImplementedError

    def on_descendant_focus(self) -> None:
        self.app.pane_focused(self.NAME)

    def attempt(self, action: Callable[[], object]) -> bool:
        """Do something the domain may refuse, and say why if it does."""
        try:
            action()
        except EXPECTED_ERRORS as error:
            self.app.notify(clean(str(error)), severity="error", markup=False)
            return False
        return True
