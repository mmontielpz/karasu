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
    "refused": ("✗", "Not started"),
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
    lines = text.split("\n")
    for position, line in enumerate(lines):
        after = rest[0].lstrip() if (rest := lines[position + 1 :]) else ""
        if line in _TITLES and after.startswith(("1. ", "- ")):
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
        reply = entry.message
        summary, sections, origin = split_plan(reply.content) if reply else ("", [], "")
        if origin:
            head += " · not verified"
        yield Static(head, classes="card-head", markup=False)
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
        if entry.run is None:
            return
        if note := cleanup_note(entry):
            yield Static(note, markup=False)
        yield Collapsible(
            Static(clean(details_text(entry)), markup=False), title="Details", classes="details"
        )


def cleanup_note(entry: Entry) -> str:
    """Silent only when confirmed. Unconfirmed and unknown are always said."""
    recorded = entry.facts.get("cleanup")
    if entry.state == "running" or recorded == "confirmed":
        return ""
    if recorded == "unconfirmed":
        later = " · verified absent later" if entry.facts.get("absence") == "verified" else ""
        return f"Cleanup unconfirmed{later}"
    return "Cleanup unknown" if entry.live else ""


def details_text(entry: Entry) -> str:
    """Identity, usage and evidence, from recorded facts. Unrecorded ones read unknown."""
    run, facts = entry.run, entry.facts
    usage = run.usage
    figures = []
    if usage and usage.input_tokens is not None and usage.output_tokens is not None:
        figures.append(f"in {usage.input_tokens} · out {usage.output_tokens}")
    if usage and usage.cost_usd is not None:
        figures.append(f"${usage.cost_usd:.4f} estimate")
    cleanup = str(facts.get("cleanup", "unknown"))
    if "cleanup_ms" in facts:
        cleanup += f" in {facts['cleanup_ms']} ms"
    rows = [("Provider", entry.provider)]
    if entry.live:
        rows += [
            ("Model", str(facts.get("model", "unknown"))),
            ("CLI", str(facts.get("cli_version") or facts.get("admitted_cli", "unknown"))),
            ("Binary", str(facts.get("binary_sha256", "unknown"))[:12]),
            ("Confirmed", clock_of(facts.get("confirmed_at"))),
            ("Payload", str(facts.get("payload_sha256", "unknown"))[:12]),
        ]
    rows += [("Usage", " · ".join(figures) or "unknown"), ("Cleanup", cleanup)]
    if shape := facts.get("reply_shape"):
        rows.append(("Plan", str(shape).replace("acceptance_criteria", "criteria")))
    if "reply_bytes" in facts:
        rows.append(("Reply", f"{facts['reply_bytes']} bytes"))
    if entry.state not in ("running", "completed"):
        rows.append(("Reason", str(facts.get("reason", "unknown"))))
    rows.append(("Record", run.id))
    return "\n".join(f"{name:<10}{value}" for name, value in rows)


def activity_text(entries: tuple[Entry, ...], now) -> str:
    """The latest request's state, scope and cleanup. The card explains outcomes."""
    latest = [entry for entry in entries if entry.run is not None][-1]
    run, facts = latest.run, latest.facts
    symbol, words = STATES[latest.state]
    if latest.state == "running":
        elapsed = f"{max(0.0, (now - run.started_at).total_seconds()):.0f} s"
        cleanup = "checked at the end"
    else:
        elapsed = seconds(facts.get("duration_ms"))
        cleanup = str(facts.get("cleanup", "unknown"))
    if not latest.live:
        scope = "Simulated, no model called"
    elif "confirmation" in facts:
        scope = "Live planning, no tools"
    else:
        scope = "Live planning, scope unknown"
    return f"Planning · {symbol} {words} · {elapsed}\n{scope}\nCleanup {cleanup}"


def earlier_text(entries: tuple[Entry, ...]) -> list[str]:
    requests = [entry for entry in entries if entry.run is not None]
    return [
        f"{STATES[e.state][0]} {clock(e.run.started_at)} {e.provider}"
        for e in reversed(requests[-6:-1])
    ]


def clock_of(recorded: object) -> str:
    try:
        return clock(datetime.fromisoformat(str(recorded)))
    except ValueError:
        return "unknown"
