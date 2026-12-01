"""Which providers the workspace knows. The composition point that may name vendors."""

from dataclasses import dataclass

from karusu.providers import Provider, ProviderStatus, claude_code, codex
from karusu.providers.simulated import SIMULATED_PROVIDER_ID


@dataclass(frozen=True)
class Planner:
    """A planning provider the workspace can offer, and how to describe it."""

    provider: str
    label: str
    live: bool
    timeout_seconds: float
    sign_in: str = ""  # The vendor's own sign-in command, shown to the person; never run.
    model: str = ""  # The model the configuration requires and checks.
    summary: str = ""  # Always in view before sending.
    details: str = ""  # The exact wording, available before sending.


LIVE_PROVIDERS = (claude_code.PROVIDER_ID, codex.PROVIDER_ID)  # Whether registered now or not.
_LABELS = {
    SIMULATED_PROVIDER_ID: "Simulated provider",
    claude_code.PROVIDER_ID: "Claude Code",
    codex.PROVIDER_ID: "Codex",
}


def provider_label(provider: str) -> str:
    """The one name a provider is shown by, whether or not it is offered now."""
    return _LABELS.get(provider, provider)


SIMULATED_PLANNER = Planner(SIMULATED_PROVIDER_ID, "Simulated provider", False, 600.0)


def live_planner(repository: str) -> tuple[Provider, Planner]:
    """The live planner, enabled by the person's request. Creating it runs nothing and reads
    no credential."""
    adapter = claude_code.ClaudeCodeProvider(enabled=True, repository=repository)
    return adapter, describe_live(adapter)


def describe_live(adapter: claude_code.ClaudeCodeProvider) -> Planner:
    return Planner(
        claude_code.PROVIDER_ID,
        "Claude Code",
        True,
        claude_code.PLANNING_TIMEOUT_SECONDS,
        adapter.sign_in_instruction(),
        claude_code.MODEL,
        *adapter.disclosure_parts(),
    )


@dataclass(frozen=True)
class ProviderReport:
    provider: str
    label: str
    installed: bool
    usable: bool  # Whether this workspace can dispatch to it.
    readiness: str
    capabilities: tuple[str, ...] = ()


def provider_reports(
    statuses: tuple[ProviderStatus, ...],
    search_path: str | None = None,
    offered: tuple[str, ...] = (),
) -> tuple[ProviderReport, ...]:
    """Registered providers as reported, then known tools found on PATH without running them."""
    reports = [
        ProviderReport(
            provider=status.provider,
            label=_LABELS.get(status.provider, status.provider),
            installed=True,
            usable=status.availability == "available",
            readiness=f"{status.availability}. {status.detail}",
            capabilities=tuple(sorted(status.capabilities)),
        )
        for status in statuses
    ]
    registered = {status.provider for status in statuses}
    known_vendors = (
        (claude_code.PROVIDER_ID, "Claude Code", claude_code.find_installation),
        (codex.PROVIDER_ID, "Codex", codex.find_installation),
    )
    for provider_id, label, finder in known_vendors:
        if provider_id in registered:
            continue
        found = finder(search_path)
        gate = (
            " Choose it in Planning (Ctrl+O) to check it."
            if provider_id in offered
            else " Live dispatch is disabled."  # Not registered in this workspace.
        )
        reports.append(
            ProviderReport(
                provider=provider_id,
                label=label,
                installed=found is not None,
                usable=False,  # Not registered with the workspace's dispatcher.
                readiness=(
                    f"Found at {found}; not run, so version and sign-in are unknown.{gate}"
                    if found
                    else f"Not found on PATH.{gate}"
                ),
            )
        )
    return tuple(reports)
