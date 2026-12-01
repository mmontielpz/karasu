"""The structured planning reply every live planner must produce, checked before use.

A reply is accepted only as one JSON object with non-empty `steps` and `risks` (arrays of
text) and an optional `summary`. Anything else is rejected as a whole: nothing is repaired.
"""

import json
import re

MAX_ITEMS = 40
MAX_ITEM_CHARS = 2_000

FORMAT_INSTRUCTION = (
    "Reply with only one JSON object and no other text. Keys: "
    '"summary" (string), "steps" (non-empty array of strings) and '
    '"risks" (non-empty array of strings). You have no tools and cannot read files.'
)


def _text(value: object) -> bool:
    return isinstance(value, str) and 0 < len(value.strip()) <= MAX_ITEM_CHARS


def render_plan(reply: str) -> str | None:
    """The validated plan as plain text, or None if the reply is not a valid plan."""
    body = re.sub(r"\A\s*```(?:json)?\s*|\s*```\s*\Z", "", reply)
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        return None
    if not isinstance(data, dict):
        return None
    summary = data.get("summary")
    if summary is not None and not _text(summary):
        return None
    for key in ("steps", "risks"):
        items = data.get(key)
        if not isinstance(items, list) or not 0 < len(items) <= MAX_ITEMS:
            return None
        if not all(_text(item) for item in items):
            return None
    lines = [summary.strip(), ""] if summary else []
    lines.append("Steps")
    lines += [f"  {number}. {step.strip()}" for number, step in enumerate(data["steps"], 1)]
    lines += ["", "Risks", *(f"  - {risk.strip()}" for risk in data["risks"])]
    return "\n".join(lines)
