"""The offline provider the workspace drives. It calls no model and touches nothing.

Replies are fixed scripts built from the request, run through the deterministic fake provider,
so streaming, refusals, failures and cancellation can be exercised for real.
"""

import secrets
from collections.abc import AsyncGenerator
from contextlib import aclosing
from enum import StrEnum

from karusu.domain import ErrorCode, Permission, SessionKind
from karusu.providers.contract import (
    AuthState,
    Availability,
    Capability,
    ProviderEvent,
    ProviderEventKind,
    ProviderOutcome,
    ProviderStatus,
    RunRequest,
)
from karusu.providers.fake import HANG, FakeProvider, Step

SIMULATED_PROVIDER_ID = "simulated"
DETAIL = "Offline simulation. Calls no model, runs nothing and changes nothing."
DEFAULT_DELAY_SECONDS = 0.35
_TASK_PREVIEW = 200


class Scenario(StrEnum):
    """How the next simulated execution run ends."""

    SUCCEEDS = "succeeds"
    BLOCKED = "blocked"  # A permission is refused.
    FAILS = "fails"
    WAITS = "waits"  # Never ends by itself, so it can be stopped.


def _say(text: str) -> ProviderEvent:
    return ProviderEvent(ProviderEventKind.TEXT, text=text)


def _tool(name: str) -> ProviderEvent:
    return ProviderEvent(ProviderEventKind.TOOL_USE, name=name)


def _planning(request: RunRequest, external_id: str) -> tuple[Step, ...]:
    task = " ".join(request.instruction.split())
    if len(task) > _TASK_PREVIEW:
        task = f"{task[:_TASK_PREVIEW]}…"
    parts = [
        "Simulated planning reply. No model was called.\n\n",
        f"Your message: “{task}”\n",
        f"Context received: {len(request.context)} item(s).\n" if request.context else "",
        "\nTo bound this as a mission, state:\n"
        "• the objective,\n"
        "• how you will check it is done,\n"
        "• what must not change.\n\n"
        "Press Ctrl+N to draft a mission proposal from your message.",
    ]
    reply = "".join(parts)
    return (
        *(_say(part) for part in parts if part),
        ProviderOutcome(text=reply, external_session_id=external_id),
    )


def _execution(scenario: Scenario, external_id: str) -> tuple[Step, ...]:
    start = (_say("Simulation: received the approved scope."), _tool("sim.read"))

    def done(text: str) -> ProviderOutcome:
        return ProviderOutcome(text=text, external_session_id=external_id)

    if scenario is Scenario.BLOCKED:
        return (
            *start,
            ProviderEvent(ProviderEventKind.PERMISSION_DENIED, name="sim.write"),
            _say("Simulation: a write was refused, so the work cannot continue."),
            done("Simulation stopped at a refused write. Nothing was changed."),
        )
    if scenario is Scenario.FAILS:
        return (*start, ProviderOutcome(error=ErrorCode.PROVIDER_FAILURE))
    if scenario is Scenario.WAITS:
        return (*start, _say("Simulation: waiting. Stop the run to end it."), HANG)
    return (
        *start,
        _say("Simulation: an agent would work here. Nothing is read or changed."),
        _tool("sim.check"),
        _say("Simulation: finished."),
        done("Simulation finished. No files were read or changed and no checks were run."),
    )


class SimulatedProvider:
    provider_id = SIMULATED_PROVIDER_ID

    def __init__(self, *, delay_seconds: float = DEFAULT_DELAY_SECONDS) -> None:
        self.delay_seconds = delay_seconds
        self.scenario = Scenario.SUCCEEDS

    async def status(self) -> ProviderStatus:
        return ProviderStatus(
            provider=self.provider_id,
            availability=Availability.AVAILABLE,
            auth=AuthState.UNKNOWN,  # There is nothing to authenticate to.
            capabilities=frozenset(Capability),
            permissions=frozenset(Permission),
            detail=DETAIL,
        )

    async def run(
        self, request: RunRequest
    ) -> AsyncGenerator[ProviderEvent | ProviderOutcome, None]:
        external_id = request.continue_from or f"sim-{secrets.token_hex(8)}"
        if request.kind is SessionKind.PLANNING:
            script = _planning(request, external_id)
        else:
            script = _execution(self.scenario, external_id)
        player = FakeProvider(*script, provider_id=self.provider_id, delay=self.delay_seconds)
        async with aclosing(player.run(request)) as stream:
            async for item in stream:
                yield item
