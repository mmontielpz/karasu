"""Mapping between domain value objects and the JSON stored in SQLite columns."""

import json
from datetime import datetime

from karusu.domain import (
    Actor,
    ActorKind,
    ContextItem,
    ContextItemKind,
    ExecutionScope,
    HumanDecision,
    MissionReport,
    Outcome,
    Permission,
    ProviderRef,
    Usage,
)


def dump(value: object) -> str:
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def timestamp(value: str | None) -> datetime | None:
    return None if value is None else datetime.fromisoformat(value)


def actor_data(actor: Actor) -> dict[str, str]:
    return {"kind": actor.kind.value, "name": actor.name}


def load_actor(data: dict) -> Actor:
    return Actor(ActorKind(data["kind"]), data["name"])


def dump_scope(scope: ExecutionScope) -> str:
    # The revision is a column of its own, so it is not repeated here.
    return dump(
        {
            "objective": scope.objective,
            "acceptance_criteria": scope.acceptance_criteria,
            "allowed_paths": scope.allowed_paths,
            "exclusions": scope.exclusions,
            "constraints": scope.constraints,
            "requirement_ids": scope.requirement_ids,
            "permissions": [permission.value for permission in scope.permissions],
            "max_attempts": scope.max_attempts,
            "protected_paths": scope.protected_paths,
            "allowed_sensitive_paths": scope.allowed_sensitive_paths,
            "ignorable_paths": scope.ignorable_paths,
            "check_command": scope.check_command,
            "check_program_sha256": scope.check_program_sha256,
        }
    )


def load_scope(text: str, revision: int) -> ExecutionScope:
    # Scopes written before permissions or verification fields existed load with none.
    data = json.loads(text)
    permissions = tuple(Permission(value) for value in data.pop("permissions", ()))
    return ExecutionScope(**data, permissions=permissions, revision=revision)


def dump_usage(usage: Usage | None) -> str | None:
    if usage is None:
        return None
    return dump(
        {
            "input_tokens": usage.input_tokens,
            "output_tokens": usage.output_tokens,
            "cost_usd": usage.cost_usd,
            "duration_ms": usage.duration_ms,
        }
    )


def load_usage(text: str | None) -> Usage | None:
    return None if text is None else Usage(**json.loads(text))


def dump_decision(decision: HumanDecision | None) -> str | None:
    if decision is None:
        return None
    return dump(
        {
            "actor": actor_data(decision.actor),
            "scope_revision": decision.scope_revision,
            "reference": decision.reference,
            "decided_at": decision.decided_at.isoformat(),
        }
    )


def load_decision(text: str | None) -> HumanDecision | None:
    if text is None:
        return None
    data = json.loads(text)
    return HumanDecision(
        actor=load_actor(data["actor"]),
        scope_revision=data["scope_revision"],
        reference=data["reference"],
        decided_at=datetime.fromisoformat(data["decided_at"]),
    )


def dump_report(report: MissionReport | None) -> str | None:
    if report is None:
        return None
    return dump(
        {
            "actor": actor_data(report.actor),
            "outcome": report.outcome.value,
            "result_revision": report.result_revision,
            "summary": report.summary,
            "reported_at": report.reported_at.isoformat(),
        }
    )


def load_report(text: str | None) -> MissionReport | None:
    if text is None:
        return None
    data = json.loads(text)
    return MissionReport(
        actor=load_actor(data["actor"]),
        outcome=Outcome(data["outcome"]),
        result_revision=data["result_revision"],
        summary=data["summary"],
        reported_at=datetime.fromisoformat(data["reported_at"]),
    )


def dump_provider(provider: ProviderRef | None) -> str | None:
    if provider is None:
        return None
    return dump({"provider": provider.provider, "external_id": provider.external_id})


def load_provider(text: str | None) -> ProviderRef | None:
    return None if text is None else ProviderRef(**json.loads(text))


def dump_items(items: tuple[ContextItem, ...]) -> str:
    return dump([[item.kind.value, item.record_id] for item in items])


def load_items(text: str) -> tuple[ContextItem, ...]:
    return tuple(ContextItem(ContextItemKind(kind), record) for kind, record in json.loads(text))
