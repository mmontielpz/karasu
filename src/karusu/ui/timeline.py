"""How planning requests look: compact cards from recorded facts, details on demand."""

from datetime import datetime

from textual.app import ComposeResult
from textual.containers import Vertical
from textual.message import Message as UIMessage
from textual.widgets import Collapsible, Static, TextArea

from karusu.app import Entry
from karusu.ui.text import clean, clock

# Symbol and words: the state never depends on color alone.
STATES = {
    "running": ("…", "Running"),
    "completed": ("✓", "Completed"),
    "failed": ("✗", "Failed"),
    "cancelled": ("■", "Cancelled"),
    "timed_out": ("✗", "Timed out"),
    "revoked": ("✗", "Revoked"),
    "interrupted": ("■", "Interrupted"),
    "unfinished": ("!", "Unfinished"),
    "cleanup_unconfirmed": ("!", "Cleanup unconfirmed"),
}
_TITLES = ("Steps", "Risks", "Constraints", "Acceptance criteria")


def seconds(milliseconds: object) -> str:
    return f"{milliseconds / 1000:.1f} s" if isinstance(milliseconds, int) else "unknown"


def split_plan(text: str) -> tuple[str, list[tuple[str, list[str]]], str]:
    """Summary, titled sections and the origin line of a saved, validated plan."""
    origin = ""
    body, separator, last = text.rpartition("\n\n")
    if separator and last.startswith("[") and last.endswith("]"):
        text, origin = body, last.strip("[]")
    summary: list[str] = []
    sections: list[tuple[str, list[str]]] = []
    for line in text.split("\n"):
        if line in _TITLES:
            sections.append((line, []))
        elif line.strip():
            (sections[-1][1] if sections else summary).append(line.strip())
    return " ".join(summary), sections, origin


class Composer(TextArea):
    """Enter sends. Ctrl+J, or Shift+Enter where the terminal reports it, adds a line."""

    class Submitted(UIMessage):
        pass

    async def _on_key(self, event) -> None:
        if event.key in ("enter", "ctrl+j", "shift+enter"):
            event.stop()
            event.prevent_default()
            if event.key == "enter":
                self.post_message(self.Submitted())
            else:
                self.insert("\n")
            return
        await super()._on_key(event)


class RequestCard(Vertical):
    """One request and how it ended."""

    def __init__(self, entry: Entry) -> None:
        super().__init__(classes="message agent card")
        self.entry = entry

    def compose(self) -> ComposeResult:
        entry = self.entry
        symbol, words = STATES[entry.state]
        took = entry.facts.get("duration_ms")
        head = f"{symbol} {entry.provider} · {words}"
        if took is not None:
            head += f" · {seconds(took)}"
        yield Static(head, classes="card-head", markup=False)
        reply = entry.message
        summary, sections, origin = split_plan(reply.content) if reply else ("", [], "")
        if reply and sections:
            if summary:
                yield Static(clean(summary), markup=False)
            for title, items in sections:
                yield Collapsible(
                    Static(clean("\n".join(items)), markup=False),
                    title=f"{title} ({len(items)})",
                )
        elif reply:
            yield Static(clean(reply.content), markup=False)
        if entry.explanation:
            yield Static(clean(entry.explanation), markup=False)
        notes = []
        if origin:
            notes.append("Not verified")
        if cleanup := entry.facts.get("cleanup"):
            notes.append(f"cleanup {cleanup}")
        if notes:
            yield Static(f"{' · '.join(notes)} · {entry.run.id[:12]}", classes="quiet")


def activity_text(entries: tuple[Entry, ...], now) -> str:
    """The latest request in full, then the ones before it. Unrecorded facts say so."""
    requests = [entry for entry in entries if entry.run is not None]
    latest = requests[-1]
    run, facts = latest.run, latest.facts
    symbol, words = STATES[latest.state]
    live = "confirmation" in facts
    usage = run.usage
    figures = []
    if usage and usage.input_tokens is not None and usage.output_tokens is not None:
        figures.append(f"in {usage.input_tokens} · out {usage.output_tokens}")
    if usage and usage.cost_usd is not None:
        figures.append(f"${usage.cost_usd:.4f} estimate")
    if latest.state == "running":
        elapsed = f"{max(0.0, (now - run.started_at).total_seconds()):.0f} s so far"
        cleanup = "checked when it ends"
    else:
        elapsed = seconds(facts.get("duration_ms"))
        cleanup = str(facts.get("cleanup", "unknown"))
        if "cleanup_ms" in facts:
            cleanup += f" in {facts['cleanup_ms']} ms"
    rows = [
        ("State", f"{symbol} {words}"),
        ("Elapsed", elapsed),
        ("Scope", "planning only · no tools" if live else "simulated · no model called"),
        ("Provider", latest.provider),
    ]
    if live:
        rows += [
            ("Model", str(facts.get("model", "unknown"))),
            ("CLI", str(facts.get("cli_version", "unknown"))),
            ("Binary", str(facts.get("binary_sha256", "unknown"))[:12]),
            ("Confirmed", clock_of(facts.get("confirmed_at"))),
        ]
    rows += [("Usage", " · ".join(figures) or "unknown"), ("Cleanup", cleanup)]
    if shape := facts.get("reply_shape"):
        rows.append(("Plan", str(shape).replace("acceptance_criteria", "criteria")))
    if "reply_bytes" in facts:
        rows.append(("Reply", f"{facts['reply_bytes']} bytes"))
    if latest.state not in ("running", "completed"):
        rows.append(("Reason", str(facts.get("reason", "unknown"))))
    rows.append(("Record", run.id))
    lines = ["PLANNING"] + [f"{name:<10}{clean(value)}" for name, value in rows]
    if earlier := requests[-6:-1]:
        lines += ["", "Earlier"]
        lines += [
            f"{STATES[e.state][0]} {clock(e.run.started_at)} {e.provider} · {STATES[e.state][1]}"
            for e in reversed(earlier)
        ]
    return "\n".join(lines)


def clock_of(recorded: object) -> str:
    try:
        return clock(datetime.fromisoformat(str(recorded)))
    except ValueError:
        return "unknown"
