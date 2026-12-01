"""The provider-neutral integration contract.

An adapter translates one vendor tool into these types. It owns that tool's process, protocol
and authentication. KARUSU never passes it a credential and never reads one.
"""

import re
from collections.abc import AsyncGenerator, Mapping
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Protocol

from karusu.domain import (
    ContextItemKind,
    ErrorCode,
    Permission,
    ProviderRef,
    SessionKind,
    Usage,
    ValidationError,
)
from karusu.domain.common import require_text, require_type


class Availability(StrEnum):
    AVAILABLE = "available"
    UNAVAILABLE = "unavailable"
    UNKNOWN = "unknown"


class AuthState(StrEnum):
    """What the provider's own tooling says. UNKNOWN when it cannot say without credentials."""

    AUTHENTICATED = "authenticated"
    UNAUTHENTICATED = "unauthenticated"
    UNKNOWN = "unknown"


class Capability(StrEnum):
    PLANNING = "planning"
    EXECUTION = "execution"
    PERMISSION_CONTROL = "permission_control"  # Can hold a run to exactly the granted set.
    SESSION_CONTINUATION = "session_continuation"
    USAGE_REPORTING = "usage_reporting"


@dataclass(frozen=True, kw_only=True)
class ProviderStatus:
    provider: str
    availability: Availability
    auth: AuthState = AuthState.UNKNOWN
    capabilities: frozenset[Capability] = frozenset()
    permissions: frozenset[Permission] = frozenset()  # Those the provider can grant.
    detail: str = ""

    def __post_init__(self) -> None:
        ProviderRef(provider=self.provider)
        require_type(self.availability, Availability, "status.availability")
        require_type(self.auth, AuthState, "status.auth")
        require_text(self.detail, "status.detail", 200, empty=True)
        object.__setattr__(self, "capabilities", frozenset(self.capabilities))
        object.__setattr__(self, "permissions", frozenset(self.permissions))


@dataclass(frozen=True, kw_only=True)
class ContextEntry:
    """One transferred item. Documents are passed by path and digest, not by content."""

    kind: ContextItemKind
    record_id: str
    text: str = ""
    path: str | None = None
    sha256: str | None = None


class CleanupLedger:
    """Which sandboxes a run opened, and which were then proved to be empty.

    An adapter names a sandbox before starting anything in it and marks it proved only after an
    independent look found no process. Anything opened and not proved is unconfirmed, however
    the run ended: a finished or cancelled task proves nothing.
    """

    def __init__(self) -> None:
        self._unproved: set[str] = set()

    def opening(self, marker: str) -> None:
        self._unproved.add(marker)

    def proved(self, marker: str) -> None:
        self._unproved.discard(marker)

    @property
    def clean(self) -> bool:
        return not self._unproved


@dataclass(frozen=True, kw_only=True)
class RunRequest:
    """Everything an adapter receives. Execution fields come only from the approved scope."""

    kind: SessionKind
    workspace_root: str
    instruction: str
    timeout_seconds: float
    permissions: frozenset[Permission] = frozenset()  # Empty means read-only.
    acceptance_criteria: tuple[str, ...] = ()
    constraints: tuple[str, ...] = ()
    exclusions: tuple[str, ...] = ()
    allowed_paths: tuple[str, ...] = ()
    context: tuple[ContextEntry, ...] = ()
    briefs: tuple[str, ...] = ()
    continue_from: str | None = None
    # Facts the adapter learns while running (identity, reason, sizes, cleanup time). They
    # survive every ending, including cancellation, and never hold provider content.
    observed: dict[str, str | int] = field(default_factory=dict, compare=False)
    ledger: CleanupLedger = field(default_factory=CleanupLedger, compare=False)
    # What a person confirmed for a live run: payload digest and provider identity.
    confirmed: Mapping[str, str] = field(default_factory=dict, compare=False)


class ProviderEventKind(StrEnum):
    TEXT = "text"
    TOOL_USE = "tool_use"
    PERMISSION_DENIED = "permission_denied"


@dataclass(frozen=True)
class ProviderEvent:
    """One normalized stream item. `text` is shown to the caller and never persisted."""

    kind: ProviderEventKind
    name: str = ""  # Tool name; persisted for execution runs.
    text: str = ""

    def __post_init__(self) -> None:
        require_type(self.kind, ProviderEventKind, "event.kind")
        require_text(self.name, "event.name", 64, empty=True)
        require_type(self.text, str, "event.text")
        if not re.fullmatch(r"[A-Za-z0-9_.:-]{0,64}", self.name):
            raise ValidationError("event.name must be a short tool identifier")
        if self.kind is not ProviderEventKind.TEXT and not self.name:
            raise ValidationError(f"{self.kind} events need a tool name")


@dataclass(frozen=True, kw_only=True)
class ProviderOutcome:
    """The last item of every stream. Success means the provider finished, nothing more."""

    text: str = ""
    error: ErrorCode | None = None
    external_session_id: str | None = None
    usage: Usage | None = None

    def __post_init__(self) -> None:
        require_type(self.text, str, "outcome.text")
        if self.error is not None:
            require_type(self.error, ErrorCode, "outcome.error")
        if self.external_session_id is not None:
            require_text(self.external_session_id, "outcome.external_session_id", 200)
        if self.usage is not None:
            require_type(self.usage, Usage, "outcome.usage")


class ProviderError(Exception):
    """A normalized failure. `message` must be safe to show and free of provider secrets."""

    def __init__(self, code: ErrorCode, message: str = "") -> None:
        super().__init__(message or code.value)
        self.code = code


class StopUnconfirmed(ProviderError):
    """The adapter could not confirm that all work it started has ended."""

    def __init__(self, message: str = "", marker: str = "") -> None:
        super().__init__(ErrorCode.PROVIDER_FAILURE, message)
        self.marker = marker  # The sandbox that could not be proved empty.


class Provider(Protocol):
    provider_id: str

    async def status(self) -> ProviderStatus:
        """Report availability without starting a run or reading credentials."""
        ...

    def run(self, request: RunRequest) -> AsyncGenerator[ProviderEvent | ProviderOutcome, None]:
        """Stream events and finish with exactly one `ProviderOutcome`.

        Cancellation, timeout and revocation arrive as task cancellation followed by
        `aclose()`. The adapter must then stop all work it started, promptly.
        """
        ...
