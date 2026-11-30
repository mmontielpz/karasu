"""Which providers the workspace knows. The composition point that may name vendors."""

from dataclasses import dataclass

from karusu.providers import ProviderStatus, claude_code
from karusu.providers.simulated import SIMULATED_PROVIDER_ID


@dataclass(frozen=True)
class ProviderReport:
    provider: str
    label: str
    installed: bool
    usable: bool  # Whether this workspace can dispatch to it.
    readiness: str
    capabilities: tuple[str, ...] = ()


def provider_reports(
    statuses: tuple[ProviderStatus, ...], search_path: str | None = None
) -> tuple[ProviderReport, ...]:
    """Registered providers as reported, then known tools found on PATH without running them."""
    reports = [
        ProviderReport(
            provider=status.provider,
            label="Simulated provider"
            if status.provider == SIMULATED_PROVIDER_ID
            else status.provider,
            installed=True,
            usable=status.availability == "available",
            readiness=f"{status.availability}. {status.detail}",
            capabilities=tuple(sorted(status.capabilities)),
        )
        for status in statuses
    ]
    found = claude_code.find_installation(search_path)
    gate = "" if claude_code.LIVE_DISPATCH_QUALIFIED else " Live dispatch is disabled."
    reports.append(
        ProviderReport(
            provider=claude_code.PROVIDER_ID,
            label="Claude Code",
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
