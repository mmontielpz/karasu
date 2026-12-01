"""Planning: the conversation first, with engineering context one step away."""

from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import VerticalScroll
from textual.content import Content
from textual.widget import Widget
from textual.widgets import Collapsible, OptionList, Static
from textual.widgets.option_list import Option

from karusu.app import exact_text
from karusu.domain import (
    MAX_MESSAGE_CHARS,
    RECORD_TRANSITIONS,
    ActorKind,
    Decision,
    Message,
    RecordStatus,
    Requirement,
    ValidationError,
)
from karusu.ui.dialogs import (
    ProposalDialog,
    RecordDialog,
    RecordStatusDialog,
    ReviewDialog,
)
from karusu.ui.panes.base import Pane
from karusu.ui.text import clean, one_line
from karusu.ui.timeline import Composer, RequestCard

UNCONFIRMED_SHORT = "Live requests blocked. Ctrl+T checks processes."

EMPTY = "No requests yet."


class PlanningPane(Pane):
    NAME = "planning"
    TITLE = "Planning"
    KEY = "F6"
    # Only what applies now is offered in the footer; every key is listed in Help.
    BINDINGS: ClassVar = [
        Binding("ctrl+s", "send", "Send", key_display="Enter"),
        Binding("ctrl+j", "newline", "Line"),
        Binding("escape", "cancel", "Cancel", key_display="Esc"),
        Binding("ctrl+t", "check", "Check processes"),
        Binding("ctrl+t", "abandon", "Abandon"),
        Binding("ctrl+t", "stop", "Stop", show=False),
        Binding("ctrl+o", "planner", "Planner"),
        Binding("ctrl+n", "propose", "Propose mission", show=False),
        Binding("ctrl+r", "record", "Add record", show=False),
    ]

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="history"):
            yield Static(EMPTY, id="empty", classes="quiet")
            yield Static("", id="partial", classes="message agent", markup=False)
        yield Static("", id="planning-status", classes="status", markup=False)
        with Collapsible(title="Engineering context", id="context"):
            yield OptionList(id="records")
        yield Composer(id="message", placeholder="Describe a task")

    def on_mount(self) -> None:
        self._shown: dict[str, tuple[tuple, Widget]] = {}
        self._records: tuple[str, ...] = ()
        self.set_interval(1.0, self._tick)
        self.refresh_view()

    def _tick(self) -> None:
        if not self.controller.closed and self.controller.planning_busy:
            self.refresh_view()

    def primary(self) -> Widget:
        return self.query_one("#message", Composer)

    def on_composer_submitted(self, event: Composer.Submitted) -> None:
        event.stop()
        if not self.controller.planning_busy:
            self.action_send()

    def refresh_view(self) -> None:
        self._show_timeline()
        busy = self.controller.planning_busy
        planner = self.controller.planner
        partial = self.query_one("#partial", Static)
        partial.display = busy and bool(self.controller.planning_partial)
        if partial.display:
            partial.update(f"{planner.label}\n{clean(self.controller.planning_partial)}▌")
        line = self.query_one("#planning-status", Static)
        status = self._status()
        line.update(status)
        line.display = bool(status)
        self._show_context()
        self.refresh_bindings()

    def _status(self) -> str:
        """Readiness, a running hint or a block, and the next action. Never an outcome."""
        controller = self.controller
        planner = controller.planner
        if controller.planning_busy:
            return "Running. Esc cancels."
        if controller.cleanup_blocked:
            return f"! {UNCONFIRMED_SHORT}"
        if controller.unfinished_planning_run() is not None:
            return "! Unfinished request. Ctrl+T abandons it."
        if not planner.live:
            return ""
        if controller.planner_ready:
            return f"{planner.label} ready · each send is confirmed"
        lines = [f"{planner.label} not ready: {clean(controller.planner_readiness)}"]
        if planner.sign_in:
            lines.append(f"Next, in a terminal:\n{planner.sign_in}")
        lines.append("Then Ctrl+O twice checks again.")
        return "\n".join(lines)

    def _show_timeline(self) -> None:
        """Mount what is new and replace what changed; the rest keeps its open details."""
        history = self.query_one("#history", VerticalScroll)
        partial = self.query_one("#partial", Static)
        grew = False
        for entry in self.controller.timeline():
            signature = (
                entry.state,
                entry.message.id if entry.message else None,
                entry.facts.get("cleanup"),
            )
            known = self._shown.get(entry.key)
            if known and known[0] == signature:
                continue
            said = entry.run is None and entry.message
            widget = self._bubble(entry.message) if said else RequestCard(entry)
            history.mount(widget, before=known[1] if known else partial)
            if known:
                known[1].remove()
            self._shown[entry.key] = (signature, widget)
            grew = True
        if grew:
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
        section = self.query_one("#context", Collapsible)
        section.display = bool(entries)  # Shown only when it holds something.
        section.title = (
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
        controller = self.controller
        busy = controller.planning_busy
        typing = isinstance(self.app.focused, Composer)
        if action in ("stop", "cancel"):
            return busy
        if action == "check":
            return not busy and controller.cleanup_blocked
        if action == "abandon":
            stale = controller.unfinished_planning_run() is not None
            return not busy and not controller.cleanup_blocked and stale
        if action == "send":
            if busy or not typing or controller.unfinished_planning_run() is not None:
                return False
            live = controller.planner.live
            return not live or (controller.planner_ready and not controller.cleanup_blocked)
        if action == "newline":
            return typing and not busy
        if action == "planner":
            return not busy and len(controller.planners) > 1
        return True

    def action_send(self) -> None:
        box = self.query_one("#message", Composer)
        text = box.text.strip()
        if not text:
            return
        if len(text) > MAX_MESSAGE_CHARS:
            self.app.notify(f"Messages are limited to {MAX_MESSAGE_CHARS} characters.")
            return
        if self.controller.unfinished_planning_run() is not None:
            self.app.notify("Abandon the unfinished request first (Ctrl+T).", severity="warning")
            return
        planner = self.controller.planner
        if not planner.live:
            if self.attempt(lambda: self.controller.send(text)):
                box.clear()
            return
        if not self.controller.planner_ready:
            self.app.notify(f"{planner.label} is not ready.", severity="warning", markup=False)
            return
        try:
            text = exact_text(text)  # What is shown next is what would be sent.
        except ValidationError as error:
            self.app.notify(str(error), severity="error", markup=False)
            return
        shown = self.controller.confirm(text)  # Bound to what the gate is about to show.

        def decided(send: bool | None) -> None:
            if not send or self.controller.planner is not planner:
                return
            confirmation = self.controller.decided(shown)
            if self.attempt(lambda: self.controller.send(text, confirmation)):
                box.clear()

        gate = ReviewDialog(planner.label, planner.summary, text, planner.details)
        self.app.push_screen(gate, decided)

    def action_newline(self) -> None:
        self.query_one("#message", Composer).insert("\n")

    def action_planner(self) -> None:
        self.attempt(self.controller.next_planner)

    def action_stop(self) -> None:
        self.controller.stop_planning()

    action_cancel = action_stop

    def action_abandon(self) -> None:
        if stale := self.controller.unfinished_planning_run():
            self.attempt(lambda: self.controller.abandon_run(stale.id))

    def action_check(self) -> None:
        self.attempt(self._check_processes)

    def _check_processes(self) -> None:
        result = self.controller.verify_cleanup()
        if result.unknown:
            said = "Processes could not be examined. Live requests stay blocked."
        elif result.found:
            listed = " ".join(map(str, result.found[:8]))
            said = f"Still running: PID {listed}. Live requests stay blocked."
        else:
            said = "No KARUSU sandbox process found. The block is lifted."
        severity = "warning" if result.remaining else "information"
        self.app.notify(said, severity=severity, markup=False)

    def action_record(self) -> None:
        draft = self.query_one("#message", Composer).text.strip()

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
        draft = self.query_one("#message", Composer).text.strip()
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
