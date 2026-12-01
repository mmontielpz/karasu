"""The structured planning reply every live planner must produce, checked before use.

A reply is accepted only as one JSON object within fixed bounds: `steps` and `risks`, and
optionally `summary`, `constraints` and `acceptance_criteria`, every text one line. Anything
else is rejected as a whole, never cut or repaired, and only the reason and sizes are kept.
"""

import json
import re
from dataclasses import dataclass

MAX_SUMMARY_CHARS = 400
MAX_ITEM_CHARS = 240
# Key, title, fewest and most items. The order is the order shown.
SECTIONS = (
    ("steps", "Steps", 1, 10),
    ("risks", "Risks", 1, 5),
    ("constraints", "Constraints", 0, 5),
    ("acceptance_criteria", "Acceptance criteria", 0, 5),
)

FORMAT_INSTRUCTION = (
    "Reply with only one JSON object and no other text. Keys: "
    '"steps" (1 to 10 strings) and "risks" (1 to 5 strings); optionally "summary" '
    '(a string of at most 400 characters), "constraints" and "acceptance_criteria" '
    "(at most 5 strings each). Every string is a single line, list items of at most 240 "
    "characters. If the task is large, plan at a higher level. "
    "You have no tools and cannot read files."
)


@dataclass(frozen=True)
class PlanCheck:
    text: str | None  # The validated plan as plain text, or None if rejected.
    reason: str = ""  # Why it was rejected, from a closed list. Never the content.
    shape: str = ""  # Item counts of an accepted plan.


def _problem(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return "wrong_type"
    if not value.strip():
        return "empty"
    if len(value.strip().splitlines()) > 1:
        return "multiline_item"
    return "item_too_long" if len(value.strip()) > limit else ""


def check_plan(reply: str) -> PlanCheck:
    body = re.sub(r"\A\s*```(?:json)?\s*|\s*```\s*\Z", "", reply)
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        return PlanCheck(None, "not_json")
    if not isinstance(data, dict):
        return PlanCheck(None, "not_object")
    sizes = {key: data.get(key, []) for key, *_ in SECTIONS}
    # Item counts of whatever parsed, kept for a rejection too. Never the items.
    counts = " ".join(
        f"{key}={len(items) if isinstance(items, list) else 'unknown'}"
        for key, items in sizes.items()
    )

    def rejected(reason: str) -> PlanCheck:
        return PlanCheck(None, reason, counts)

    summary = data.get("summary")
    if summary is not None and (reason := _problem(summary, MAX_SUMMARY_CHARS)):
        return rejected(reason)
    lines = [summary.strip()] if summary else []
    for key, title, fewest, most in SECTIONS:
        if key not in data and fewest:
            return rejected("missing_key")
        items = data.get(key, [])
        if not isinstance(items, list):
            return rejected("wrong_type")
        if len(items) < fewest:
            return rejected("empty")
        if len(items) > most:
            return rejected("too_many_items")
        for item in items:
            if reason := _problem(item, MAX_ITEM_CHARS):
                return rejected(reason)
        if items:
            lines += ["", title] if lines else [title]
            if key == "steps":
                lines += [f"  {n}. {item.strip()}" for n, item in enumerate(items, 1)]
            else:
                lines += [f"  - {item.strip()}" for item in items]
    return PlanCheck("\n".join(lines), shape=counts)
