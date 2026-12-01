"""A deterministic, offline provider for tests. It runs a script and touches nothing."""

import asyncio
from collections.abc import AsyncGenerator, Callable

from karusu.domain import Permission
from karusu.providers.contract import (
    AuthState,
    Availability,
    Capability,
    ProviderEvent,
    ProviderOutcome,
    ProviderStatus,
    RunRequest,
)

HANG = object()  # Script step: wait until cancelled.

Step = ProviderEvent | ProviderOutcome | Exception | Callable[[], None] | object


def full_status(provider_id: str = "fake") -> ProviderStatus:
    return ProviderStatus(
        provider=provider_id,
        availability=Availability.AVAILABLE,
        auth=AuthState.AUTHENTICATED,
        capabilities=frozenset(Capability),
        permissions=frozenset(Permission),
    )


class FakeProvider:
    """Script steps: yield events and outcomes, raise exceptions, call functions, or HANG."""

    def __init__(
        self,
        *script: Step,
        provider_id: str = "fake",
        status: ProviderStatus | None = None,
        delay: float = 0.0,  # Seconds before each step, so a stream can be watched.
    ) -> None:
        self.provider_id = provider_id
        self.script: tuple[Step, ...] = script or (ProviderOutcome(text="done"),)
        self.reported = status or full_status(provider_id)
        self.requests: list[RunRequest] = []
        self.stopped = 0
        self.delay = delay

    async def status(self) -> ProviderStatus:
        return self.reported

    async def run(
        self, request: RunRequest
    ) -> AsyncGenerator[ProviderEvent | ProviderOutcome, None]:
        self.requests.append(request)
        try:
            for step in self.script:
                await asyncio.sleep(self.delay)
                if step is HANG:
                    await asyncio.Event().wait()
                elif isinstance(step, Exception):
                    raise step
                elif callable(step):
                    step()
                else:
                    yield step
        finally:
            self.stopped += 1
