"""Which providers the workspace knows. The composition point that may name vendors."""

from dataclasses import dataclass

from karusu.providers import Provider, ProviderStatus, claude_code
from karusu.providers.planning import FORMAT_INSTRUCTION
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
    disclosure: str = ""  # What leaves this machine with a request, shown before sending.


LIVE_PROVIDERS = (claude_code.PROVIDER_ID,)  # Whether registered now or not.
_LABELS = {SIMULATED_PROVIDER_ID: "Simulated planner", claude_code.PROVIDER_ID: "Claude Code"}


def provider_label(provider: str) -> str:
    """The one name a provider is shown by, whether or not it is offered now."""
    return _LABELS.get(provider, provider)


SIMULATED_PLANNER = Planner(SIMULATED_PROVIDER_ID, "Simulated planner", False, 600.0)


def live_planner(repository: str) -> tuple[Provider, Planner]:
    """The live planner, enabled by the person's request. Creating it runs nothing and reads
    no credential."""
    adapter = claude_code.ClaudeCodeProvider(enabled=True, repository=repository)
    return adapter, describe_live(adapter)


def _disclosure(label: str) -> str:
    """Accurate for the planning path, which attaches no brief, record or earlier message."""
    return (
        f"Sent through {label}'s own subscription sign-in, which identifies your account:\n"
        "1. your text, below;\n"
        f'2. added by KARUSU: "{FORMAT_INSTRUCTION}"\n'
        f"3. added by {label} itself: its own instructions and context, such as details of the "
        "environment it runs in. KARUSU does not see or control all of it.\n"
        "Your repository is not mounted in the sandbox, and KARUSU attaches no file, record or "
        "earlier message. Whatever you type or paste is sent.\n"
        "Uses your subscription. The program may retry. No usage or cost cap is guaranteed."
    )


def describe_live(adapter: claude_code.ClaudeCodeProvider) -> Planner:
    return Planner(
        claude_code.PROVIDER_ID,
        "Claude Code",
        True,
        claude_code.PLANNING_TIMEOUT_SECONDS,
        adapter.sign_in_instruction(),
        claude_code.MODEL,
        _disclosure("Claude Code"),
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
            label={
                SIMULATED_PROVIDER_ID: "Simulated provider",
                claude_code.PROVIDER_ID: "Claude Code",
            }.get(status.provider, status.provider),
            installed=True,
            usable=status.availability == "available",
            readiness=f"{status.availability}. {status.detail}",
            capabilities=tuple(sorted(status.capabilities)),
        )
        for status in statuses
    ]
    if any(status.provider == claude_code.PROVIDER_ID for status in statuses):
        return tuple(reports)
    found = claude_code.find_installation(search_path)
    gate = (
        " Choose it in Planning (Ctrl+O) to check it."
        if claude_code.PROVIDER_ID in offered
        else " Live dispatch is disabled."  # Not registered in this workspace.
    )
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
