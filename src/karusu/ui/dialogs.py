"""Modal dialogs. Cancel is focused first, so no gate is passed by an accidental Enter."""

from collections.abc import Sequence
from typing import ClassVar

from textual.app import ComposeResult
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    Input,
    Label,
    RadioButton,
    RadioSet,
    SelectionList,
    Static,
    TextArea,
)
from textual.widgets.selection_list import Selection

from karusu.domain import (
    DEFAULT_MAX_ATTEMPTS,
    MAX_ATTEMPTS_CEILING,
    ExecutionScope,
    Permission,
    ValidationError,
)
from karusu.ui.text import one_line

_PERMISSIONS = {
    Permission.WRITE_FILES: "Write files",
    Permission.RUN_COMMANDS: "Run commands",
    Permission.NETWORK_ACCESS: "Use the network",
}


def _lines(value: str) -> tuple[str, ...]:
    return tuple(line.strip() for line in value.splitlines() if line.strip())


class Dialog(ModalScreen):
    """A titled box with a scrolling body and a row of buttons. Escape cancels."""

    BINDINGS: ClassVar = [("escape", "cancel", "Cancel"), ("ctrl+s", "confirm", "Confirm")]
    heading = ""
    confirm_label = ""
    cancel_label = "Cancel"
    submit_on_ctrl_s = True
    first_focus = "#cancel"

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static(self.heading, id="dialog-title", markup=False)
            with VerticalScroll(id="dialog-body"):
                yield from self.body()
                yield Static("", id="dialog-error", markup=False)
            with Horizontal(id="dialog-buttons"):
                yield Button(self.cancel_label, id="cancel")
                if self.confirm_label:
                    yield Button(self.confirm_label, id="confirm", variant="primary")

    def body(self) -> ComposeResult:
        yield from ()

    def on_mount(self) -> None:
        self.query_one(self.first_focus).focus()

    def result(self) -> object:
        """What confirming returns. Raise `ValidationError` to keep the dialog open."""
        return True

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        if event.button.id == "confirm":
            self._submit()
        elif event.button.id == "cancel":
            self.action_cancel()

    def _submit(self) -> None:
        try:
            value = self.result()
        except ValidationError as error:
            self.query_one("#dialog-error", Static).update(f"! {error}")
            return
        self.dismiss(value)

    def action_confirm(self) -> None:
        if self.confirm_label and self.submit_on_ctrl_s:
            self._submit()

    def action_cancel(self) -> None:
        self.dismiss(None)


class TextDialog(Dialog):
    """Read-only text: help, a file preview."""

    cancel_label = "Close"

    def __init__(self, heading: str, text: str) -> None:
        super().__init__()
        self.heading, self.text = heading, text

    def body(self) -> ComposeResult:
        yield Static(self.text, markup=False)


class GateDialog(Dialog):
    """A human decision about exactly what is shown. Returns the reference to record, or an
    empty string where nothing is recorded with the decision.

    Ctrl+S does not confirm: a gate takes a deliberate move to its button.
    """

    submit_on_ctrl_s = False

    def __init__(
        self, heading: str, text: str, confirm_label: str, default_note: str | None
    ) -> None:
        super().__init__()
        self.heading, self.text = heading, text
        self.confirm_label, self.default_note = confirm_label, default_note

    def body(self) -> ComposeResult:
        yield Static(self.text, markup=False)
        if self.default_note is not None:
            yield Label("Reference recorded with your decision")
            yield Input(self.default_note, id="note", max_length=500)

    def result(self) -> str:
        if self.default_note is None:
            return ""
        note = self.query_one("#note", Input).value.strip()
        if not note:
            raise ValidationError("enter a reference for the record")
        return note


class RecordDialog(Dialog):
    """A new requirement or decision. Returns (is_decision, statement, rationale)."""

    heading = "New engineering record"
    confirm_label = "Add"
    first_focus = "#statement"

    def __init__(self, statement: str = "") -> None:
        super().__init__()
        self.statement = statement

    def body(self) -> ComposeResult:
        with RadioSet(id="kind"):
            yield RadioButton("Requirement", value=True)
            yield RadioButton("Decision")
        yield Label("Statement")
        yield TextArea(self.statement, id="statement")
        yield Label("Rationale (decisions only)")
        yield TextArea(id="rationale")

    def result(self) -> tuple[bool, str, str]:
        statement = self.query_one("#statement", TextArea).text.strip()
        if not statement:
            raise ValidationError("a statement is required")
        decision = self.query_one("#kind", RadioSet).pressed_index == 1
        return decision, statement, self.query_one("#rationale", TextArea).text.strip()


class RecordStatusDialog(ModalScreen):
    """Accept or reject a proposed record. Returns "accepted", "rejected" or None."""

    BINDINGS: ClassVar = [("escape", "dismiss(None)", "Close")]

    def __init__(self, text: str, choices: Sequence[str]) -> None:
        super().__init__()
        self.text, self.choices = text, choices

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static("Engineering record", id="dialog-title")
            with VerticalScroll(id="dialog-body"):
                yield Static(self.text, markup=False)
            with Horizontal(id="dialog-buttons"):
                yield Button("Close", id="close")
                if "accepted" in self.choices:
                    yield Button("Accept record", id="accepted", variant="primary")
                if "rejected" in self.choices:
                    yield Button("Reject record", id="rejected")

    def on_mount(self) -> None:
        self.query_one("#close", Button).focus()

    def on_button_pressed(self, event: Button.Pressed) -> None:
        event.stop()
        self.dismiss(None if event.button.id == "close" else event.button.id)


class ProposalDialog(Dialog):
    """Draft a bounded mission. Returns (title, scope)."""

    heading = "Mission proposal"
    confirm_label = "Create proposal"
    first_focus = "#title"

    def __init__(self, task: str, requirements: Sequence[tuple[str, str]] = ()) -> None:
        super().__init__()
        self.draft, self.requirements = task.strip(), requirements

    def body(self) -> ComposeResult:
        yield Static(
            "Proposing authorizes nothing. You approve the scope separately.", classes="quiet"
        )
        yield Label("Title")
        yield Input(one_line(self.draft, 80), id="title", max_length=200)
        yield Label("Objective")
        yield TextArea(self.draft[:2000], id="objective")
        yield Label("Acceptance criteria, one per line (required)")
        yield TextArea(id="criteria")
        yield Label("Exclusions, one per line")
        yield TextArea(id="exclusions", classes="short")
        yield Label("Constraints, one per line")
        yield TextArea(id="constraints", classes="short")
        yield Label("Allowed paths, one per line (declared, not enforced)")
        yield TextArea(id="paths", classes="short")
        if self.requirements:
            yield Label("Requirements this scope relies on")
            yield SelectionList(
                *(Selection(Content(label), record_id) for record_id, label in self.requirements),
                id="requirements",
            )
        yield Label("Permissions (none selected means read-only)")
        yield SelectionList(
            *(Selection(label, value) for value, label in _PERMISSIONS.items()), id="permissions"
        )
        yield Label(f"Attempts allowed (1 to {MAX_ATTEMPTS_CEILING})")
        yield Input(str(DEFAULT_MAX_ATTEMPTS), id="attempts", type="integer", max_length=2)

    def result(self) -> tuple[str, ExecutionScope]:
        def text(name: str) -> str:
            return self.query_one(f"#{name}", TextArea).text

        title = self.query_one("#title", Input).value.strip()
        if not title:
            raise ValidationError("a title is required")
        attempts = self.query_one("#attempts", Input).value
        if not attempts.isdecimal():
            raise ValidationError("attempts must be a whole number")
        required = self.query("#requirements")
        scope = ExecutionScope(
            objective=text("objective").strip(),
            acceptance_criteria=_lines(text("criteria")),
            exclusions=_lines(text("exclusions")),
            constraints=_lines(text("constraints")),
            allowed_paths=_lines(text("paths")),
            requirement_ids=tuple(required.first().selected) if required else (),
            permissions=tuple(self.query_one("#permissions", SelectionList).selected),
            max_attempts=int(attempts),
        )
        return title, scope


class RunDialog(Dialog):
    """Choose what planning hands to execution. Returns (record_ids, brief)."""

    heading = "Start a simulated run"
    confirm_label = "Start simulated run"

    def __init__(self, items: Sequence[tuple[str, str]], scenario: str) -> None:
        super().__init__()
        self.items, self.scenario = items, scenario

    def body(self) -> ComposeResult:
        yield Static(
            f"SIMULATED. No model is called and nothing changes. Outcome: {self.scenario}.",
            classes="quiet",
        )
        yield Label("Context to transfer from planning (nothing is shared unless selected)")
        if self.items:
            yield SelectionList(
                *(Selection(Content(label), record_id) for record_id, label in self.items),
                id="items",
            )
        else:
            yield Static("  No records or documents yet.", classes="quiet")
        yield Label("Handover note (optional)")
        yield TextArea(id="brief", classes="short")

    def result(self) -> tuple[tuple[str, ...], str]:
        found = self.query("#items")
        selected = tuple(found.first().selected) if found else ()
        return selected, self.query_one("#brief", TextArea).text.strip()
