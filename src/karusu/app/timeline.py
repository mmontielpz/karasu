"""The planning conversation as one ordered record, built only from what is persisted.

Every request appears with how it ended. Nothing here is inferred: a fact that was not
recorded is absent, and the views show it as unknown.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field

from karusu.app.providers import LIVE_PROVIDERS, provider_label
from karusu.domain import ActorKind, Message, ProviderRun, RunStatus, SessionKind
from karusu.storage import WorkspaceStore

# Why a request gave no plan, and what the person can do. Keys are the recorded reasons.
REASONS = {
    "not_json": "The reply was not a JSON object. Nothing was saved.",
    "not_object": "The reply was not a JSON object. Nothing was saved.",
    "missing_key": "The plan lacked steps or risks. Nothing was saved.",
    "wrong_type": "A part of the plan had the wrong form. Nothing was saved.",
    "empty": "A part of the plan was empty. Nothing was saved.",
    "too_many_items": "The plan had too many items. Ask for a higher-level plan.",
    "item_too_long": "A part of the plan was too long. Ask for a shorter plan.",
    "multiline_item": "A part of the plan spanned several lines. Nothing was saved.",
    "output_limit": "The reply passed the output limit and was stopped. Ask for less.",
    "continuation": "The program went on past one reply and was stopped. Ask for less.",
    "protocol_error": "The reply could not be understood. Nothing was saved.",
    "policy_violation": "The planning policy was not upheld. Stop until this is understood.",
    "unauthenticated": "Sign in with the provider's own command, then check again.",
    "unavailable": "Check the provider's readiness (Ctrl+O).",
    "unsupported_capability": "This provider build or setup is not qualified.",
    "rate_limited": "The provider reports a usage limit. Wait before trying again.",
    "provider_failure": "The provider or the connection failed. Try again.",
    "context_rejected": "The attached context was refused.",
    "refused": "Refused before it started. Check the provider and confirm again.",
    "cancelled": "Cancelled by you. Nothing was saved.",
    "timed_out": "No reply in time. Nothing was saved.",
    "revoked": "Authority ended during the request.",
    "interrupted": "Closed without a result.",
}
UNCONFIRMED = "Cleanup NOT confirmed: a provider process may still run."


@dataclass(frozen=True)
class Entry:
    """One thing in the conversation: a message, or a request and how it ended."""

    key: str
    message: Message | None = None  # A message, or the reply a completed request saved.
    run: ProviderRun | None = None
    facts: Mapping[str, str | int] = field(default_factory=dict)
    running: bool = False  # Being driven by this process now.
    live: bool = False  # By the provider's identity, whatever else was recorded.

    @property
    def state(self) -> str:
        if self.run is None:
            return "refused" if "refused_message" in self.facts else "message"
        if self.run.status is not RunStatus.RUNNING:
            return self.run.status.value
        if self.facts.get("cleanup") == "unconfirmed":
            return "cleanup_unconfirmed"
        return "running" if self.running else "unfinished"

    @property
    def provider(self) -> str:
        if self.run is None:
            return provider_label(str(self.facts.get("provider", "")))
        return str(self.facts.get("provider_name") or provider_label(self.run.provider))

    @property
    def explanation(self) -> str:
        state = self.state
        if state == "cleanup_unconfirmed":
            return UNCONFIRMED
        if state == "unfinished":
            return "Never finished."
        if state in ("running", "completed", "message"):
            return ""
        reason = str(self.facts.get("reason") or self.run.error or state)
        return REASONS.get(reason, "No reply.")


def planning_timeline(
    store: WorkspaceStore, messages: tuple[Message, ...], *, running: bool
) -> tuple[Entry, ...]:
    sessions = {s.id for s in store.list_sessions() if s.kind is SessionKind.PLANNING}
    runs = [run for run in store.list_runs() if run.session_id in sessions]
    facts = store.run_facts()
    replies: dict[str, Message] = {}
    claimed: set[str] = set()
    for position, run in enumerate(runs):
        if run.status is not RunStatus.COMPLETED:
            continue
        later = [r for r in runs[position + 1 :] if r.session_id == run.session_id]
        for message in messages:
            if (
                message.author is ActorKind.AGENT
                and message.session_id == run.session_id
                and message.id not in claimed
                and message.created_at >= run.finished_at
                and (not later or message.created_at <= later[0].started_at)
            ):
                replies[run.id] = message
                claimed.add(message.id)
                break
    timed = [(m.created_at, 0, Entry(m.id, m)) for m in messages if m.id not in claimed]
    refused = store.refusals()
    timed += [
        (m.created_at, 0, Entry(f"refused-{m.id}", facts=refused[m.id]))
        for m in messages
        if m.id in refused
    ]
    latest = runs[-1].id if runs else None
    timed += [
        (
            run.started_at,
            1,
            Entry(
                run.id,
                replies.get(run.id),
                run,
                facts.get(run.id, {}),
                running and run.id == latest and run.status is RunStatus.RUNNING,
                run.provider in LIVE_PROVIDERS,
            ),
        )
        for run in runs
    ]
    return tuple(entry for _, _, entry in sorted(timed, key=lambda item: item[:2]))
