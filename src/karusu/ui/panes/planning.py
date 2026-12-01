"""Planning: the conversation first, with engineering context one step away."""

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.content import Content
from textual.widget import Widget
from textual.widgets import Collapsible, OptionList, Static, TextArea
from textual.widgets.option_list import Option

from karusu.domain import (
    MAX_MESSAGE_CHARS,
    RECORD_TRANSITIONS,
    ActorKind,
    Decision,
    Message,
    RecordStatus,
    Requirement,
)
from karusu.ui.dialogs import GateDialog, ProposalDialog, RecordDialog, RecordStatusDialog
from karusu.ui.panes.base import Pane
from karusu.ui.text import clean, one_line

EMPTY = (
    "Describe an engineering task below.\n"
    "Replies are simulated unless a live planner is enabled and chosen (Ctrl+O). The "
    "conversation is saved on this machine."
)


class PlanningPane(Pane):
    NAME = "planning"
    TITLE = "Planning"
    KEY = "F6"
    BINDINGS: ClassVar = [
        Binding("ctrl+s", "send", "Send"),
        Binding("ctrl+n", "propose", "Propose mission"),
        Binding("ctrl+r", "record", "Add record"),
        Binding("ctrl+t", "stop", "Stop reply"),
        Binding("ctrl+o", "planner", "Planner"),
    ]

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="history"):
            yield Static(EMPTY, id="empty", classes="quiet")
            yield Static("", id="partial", classes="message agent", markup=False)
        yield Static("", id="planning-status", classes="status", markup=False)
        with Collapsible(title="Engineering context", id="context"):
            yield OptionList(id="records")
        yield TextArea(id="message", placeholder="Describe an engineering task…")

    def on_mount(self) -> None:
        self._last_sequence = 0
        self._records: tuple[str, ...] = ()
        self.refresh_view()

    def primary(self) -> Widget:
        return self.query_one("#message", TextArea)

    def refresh_view(self) -> None:
        self._show_messages()
        busy = self.controller.planning_busy
        planner = self.controller.planner
        partial = self.query_one("#partial", Static)
        partial.display = busy
        if busy:
            shown = clean(self.controller.planning_partial)
            partial.update(f"{planner.label}\n{shown}▌")
            self.query_one("#history").scroll_end(animate=False)
        stale = self.controller.unfinished_planning_run()
        status = ""
        if busy and planner.live:
            status = (
                "… Waiting for a live reply. It is shown only once it is complete and valid. "
                "Ctrl+T cancels."
            )
        elif busy:
            status = "… Receiving a simulated reply. Ctrl+T stops it."
        elif stale is not None:
            status = "! An earlier reply never finished. Press Ctrl+T to abandon it."
        else:
            status = self._planner_status()
        line = self.query_one("#planning-status", Static)
        line.update(status)
        line.display = bool(status)
        self._show_context()
        self.refresh_bindings()

    def _planner_status(self) -> str:
        controller = self.controller
        planner = controller.planner
        lines = []
        if planner.live:
            state = "ready" if controller.planner_ready else "not ready"
            lines.append(f"LIVE {planner.label}: {state}. {clean(controller.planner_readiness)}")
            if not controller.planner_ready and planner.sign_in:
                lines.append(f"Sign in from a terminal, then choose it again:\n{planner.sign_in}")
        if controller.planning_outcome:
            lines.append(controller.planning_outcome)
        return "\n".join(lines)

    def _show_messages(self) -> None:
        new = self.controller.messages(after=self._last_sequence)
        if not new:
            return
        history = self.query_one("#history", VerticalScroll)
        history.mount_all(
            [self._bubble(message) for message in new], before=self.query_one("#partial")
        )
        self._last_sequence = new[-1].sequence
        self.query_one("#empty").display = False
        history.scroll_end(animate=False)

    def _bubble(self, message: Message) -> Static:
        human = message.author is ActorKind.HUMAN
        speaker = "You" if human else self.controller.speaker(message)
        return Static(
            f"{speaker}\n{clean(message.content)}",
            classes=f"message {'human' if human else 'agent'}",
            markup=False,
        )

    def _show_context(self) -> None:
        records = self.controller.records()
        documents = self.controller.documents()
        entries = [
            (
                record.id,
                f"[{record.status}] "
                f"{'decision' if isinstance(record, Decision) else 'requirement'}: "
                f"{one_line(record.statement, 80)}",
            )
            for record in records
        ]
        entries += [
            (
                document.id,
                f"[{'current' if current else 'changed'}] document: {one_line(document.path, 80)}",
            )
            for document, current in documents
        ]
        counts = (
            sum(isinstance(r, Requirement) for r in records),
            sum(isinstance(r, Decision) for r in records),
            len(documents),
        )
        self.query_one("#context", Collapsible).title = (
            f"Engineering context · {counts[0]} requirement(s), {counts[1]} decision(s), "
            f"{counts[2]} document(s)"
        )
        signature = tuple(label for _, label in entries)
        if signature != self._records:
            self._records = signature
            options = self.query_one("#records", OptionList)
            highlighted = options.highlighted
            options.clear_options()
            options.add_options(
                [Option(Content(label), id=record_id) for record_id, label in entries]
                or [Option("None yet. Ctrl+R adds a requirement or decision.", disabled=True)]
            )
            if highlighted is not None and highlighted < options.option_count:
                options.highlighted = highlighted

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool:
        busy = self.controller.planning_busy
        if action == "stop":
            return busy or self.controller.unfinished_planning_run() is not None
        if action == "send":
            return not busy
        if action == "planner":
            return not busy and len(self.controller.planners) > 1
        return True

    def action_send(self) -> None:
        box = self.query_one("#message", TextArea)
        text = box.text.strip()
        if not text:
            return
        if len(text) > MAX_MESSAGE_CHARS:
            self.app.notify(f"Messages are limited to {MAX_MESSAGE_CHARS} characters.")
            return
        if self.controller.unfinished_planning_run() is not None:
            self.app.notify("Abandon the unfinished reply first (Ctrl+T).", severity="warning")
            return
        planner = self.controller.planner
        if not planner.live:
            if self.attempt(lambda: self.controller.send(text)):
                box.clear()
            return
        if not self.controller.planner_ready:
            self.app.notify(f"{planner.label} is not ready.", severity="warning", markup=False)
            return

        def confirmed(reference: str | None) -> None:
            if reference is None or self.controller.planner is not planner:
                return
            if self.attempt(lambda: self.controller.send(text)):
                box.clear()

        notice = (
            f"LIVE request to {planner.label}.\n\n{planner.disclosure}\n\nYour text:\n{clean(text)}"
        )
        self.app.push_screen(
            GateDialog("Send this planning request?", notice, "Send request", None), confirmed
        )

    def action_planner(self) -> None:
        self.attempt(self.controller.next_planner)

    def action_stop(self) -> None:
        stale = self.controller.unfinished_planning_run()
        if stale is None:
            self.controller.stop_planning()
        else:
            self.attempt(lambda: self.controller.abandon_run(stale.id))

    def action_record(self) -> None:
        draft = self.query_one("#message", TextArea).text.strip()

        def done(value: tuple[bool, str, str] | None) -> None:
            if value is None:
                return
            decision, statement, rationale = value
            self.attempt(
                lambda: (
                    self.controller.add_decision(statement, rationale)
                    if decision
                    else self.controller.add_requirement(statement)
                )
            )

        self.app.push_screen(RecordDialog(draft), done)

    def action_propose(self) -> None:
        """Prefill from the draft, else from the latest thing the person said."""
        draft = self.query_one("#message", TextArea).text.strip()
        if not draft:
            said = [m for m in self.controller.messages() if m.author is ActorKind.HUMAN]
            draft = said[-1].content if said else ""
        requirements = [
            (record.id, f"[{record.status}] {one_line(record.statement, 70)}")
            for record in self.controller.records()
            if isinstance(record, Requirement)
            and record.status in (RecordStatus.PROPOSED, RecordStatus.ACCEPTED)
        ]

        def done(value: tuple | None) -> None:
            if value is None:
                return
            title, scope = value
            if self.attempt(lambda: self.controller.propose_mission(title, scope)):
                self.app.notify("Proposal created. Authorize it in Execution (F5).", markup=False)

        self.app.push_screen(ProposalDialog(draft, requirements), done)

    def on_option_list_option_selected(self, event: OptionList.OptionSelected) -> None:
        event.stop()
        record = next((r for r in self.controller.records() if r.id == event.option.id), None)
        if record is None:
            return
        allowed = RECORD_TRANSITIONS[record.status] - {RecordStatus.SUPERSEDED}
        text = f"{record.id}\nStatus: {record.status}\n\n{clean(record.statement)}"
        if isinstance(record, Decision) and record.rationale:
            text += f"\n\nRationale: {clean(record.rationale)}"
        if RecordStatus.REJECTED in allowed:
            text += "\n\nRejecting a requirement revokes missions that rely on it."

        def done(status: str | None) -> None:
            if status:
                self.attempt(lambda: self.controller.move_record(record.id, RecordStatus(status)))

        self.app.push_screen(RecordStatusDialog(text, tuple(allowed)), done)
