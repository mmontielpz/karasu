"""Modal dialogs. Cancel is focused first, so no gate is passed by an accidental Enter."""

from collections.abc import Sequence
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.message import Message
from textual.screen import ModalScreen
from textual.widgets import (
    Button,
    Checkbox,
    Collapsible,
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


class _ReviewBody(VerticalScroll):
    """Scrolls without animation, and says when the view moves."""

    class Moved(Message):
        pass

    def watch_scroll_y(self, old: float, new: float) -> None:
        super().watch_scroll_y(old, new)
        self.post_message(self.Moved())


class ReviewDialog(Dialog):
    """The gate for a live request. Sending needs every line of the required content to have
    been on screen, then an explicit act. That records a decision, not comprehension.

    Returns True to send. A change of size or content starts the review again.
    """

    BINDINGS: ClassVar = [
        Binding("pagedown", "read(1)", "Read on", key_display="PgDn", priority=True),
        Binding("pageup", "read(-1)", "Back", show=False, priority=True),
    ]
    confirm_label = "Send"
    submit_on_ctrl_s = False

    def __init__(self, provider: str, summary: str, text: str, details: str) -> None:
        super().__init__()
        self.heading = f"Send to {provider}?"
        self.summary, self.text, self.details = summary, text, details
        self._shown: set[int] = set()  # Rows of the content that have been in view.
        self._layout: tuple[int, ...] = (0,)  # Terminal size, view height, content height.

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog"):
            yield Static(self.heading, id="dialog-title", markup=False)
            with _ReviewBody(id="dialog-body"):
                yield Static(self.summary, id="review-summary", markup=False)
                yield Static(f"Your text:\n{self.text}", id="review-text", markup=False)
                yield Collapsible(
                    Static(self.details, markup=False), title="Exact wording, with what is added"
                )
            yield Static("", id="dialog-error", markup=False)
            with Horizontal(id="dialog-buttons"):
                yield Button(self.cancel_label, id="cancel")
                yield Checkbox("Not reviewed", id="reviewed", disabled=True, compact=True)
                yield Button(self.confirm_label, id="confirm", variant="primary", disabled=True)

    def on_mount(self) -> None:
        super().on_mount()
        self.set_interval(0.1, self._observe)  # Layout settles after mounting and resizing.
        self.call_after_refresh(self._observe)

    def on__review_body_moved(self) -> None:
        self._observe()

    def _observe(self) -> None:
        body = self.query_one("#dialog-body", _ReviewBody)
        height, total = body.scrollable_content_region.height, body.virtual_size.height
        layout = (*self.app.size, height, total)
        if layout != self._layout:  # Resized or changed: review again.
            self._layout, self._shown = layout, set()
            self.query_one("#reviewed", Checkbox).value = False
        if not self.is_current or height <= 0 or total <= 0:
            return
        top = int(body.scroll_y)
        self._shown.update(range(top, top + height))
        self._update()

    @property
    def complete(self) -> bool:
        total = self._layout[-1]
        return total > 0 and self._shown.issuperset(range(total))

    def _update(self) -> None:
        box = self.query_one("#reviewed", Checkbox)
        box.disabled = not self.complete
        self.query_one("#confirm", Button).disabled = not (self.complete and box.value)
        self.query_one("#dialog-error", Static).update(
            "" if self.complete else "PgDn reads on. Send needs the whole text shown."
        )

    def on_checkbox_changed(self, event: Checkbox.Changed) -> None:
        # In words, since the mark alone differs only by color.
        event.checkbox.label = "Reviewed" if event.value else "Not reviewed"
        self._update()

    def action_read(self, direction: int) -> None:
        body = self.query_one("#dialog-body", _ReviewBody)
        step = max(1, body.scrollable_content_region.height)
        body.scroll_to(y=body.scroll_y + direction * step, animate=False, force=True)

    def result(self) -> bool:
        if not (self.complete and self.query_one("#reviewed", Checkbox).value):
            raise ValidationError("review the whole request first")
        return True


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
