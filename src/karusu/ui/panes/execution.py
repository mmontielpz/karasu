"""Execution: where the mission stands, the human gates, and what actually happened."""

import json
from collections.abc import Callable
from datetime import UTC, datetime
from typing import ClassVar

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, VerticalScroll
from textual.content import Content
from textual.widget import Widget
from textual.widgets import Collapsible, OptionList, Static
from textual.widgets.option_list import Option

from karusu.app import Action, Condition, ExecutionView, Scenario
from karusu.design import SpriteSize
from karusu.dispatch import StreamEventKind
from karusu.domain import ContextItemKind, EventKind, ExecutionScope, Mission
from karusu.ui.dialogs import GateDialog, RunDialog
from karusu.ui.mascot import MascotView
from karusu.ui.panes.base import Pane
from karusu.ui.state import observe
from karusu.ui.text import bullets, clean, clock, one_line
from karusu.ui.timeline import activity_text as planning_facts
from karusu.ui.timeline import details_text, earlier_text

# Condition: symbol, theme color. Each differs by symbol and word, never by color alone.
CONDITIONS = {
    Condition.IDLE: ("·", "text-muted"),
    Condition.DRAFT: ("○", "text-muted"),
    Condition.WAITING: ("?", "warning"),
    Condition.READY: ("▷", "accent"),
    Condition.RUNNING: ("…", "accent"),
    Condition.BLOCKED: ("■", "warning"),
    Condition.ERROR: ("!", "error"),
    Condition.ACCEPTED: ("✓", "success"),
    Condition.REJECTED: ("✗", "text-muted"),
    Condition.CANCELLED: ("—", "text-muted"),
}


RAVEN_CELLS = 36
SHORT_PANE_ROWS = 24


def exact(values: tuple[str, ...], empty: str) -> list[str]:
    """Each value as an escaped string, so nothing shown differs from what is approved."""
    return [f"  {json.dumps(value)}" for value in values] or [f"  {empty}"]


def verification_lines(scope: ExecutionScope) -> list[str]:
    command = scope.check_command
    return [
        "Restriction: protected paths (any change blocks)",
        *exact(scope.protected_paths, "none"),
        "Permission: sensitive files that MAY change",
        *exact(scope.allowed_sensitive_paths, "none"),
        "Permission: ignored files that MAY appear",
        *exact(scope.ignorable_paths, "none"),
        "Check command, run on this computer (program, then each argument)",
        *exact(command, "none"),
        *([f"  program SHA-256 {scope.check_program_sha256}"] if command else []),
    ]


def scope_text(mission: Mission, attempts_used: int) -> str:
    scope = mission.scope
    permissions = ", ".join(p.value.replace("_", " ") for p in scope.permissions)
    lines = [
        f"Mission: {clean(mission.title)}",
        f"Scope revision {scope.revision}",
        "",
        "Objective",
        f"  {clean(scope.objective)}",
        "Acceptance criteria",
        bullets(scope.acceptance_criteria),
        "Exclusions",
        bullets(scope.exclusions),
        "Constraints",
        bullets(scope.constraints),
        "Allowed paths (declared, not enforced)",
        bullets(scope.allowed_paths, "not restricted by the scope"),
        *verification_lines(scope),
        "Relies on requirements",
        bullets(scope.requirement_ids),
        f"Permissions: {permissions or 'none (read-only)'}",
        f"Attempts: {attempts_used} used of {scope.max_attempts}",
    ]
    if mission.approval:
        lines.append(
            f"Authorized by {mission.approval.actor.name}: {clean(mission.approval.reference)}"
        )
    return "\n".join(lines)


def result_text(view: ExecutionView) -> str:
    """The result and its evidence, from records only."""
    mission, run = view.mission, view.run
    if mission is None:
        return "No mission selected."
    lines = []
    if mission.report:
        report = mission.report
        lines += [
            f"Reported outcome: {report.outcome.value.upper()} (technical result, not acceptance)",
            f"  {clean(report.summary)}",
            f"Result revision: {report.result_revision}",
        ]
    else:
        lines.append("No result has been reported.")
    if mission.acceptance:
        lines.append(
            f"Your decision: {mission.status.value} — {clean(mission.acceptance.reference)}"
        )
    if run:
        error = f" ({run.error.value.replace('_', ' ')})" if run.error else ""
        lines += [
            "",
            f"Latest run: {run.id}",
            f"  Status: {run.status.value.replace('_', ' ')}{error}",
            f"  Started {clock(run.started_at)}"
            + (f", finished {clock(run.finished_at)}" if run.finished_at else ", not finished"),
            "  Usage: not reported" if run.usage is None else f"  Usage: {run.usage}",
        ]
    evidence = [
        event
        for event in view.history
        if event.kind in (EventKind.CHECK, EventKind.CONTEXT_TRANSFERRED)
    ]
    lines += ["", "Evidence references"]
    if not evidence:
        lines.append("  none")
    for event in evidence[-12:]:
        lines.append(f"  {event.id}\n    {clean(event.summary)}")
        facts = event.attributes
        if "head" in facts:
            lines.append(
                f"    HEAD {str(facts['head'])[:12]}, {facts['changed_files']} changed file(s)"
            )
        if "item_count" in facts:
            lines.append(
                f"    {facts['transfer_id']}: {facts['item_count']} item(s), "
                f"{facts['size_bytes']} bytes"
            )
    return "\n".join(lines)


def activity_text(view: ExecutionView) -> str:
    """Recorded events, then this session's unsaved provider text."""
    lines = []
    for event in view.history:
        mark = "!" if event.kind is EventKind.ERROR else "·"
        detail = ""
        if event.kind is EventKind.RUN_FINISHED and "error" in event.attributes:
            detail = f" ({str(event.attributes['error']).replace('_', ' ')})"
        lines.append(f"{clock(event.occurred_at)} {mark} {clean(event.summary)}{detail}")
    said = [item for item in view.stream if item.kind is StreamEventKind.TEXT]
    if said:
        lines.append("— Provider text from the latest run here (not saved) —")
        lines += [f"  #{item.sequence} {one_line(item.text)}" for item in said]
    return "\n".join(lines) or "Nothing has happened yet."


class ExecutionPane(Pane):
    NAME = "execution"
    TITLE = "Execution"
    KEY = "F5"
    BINDINGS: ClassVar = [
        Binding("s", "submit", "Submit"),
        Binding("a", "authorize", "Authorize"),
        Binding("r", "run", "Run"),
        Binding("x", "stop", "Stop run"),
        Binding("y", "accept", "Accept"),
        Binding("n", "reject", "Reject"),
        Binding("t", "retry", "Allow retry"),
        Binding("b", "abandon", "Abandon run"),
        Binding("k", "cancel", "Cancel mission"),
        Binding("o", "scenario", "Outcome"),
        Binding("v", "view", "Switch view"),
    ]

    def compose(self) -> ComposeResult:
        with VerticalScroll(id="planning-activity", can_focus=False):
            yield Static("", id="planning-facts", markup=False)
            yield Collapsible(
                Static("", id="planning-details", markup=False),
                title="Details",
                id="planning-details-box",
            )
            yield Collapsible(
                Static("", id="planning-earlier", markup=False), id="planning-earlier-box"
            )
        with Horizontal(id="summary"):
            yield MascotView(largest=SpriteSize.STANDARD, id="raven")
            yield Static("", id="situation", markup=False)
        yield OptionList(id="missions")
        with VerticalScroll(id="detail", can_focus=False):
            yield Collapsible(Static("", id="scope", markup=False), title="Scope", id="scope-box")
            yield Collapsible(
                Static("", id="result", markup=False),
                title="Result and evidence",
                id="result-box",
            )
        with VerticalScroll(id="activity-box"):
            yield Static("", id="activity", markup=False)
        yield Static("", id="scenario", classes="quiet", markup=False)

    def _tick(self) -> None:
        if not self.controller.closed and self.controller.planning_busy:
            self._show_planning()

    def on_mount(self) -> None:
        self.set_interval(1.0, self._tick)
        self._missions: tuple[str, ...] = ()
        self._activity = ""
        self._reported = ""
        self.refresh_view()

    def primary(self) -> Widget:
        if self.has_class("planning"):
            return self.query_one("#planning-activity")
        return self.query_one("#missions", OptionList)

    def _show_planning(self) -> None:
        """While planning is the subject, this pane shows it instead of a mission."""
        entries = self.controller.planning_activity()
        changed = self.has_class("planning") != bool(entries)
        focused = self.app.screen_stack[0].focused
        held = focused is not None and self in focused.ancestors
        self.set_class(bool(entries), "planning")
        self.border_title = "Activity · F5" if entries else f"{self.TITLE} · {self.KEY}"
        self.query_one("#planning-activity").can_focus = bool(entries)
        if entries:
            latest = [entry for entry in entries if entry.run is not None][-1]
            self.query_one("#planning-facts", Static).update(
                clean(planning_facts(entries, datetime.now(UTC)))
            )
            self.query_one("#planning-details", Static).update(clean(details_text(latest)))
            earlier = earlier_text(entries)
            box = self.query_one("#planning-earlier-box", Collapsible)
            box.display = bool(earlier)
            box.title = f"Earlier ({len(earlier)})"
            self.query_one("#planning-earlier", Static).update(clean("\n".join(earlier)))
        if changed and held:  # Never leave focus on what is no longer shown.
            self.app.screen_stack[0].set_focus(self.primary())
        self.refresh_bindings()

    def refresh_view(self) -> None:
        self._show_planning()
        view = self.controller.execution_view()
        self.view = view
        self._show_missions(view)
        self.query_one("#raven", MascotView).show(
            observe(run=view.run, mission=view.mission, live=view.live, last_event=view.last_event)
        )
        symbol, color = CONDITIONS[view.situation.condition]
        title = one_line(view.mission.title, 60) if view.mission else ""
        variables = self.app.get_css_variables()
        self.query_one("#situation", Static).update(
            Content.assemble(
                (f"{symbol} {view.situation.condition.value.upper()}", f"bold {variables[color]}"),
                "  SIMULATED\n",
                (title, "bold"),
                "\n" if title else "",
                view.situation.headline,
                (
                    f"\nAttempts {view.attempts_used}/{view.mission.scope.max_attempts}"
                    if view.mission
                    else ""
                ),
            )
        )
        self.query_one("#scope", Static).update(
            scope_text(view.mission, view.attempts_used) if view.mission else "No mission."
        )
        self.query_one("#result", Static).update(result_text(view))
        reported = (
            view.mission.report.result_revision if view.mission and view.mission.report else ""
        )
        if reported != self._reported:  # Open the result when a new one arrives.
            self._reported = reported
            self.query_one("#result-box", Collapsible).collapsed = not reported
            self.call_after_refresh(self.query_one("#detail").scroll_home, animate=False)
        activity = activity_text(view)
        if activity != self._activity:
            self._activity = activity
            self.query_one("#activity", Static).update(activity)
            self.query_one("#activity-box").scroll_end(animate=False)
        self.query_one("#scenario", Static).update(
            f"Next simulated run: {self.controller.provider.scenario.value} (o changes)"
        )
        self.refresh_bindings()

    def _show_missions(self, view: ExecutionView) -> None:
        missions = self.controller.missions()
        labels = tuple(f"[{m.status.value}] {one_line(m.title, 60)}" for m in missions)
        options = self.query_one("#missions", OptionList)
        if labels != self._missions:
            self._missions = labels
            options.clear_options()
            options.add_options(
                [Option(Content(label), id=m.id) for m, label in zip(missions, labels, strict=True)]
                or [Option("No missions. Draft one in Planning with Ctrl+N.", disabled=True)]
            )
        if view.mission is not None:
            index = options.get_option_index(view.mission.id)
            if options.highlighted != index:
                options.highlighted = index

    def on_option_list_option_highlighted(self, event: OptionList.OptionHighlighted) -> None:
        event.stop()
        # Only a person moving the cursor selects; rebuilding the list must not.
        if event.option.id and event.option_list.has_focus:
            self.controller.select_mission(event.option.id)

    def on_resize(self) -> None:
        """Show as much raven as the pane has room for, and never at the expense of text."""
        raven = self.query_one("#raven", MascotView)
        width, height = self.size
        if height >= 30 and width >= 66:
            size = (RAVEN_CELLS, 9)  # Standard raven, with room for its caption.
        elif height >= 16 and width >= 56:
            size = (RAVEN_CELLS if width >= 66 else 24, 5)  # Head only.
        else:
            size = None
        self.set_class(height < SHORT_PANE_ROWS, "short")
        raven.display = size is not None
        if size:
            raven.styles.width, raven.styles.height = size
        self.query_one("#summary").set_class(size is None, "bare")

    # Actions

    def check_action(self, action: str, parameters: tuple[object, ...]) -> bool:
        if action == "view":
            return self.controller.can_switch_activity
        if self.has_class("planning"):
            return False  # The mission and its actions are not on screen.
        if action == "scenario":
            return True
        view = getattr(self, "view", None)
        return view is not None and action in view.situation.actions

    def _current(self, action: Action) -> ExecutionView | None:
        """A fresh snapshot, provided the action is still possible. A dialog shows and decides
        from this one snapshot, so what is approved is what was read.
        """
        view = self.controller.execution_view()
        if view.mission is None or action not in view.situation.actions:
            self.refresh_view()
            return None
        return view

    def _gate(
        self,
        heading: str,
        text: str,
        label: str,
        note: str | None,
        decide: Callable[[str], object],
    ) -> None:
        def done(reference: str | None) -> None:
            if reference is not None:
                self.attempt(lambda: decide(reference))

        self.app.push_screen(GateDialog(heading, text, label, note), done)

    def action_submit(self) -> None:
        if view := self._current(Action.SUBMIT):
            self.attempt(lambda: self.controller.submit(view.mission.id))

    def action_authorize(self) -> None:
        if view := self._current(Action.AUTHORIZE):
            mission, revision = view.mission, view.mission.scope.revision
            self._gate(
                "Authorize this bounded scope?",
                scope_text(mission, view.attempts_used),
                f"Authorize revision {revision}",
                "Approved in the workspace",
                lambda reference: self.controller.authorize(
                    mission.id, scope_revision=revision, reference=reference
                ),
            )

    def action_run(self) -> None:
        if not (view := self._current(Action.RUN)):
            return
        mission = view.mission
        kinds = {"req": ContextItemKind.REQUIREMENT, "dec": ContextItemKind.DECISION}
        items = []
        for item in self.controller.transferable():
            kind = kinds.get(item.id[:3], ContextItemKind.DOCUMENT)
            label = getattr(item, "statement", None) or getattr(item, "path", "")
            items.append((item.id, f"{kind}: {one_line(label, 70)}"))

        def done(value: tuple[tuple[str, ...], str] | None) -> None:
            if value is not None:
                record_ids, brief = value
                self.attempt(
                    lambda: self.controller.run(mission.id, record_ids=record_ids, brief=brief)
                )

        self.app.push_screen(RunDialog(items, self.controller.provider.scenario.value), done)

    def action_stop(self) -> None:
        if self._current(Action.STOP):
            self.controller.stop_run()

    def _decision(self, action: Action, verb: str) -> None:
        if not (view := self._current(action)):
            return
        mission, report = view.mission, view.mission.report
        decide = self.controller.accept if action is Action.ACCEPT else self.controller.reject
        self._gate(
            f"{verb} this result?",
            f"Mission: {clean(mission.title)}\n\n{result_text(view)}",
            f"{verb} result",
            f"{verb}ed in the workspace",
            lambda reference: decide(
                mission.id,
                scope_revision=mission.scope.revision,
                result_revision=report.result_revision,
                reference=reference,
            ),
        )

    def action_accept(self) -> None:
        self._decision(Action.ACCEPT, "Accept")

    def action_reject(self) -> None:
        self._decision(Action.REJECT, "Reject")

    def action_retry(self) -> None:
        if view := self._current(Action.RETRY):
            mission, revision = view.mission, view.mission.scope.revision
            self._gate(
                "Allow another attempt under the same scope?",
                scope_text(mission, view.attempts_used),
                "Allow retry",
                "Retry allowed in the workspace",
                lambda reference: self.controller.retry(
                    mission.id, scope_revision=revision, reference=reference
                ),
            )

    def action_abandon(self) -> None:
        if view := self._current(Action.ABANDON):
            run = view.run
            self._gate(
                "Abandon the unfinished run?",
                f"{run.id}\nStarted {clock(run.started_at)}.\n\nOnly do this if nothing is "
                "still working on it. It will be recorded as interrupted.",
                "Abandon run",
                None,
                lambda _: self.controller.abandon_run(run.id),
            )

    def action_cancel(self) -> None:
        if view := self._current(Action.CANCEL):
            mission = view.mission
            self._gate(
                "Cancel this mission? This cannot be undone.",
                f"{clean(mission.title)}\nStatus: {mission.status.value}",
                "Cancel mission",
                "Cancelled in the workspace",
                lambda reason: self.controller.cancel_mission(mission.id, reason=reason),
            )

    def action_view(self) -> None:
        self.controller.switch_activity()

    def action_scenario(self) -> None:
        choices = list(Scenario)
        current = choices.index(self.controller.provider.scenario)
        self.controller.set_scenario(choices[(current + 1) % len(choices)])
