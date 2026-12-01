"""One explicit, authorized, bounded provider call at a time.

This is a gate and a stream pump, not an agent runtime: the provider decides how to work.
Nothing here runs unless `plan` or `execute` is called, and nothing is retried automatically.
"""

import asyncio
import hashlib
import uuid
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass, field, replace
from datetime import datetime
from enum import StrEnum

from karusu.domain import (
    MAX_MESSAGE_CHARS,
    RETIRED_STATUSES,
    Actor,
    AuthorizationError,
    ContextItemKind,
    ContextLimits,
    Decision,
    DocumentReference,
    ErrorCode,
    EventKind,
    ExecutionEvent,
    ProviderRun,
    Requirement,
    RunStatus,
    SessionKind,
    TransitionError,
    ValidationError,
)
from karusu.domain.common import require_text, utc_now
from karusu.providers import (
    AuthState,
    Availability,
    Capability,
    ContextEntry,
    Provider,
    ProviderError,
    ProviderEvent,
    ProviderEventKind,
    ProviderOutcome,
    ProviderStatus,
    RunRequest,
    StopUnconfirmed,
)
from karusu.providers.instance import LiveInstance
from karusu.providers.residents import boot_id, sandboxed
from karusu.storage import (
    CleanupBlock,
    ConflictError,
    WorkspaceStore,
    document_is_current,
)

DEFAULT_TIMEOUT_SECONDS = 600.0
MAX_TIMEOUT_SECONDS = 3600.0
MAX_EVENTS = 5000
MAX_TEXT_CHARS = 64_000


# From the decision to stop until the processes are confirmed gone.
CLEANUP_LIMIT_SECONDS = 3.0
# What an adapter may report about a run. Anything else is dropped.
OBSERVED_KEYS = (
    "reason",
    "provider_name",
    "model",
    "cli_version",
    "binary_sha256",
    "config_sha256",
    "reply_bytes",
    "reply_shape",
    "cached_input_units",
    "cache_write_units",
    "reasoning_units",
)
_UNKNOWN_WHEN_ABSENT = ("reply_shape", "output_units")  # Never guessed for a failed live run.


OTHER_INSTANCE = "another KARUSU holds live planning on this machine; close it first"


@dataclass(frozen=True, kw_only=True)
class Verification:
    """The result of looking for the processes behind blocks on live runs."""

    lifted: int = 0
    remaining: int = 0
    found: tuple[int, ...] = ()
    unknown: bool = False  # The look itself failed.


def digest(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8", errors="replace")).hexdigest()


def exact_text(text: str) -> str:
    """The text as it will be shown and sent. Line endings and tabs are normalized before
    anyone reads it; a character that cannot be shown is refused, never dropped."""
    text = text.replace("\r\n", "\n").replace("\r", "\n").replace("\t", "    ").strip()
    for position, char in enumerate(text, 1):
        if char != "\n" and not char.isprintable():
            raise ValidationError(
                f"character {position} (U+{ord(char):04X}) cannot be shown, so it cannot be sent"
            )
    return text


# Identity fields a confirmation binds, and the names they are recorded under at the start.
_BOUND = {
    "model": "bound_model",
    "cli_version": "admitted_cli",
    "binary_sha256": "binary_sha256",
    "config_sha256": "config_sha256",
}


@dataclass(frozen=True, kw_only=True)
class Confirmation:
    """A person's decision to send exactly one request: these bytes, under this disclosure,
    to this provider identity. It can start one run, once."""

    provider: str
    payload_sha256: str  # Of everything KARUSU writes to the provider.
    disclosure_sha256: str
    identity: tuple[tuple[str, str], ...]
    confirmation_id: str = field(default_factory=lambda: uuid.uuid4().hex)
    confirmed_at: datetime = field(default_factory=utc_now)
    mode: str = "per_request"

    def record(self) -> dict[str, str]:
        known = dict(self.identity)
        return {
            "confirmation": self.mode,
            "confirmed_at": self.confirmed_at.isoformat(),
            "confirmation_id": self.confirmation_id,
            "disclosure_sha256": self.disclosure_sha256,
            "payload_sha256": self.payload_sha256,
        } | {name: known.get(key, "unknown") for key, name in _BOUND.items()}


class StreamEventKind(StrEnum):
    STARTED = "started"
    TEXT = "text"
    TOOL_USE = "tool_use"
    PERMISSION_DENIED = "permission_denied"
    FINISHED = "finished"


@dataclass(frozen=True, kw_only=True)
class StreamEvent:
    """What a caller observes, numbered from 1 within one run."""

    run_id: str
    sequence: int
    kind: StreamEventKind
    name: str = ""
    text: str = ""
    status: RunStatus | None = None


@dataclass(frozen=True, kw_only=True)
class RunResult:
    """`text` exists only here; persisting any of it is a separate, explicit act."""

    status: RunStatus
    error: ErrorCode | None
    run: ProviderRun
    text: str = ""
    truncated: bool = False
    denied_tools: tuple[str, ...] = ()
    provider_stopped: bool = True  # False leaves the run unfinished until a human abandons it.


EventHandler = Callable[[StreamEvent], None]


class Dispatcher:
    def __init__(
        self,
        store: WorkspaceStore,
        providers: Iterable[Provider],
        *,
        limits: ContextLimits | None = None,
        poll_seconds: float = 0.1,
        status_timeout_seconds: float = 10.0,
        stop_grace_seconds: float = 5.0,
        cleanup_limit_seconds: float = CLEANUP_LIMIT_SECONDS,
        live_providers: Iterable[str] = (),
        exclusion: LiveInstance | None = None,
        scan: Callable[[], set[int]] = sandboxed,
    ) -> None:
        self._store = store
        self._providers: dict[str, Provider] = {}
        for provider in providers:
            if provider.provider_id in self._providers:
                raise ValidationError(f"provider {provider.provider_id} is registered twice")
            self._providers[provider.provider_id] = provider
        self._limits = limits or ContextLimits()
        self._poll = poll_seconds
        self._cleanup_limit = cleanup_limit_seconds
        # Live providers, known even where none is registered: their saved runs need proof.
        self._live = set(live_providers) | {
            name
            for name, provider in self._providers.items()
            if getattr(provider, "requires_confirmation", False)
        }
        self._exclusion = exclusion or LiveInstance()
        self._scan = scan
        self._driving: set[str] = set()  # Runs this process is conducting now.
        self._status_timeout = status_timeout_seconds
        self._grace = stop_grace_seconds

    async def discover(self, only: Sequence[str] | None = None) -> tuple[ProviderStatus, ...]:
        """Status of registered providers, in registration order; `only` limits which."""
        return tuple(
            [
                await self._status(provider)
                for name, provider in self._providers.items()
                if only is None or name in only
            ]
        )

    @property
    def cleanup_blocked(self) -> bool:
        """Whether anything lacks proof that its processes are gone, which forbids live runs."""
        return bool(self.blocks())

    def blocks(self) -> tuple[CleanupBlock, ...]:
        return self._store.cleanup_blocks(self._live, driving=frozenset(self._driving))

    def verify_absence(self) -> Verification:
        """Lift blocks only where a look now finds no process of any KARUSU sandbox and the
        current boot can be identified. A restart alone proves nothing. Nothing is killed
        here. A process that is found, or a look that fails, leaves the block in place."""
        blocks, boot = self.blocks(), boot_id()
        if not blocks:
            return Verification()
        try:
            found = self._scan()
        except OSError:
            return Verification(remaining=len(blocks), unknown=True)
        if found or not boot:
            return Verification(
                remaining=len(blocks), found=tuple(sorted(found)), unknown=not found
            )
        for block in blocks:
            restarted = block.boot_id and block.boot_id != boot
            method = "scan_after_restart" if restarted else "scan"
            self._store.record_absence(block, method=method, boot_id=boot)
        return Verification(lifted=len(blocks))

    def confirmation(self, provider_id: str, instruction: str) -> Confirmation:
        """What a person confirms now, derived from the provider and not from the caller.
        Its identity is the one established by the latest readiness check."""
        provider = self._providers[provider_id]
        return Confirmation(
            provider=provider_id,
            payload_sha256=digest(provider.payload(exact_text(instruction))),
            disclosure_sha256=digest(provider.disclosure()),
            identity=tuple(sorted(provider.identity().items())),
        )

    def confirms(self, given: Confirmation | None, provider_id: str, instruction: str) -> bool:
        """Whether an unused confirmation covers exactly this text and disclosure."""
        if given is None or exact_text(instruction) != instruction:
            return False
        expected = self.confirmation(provider_id, instruction)
        return (
            given.provider == provider_id
            and given.payload_sha256 == expected.payload_sha256
            and given.disclosure_sha256 == expected.disclosure_sha256
            and not self._store.confirmation_used(given.confirmation_id)
        )

    def abandon(self, run_id: str, actor: Actor) -> None:
        """Abandonment ends a record. It is never evidence that processes are gone."""
        if any(block.run_id == run_id for block in self.blocks()):
            self._store.record_unconfirmed_cleanup(run_id, {})
        self._store.abandon_run(run_id, actor)

    async def plan(
        self,
        session_id: str,
        provider_id: str,
        instruction: str,
        *,
        actor: Actor,
        transfer_ids: Sequence[str] = (),
        continue_session: bool = False,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        on_event: EventHandler | None = None,
        cancel: asyncio.Event | None = None,
        confirmation: Confirmation | None = None,
    ) -> RunResult:
        """One read-only planning turn."""
        require_text(instruction, "instruction", MAX_MESSAGE_CHARS)
        return await self._dispatch(
            SessionKind.PLANNING,
            session_id,
            provider_id,
            instruction,
            actor,
            transfer_ids,
            continue_session,
            timeout_seconds,
            on_event,
            cancel,
            confirmation,
        )

    async def execute(
        self,
        session_id: str,
        provider_id: str,
        *,
        actor: Actor,
        transfer_ids: Sequence[str] = (),
        continue_session: bool = False,
        timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
        on_event: EventHandler | None = None,
        cancel: asyncio.Event | None = None,
    ) -> RunResult:
        """One attempt at an authorized mission. The instruction is the approved objective."""
        return await self._dispatch(
            SessionKind.EXECUTION,
            session_id,
            provider_id,
            None,
            actor,
            transfer_ids,
            continue_session,
            timeout_seconds,
            on_event,
            cancel,
        )

    async def _dispatch(
        self,
        kind: SessionKind,
        session_id: str,
        provider_id: str,
        instruction: str | None,
        actor: Actor,
        transfer_ids: Sequence[str],
        continue_session: bool,
        timeout_seconds: float,
        on_event: EventHandler | None,
        cancel: asyncio.Event | None,
        confirmation: Confirmation | None = None,
    ) -> RunResult:
        if not 0 < timeout_seconds <= MAX_TIMEOUT_SECONDS:
            raise ValidationError(f"timeout must be above 0 and at most {MAX_TIMEOUT_SECONDS}s")
        provider = self._providers.get(provider_id)
        if provider is None:
            raise ProviderError(ErrorCode.UNAVAILABLE, "provider is not registered")
        authorized: dict[str, str] = {}
        live = getattr(provider, "requires_confirmation", False)
        if kind is SessionKind.PLANNING and live:
            self._require_unblocked()
            if transfer_ids or continue_session:
                raise AuthorizationError("a live request carries only the confirmed text")
            if not self.confirms(confirmation, provider_id, instruction or ""):
                raise AuthorizationError("this request has not been confirmed by a person")
            authorized = confirmation.record()
        if live and not self._exclusion.acquire():
            raise ProviderError(ErrorCode.UNAVAILABLE, OTHER_INSTANCE)
        try:
            status = await self._status(provider)
            if live:
                self._require_unblocked()  # A readiness check may itself have failed.
                self._require_no_sandbox()
                if authorized and confirmation.identity != tuple(
                    sorted(provider.identity().items())
                ):
                    raise AuthorizationError("the provider changed since this was confirmed")
            self._require_usable(status, kind, continue_session)
            if cancel is not None and cancel.is_set():
                raise TransitionError("run was cancelled before it started")

            # One transaction, with no await inside: what is checked is what gets dispatched.
            with self._store.transaction():
                session = self._store.get_session(session_id)
                if session.kind is not kind:
                    raise AuthorizationError(f"operation requires a {kind} session")
                scope = None
                if session.mission_id is not None:
                    scope = self._store.get_mission(session.mission_id).scope
                permissions = frozenset(scope.permissions if scope else ())
                if not permissions <= status.permissions:
                    raise ProviderError(
                        ErrorCode.UNSUPPORTED_CAPABILITY,
                        "provider cannot grant every permission in the approved scope",
                    )
                entries, briefs, size = self._context(session_id, transfer_ids)
                continue_from = None
                if continue_session:
                    continue_from = self._store.continuation_for(session_id, provider_id)
                    if continue_from is None:
                        raise ProviderError(
                            ErrorCode.CONTINUATION_UNAVAILABLE,
                            "this session has no provider session to continue",
                        )
                request = RunRequest(
                    kind=kind,
                    workspace_root=self._store.workspace.repository.root,
                    instruction=scope.objective if scope else instruction,
                    timeout_seconds=timeout_seconds,
                    permissions=permissions,
                    acceptance_criteria=scope.acceptance_criteria if scope else (),
                    constraints=scope.constraints if scope else (),
                    exclusions=scope.exclusions if scope else (),
                    allowed_paths=scope.allowed_paths if scope else (),
                    context=entries,
                    briefs=briefs,
                    continue_from=continue_from,
                    confirmed=(
                        dict(confirmation.identity)
                        | {"payload_sha256": confirmation.payload_sha256}
                        if authorized
                        else {}
                    ),
                )
                run = self._store.begin_run(
                    session_id,
                    provider_id,
                    actor,
                    context_bytes=size,
                    continuation=continue_session,
                    annotations=authorized | ({"boot_id": boot_id()} if live else {}),
                )
            return await self._drive(provider, request, run, on_event, cancel)
        finally:
            if live:
                self._exclusion.release()

    def _require_unblocked(self) -> None:
        if self.cleanup_blocked:
            raise ProviderError(
                ErrorCode.UNAVAILABLE, "an earlier cleanup was not confirmed; run blocked"
            )

    def _require_no_sandbox(self) -> None:
        """A net for orphans no record knows about. Exclusion is the instance claim's job."""
        try:
            found = self._scan()
        except OSError as error:
            raise ProviderError(
                ErrorCode.UNAVAILABLE, "processes could not be examined; run blocked"
            ) from error
        if found:
            listed = " ".join(map(str, sorted(found)[:8]))
            raise ProviderError(
                ErrorCode.UNAVAILABLE, f"a KARUSU sandbox is still running (PID {listed})"
            )

    async def _status(self, provider: Provider) -> ProviderStatus:
        live = getattr(provider, "requires_confirmation", False)
        unavailable = ProviderStatus(
            provider=provider.provider_id,
            availability=Availability.UNAVAILABLE,
            detail="status check failed",
        )
        if live and not self._exclusion.acquire():
            return replace(unavailable, detail=OTHER_INSTANCE)
        try:
            async with asyncio.timeout(self._status_timeout):
                status = await provider.status()
        except StopUnconfirmed as failure:
            self._store.record_unconfirmed_probe(provider.provider_id, failure.marker, boot_id())
            if (task := asyncio.current_task()) is not None and task.cancelling():
                raise asyncio.CancelledError from failure
            return replace(unavailable, detail="cleanup of a readiness check was not confirmed")
        except Exception:  # A broken adapter is unavailable, not a crash. Details may be unsafe.
            status = None
        finally:
            if live:
                self._exclusion.release()
        if isinstance(status, ProviderStatus) and status.provider == provider.provider_id:
            return status
        return unavailable

    @staticmethod
    def _require_usable(status: ProviderStatus, kind: SessionKind, continuing: bool) -> None:
        if status.availability is not Availability.AVAILABLE:
            raise ProviderError(ErrorCode.UNAVAILABLE, "provider is not available")
        if status.auth is AuthState.UNAUTHENTICATED:
            raise ProviderError(ErrorCode.UNAUTHENTICATED, "provider reports no authentication")
        needed = {Capability.PERMISSION_CONTROL, Capability(kind.value)}
        if continuing:
            needed.add(Capability.SESSION_CONTINUATION)
        missing = needed - status.capabilities
        if missing:
            raise ProviderError(
                ErrorCode.UNSUPPORTED_CAPABILITY,
                f"provider lacks: {', '.join(sorted(missing))}",
            )

    def _context(
        self, session_id: str, transfer_ids: Sequence[str]
    ) -> tuple[tuple[ContextEntry, ...], tuple[str, ...], int]:
        """Resolve only the named transfers, refusing anything retired, changed or oversized."""
        incoming = {transfer.id: transfer for transfer in self._store.incoming_context(session_id)}
        entries: dict[str, ContextEntry] = {}
        briefs: list[str] = []
        size = 0
        for transfer_id in dict.fromkeys(transfer_ids):
            transfer = incoming.get(transfer_id)
            if transfer is None:
                raise ProviderError(
                    ErrorCode.CONTEXT_REJECTED, "transfer was not addressed to this session"
                )
            size += transfer.size_bytes
            if transfer.brief:
                briefs.append(transfer.brief)
            for record in self._store.context_records(transfer.id):
                entries[record.id] = self._entry(record)
        try:
            self._limits.check(len(entries), size)
        except ValidationError as error:
            raise ProviderError(ErrorCode.CONTEXT_REJECTED, str(error)) from error
        return tuple(entries.values()), tuple(briefs), size

    def _entry(self, record: Requirement | Decision | DocumentReference) -> ContextEntry:
        if isinstance(record, DocumentReference):
            if not document_is_current(self._store.workspace, record):
                raise ProviderError(
                    ErrorCode.CONTEXT_REJECTED, f"document changed since transfer: {record.id}"
                )
            return ContextEntry(
                kind=ContextItemKind.DOCUMENT,
                record_id=record.id,
                text=record.title,
                path=record.path,
                sha256=record.sha256,
            )
        if record.status in RETIRED_STATUSES:
            raise ProviderError(
                ErrorCode.CONTEXT_REJECTED, f"{record.id} was {record.status} after transfer"
            )
        if isinstance(record, Decision):
            text = f"{record.statement}\n{record.rationale}".strip()
            return ContextEntry(kind=ContextItemKind.DECISION, record_id=record.id, text=text)
        return ContextEntry(
            kind=ContextItemKind.REQUIREMENT, record_id=record.id, text=record.statement
        )

    async def _drive(
        self,
        provider: Provider,
        request: RunRequest,
        run: ProviderRun,
        on_event: EventHandler | None,
        cancel: asyncio.Event | None,
    ) -> RunResult:
        loop = asyncio.get_running_loop()
        deadline = loop.time() + request.timeout_seconds
        sequence = 0
        started = loop.time()
        denied: list[str] = []
        stream = pending = outcome = status = error = None

        def emit(kind: StreamEventKind, **values: object) -> None:
            nonlocal sequence
            sequence += 1
            if on_event is not None:
                on_event(StreamEvent(run_id=run.id, sequence=sequence, kind=kind, **values))

        def interruption() -> RunStatus | None:
            """Checked before and after every wait, so a late completion never wins."""
            if cancel is not None and cancel.is_set():
                return RunStatus.CANCELLED
            if not self._store.run_is_authorized(run.id):
                return RunStatus.REVOKED
            if loop.time() >= deadline:
                return RunStatus.TIMED_OUT
            return None

        try:
            self._driving.add(run.id)
            emit(StreamEventKind.STARTED)
            while status is None:
                if status := interruption():
                    break
                try:
                    if stream is None:
                        stream = provider.run(request)
                    if pending is None:
                        pending = asyncio.ensure_future(anext(stream))
                    wait = max(0.0, min(self._poll, deadline - loop.time()))
                    done, _ = await asyncio.wait({pending}, timeout=wait)
                    if not done:
                        continue
                    if status := interruption():
                        break
                    item, pending = pending.result(), None
                    if isinstance(item, ProviderOutcome):
                        outcome, error = item, item.error
                        status = RunStatus.FAILED if error else RunStatus.COMPLETED
                        break
                    if not isinstance(item, ProviderEvent) or sequence > MAX_EVENTS:
                        raise ProviderError(ErrorCode.PROTOCOL_ERROR)
                except StopAsyncIteration:
                    status, error = RunStatus.FAILED, ErrorCode.PROTOCOL_ERROR
                    break
                except ProviderError as failure:
                    status, error = RunStatus.FAILED, failure.code
                    break
                except Exception:  # Unknown adapter errors are normalized, not echoed.
                    status, error = RunStatus.FAILED, ErrorCode.PROVIDER_FAILURE
                    break
                if item.kind is ProviderEventKind.PERMISSION_DENIED:
                    denied.append(item.name)
                if not self._record_activity(run, item):
                    status = RunStatus.REVOKED
                    break
                emit(
                    StreamEventKind(item.kind.value),
                    name=item.name,
                    text=item.text[:MAX_TEXT_CHARS],
                )
        except BaseException as interrupted:
            # The caller cancelled the task, or its event handler or the store failed.
            cancelled = isinstance(interrupted, asyncio.CancelledError)
            ending = RunStatus.CANCELLED if cancelled else RunStatus.INTERRUPTED
            await self._conclude(provider, request, run, ending, started, stream, pending)
            raise

        stopped, recorded = await self._conclude(
            provider, request, run, status, started, stream, pending, error, outcome
        )
        if recorded is None:  # Cleanup unconfirmed: never a completion or a cancellation.
            status, error, outcome = RunStatus.FAILED, ErrorCode.PROVIDER_FAILURE, None
            stopped = False
        else:
            status, error, outcome = recorded
        emit(StreamEventKind.FINISHED, status=status)
        text = outcome.text if outcome else ""
        return RunResult(
            status=status,
            error=error,
            run=self._store.get_run(run.id),
            text=text[:MAX_TEXT_CHARS],
            truncated=len(text) > MAX_TEXT_CHARS,
            denied_tools=tuple(denied),
            provider_stopped=stopped,
        )

    async def _conclude(
        self,
        provider: Provider,
        request: RunRequest,
        run: ProviderRun,
        status: RunStatus,
        started: float,
        stream: object,
        pending: asyncio.Future | None,
        error: ErrorCode | None = None,
        outcome: ProviderOutcome | None = None,
    ) -> tuple[bool, tuple[RunStatus, ErrorCode | None, ProviderOutcome | None] | None]:
        """Stop the provider and record the ending, even if stopping is itself interrupted."""
        decided = asyncio.get_running_loop().time()
        stopped = False
        try:
            stopped = await self._stop(stream, pending)
        finally:
            try:
                recorded = self._record(
                    provider, request, run, status, started, decided, stopped, error, outcome
                )
            finally:
                self._driving.discard(run.id)  # Without a record, the missing proof blocks.
        return stopped, recorded

    def _record(
        self,
        provider: Provider,
        request: RunRequest,
        run: ProviderRun,
        status: RunStatus,
        started: float,
        decided: float,
        stopped: bool,
        error: ErrorCode | None = None,
        outcome: ProviderOutcome | None = None,
    ) -> tuple[RunStatus, ErrorCode | None, ProviderOutcome | None] | None:
        """Record how a run ended. None means cleanup was not confirmed in time."""
        now = asyncio.get_running_loop().time()
        observed = request.observed
        # The adapter times its own stop; the longer of the two measurements counts.
        cleanup_ms = max(int((now - decided) * 1000), int(observed.get("cleanup_ms", 0)))
        # A stopped task is necessary but proves nothing: every opened sandbox needs proof.
        confirmed = stopped and request.ledger.clean and cleanup_ms <= self._cleanup_limit * 1000
        facts: dict[str, str | int] = {
            key: value[:200] if isinstance(value, str) else value
            for key, value in observed.items()
            if key in OBSERVED_KEYS
        }
        if status is not RunStatus.COMPLETED and getattr(provider, "requires_confirmation", False):
            if outcome and outcome.usage and outcome.usage.output_tokens is not None:
                facts["output_units"] = outcome.usage.output_tokens
            for key in _UNKNOWN_WHEN_ABSENT:
                facts.setdefault(key, "unknown")
        facts["duration_ms"] = int((now - started) * 1000)
        facts["cleanup_ms"] = cleanup_ms
        facts["cleanup"] = "confirmed" if confirmed else "unconfirmed"
        if status is RunStatus.FAILED:
            facts.setdefault("reason", error.value if error else status.value)
        else:
            facts["reason"] = status.value
        if not confirmed:
            self._store.record_unconfirmed_cleanup(run.id, facts)
            return None
        if self._is_open(run.id):
            try:
                self._store.finish_run(
                    run.id,
                    status,
                    error=error,
                    external_session_id=outcome.external_session_id if outcome else None,
                    usage=outcome.usage if outcome else None,
                    facts=facts,
                )
            except ConflictError:  # The provider handed back another session's identifier.
                status, error, outcome = RunStatus.FAILED, ErrorCode.PROTOCOL_ERROR, None
                facts["reason"] = error.value
                self._store.finish_run(run.id, status, error=error, facts=facts)
        else:  # Ended elsewhere meanwhile, for example by cancelling its mission.
            self._store.record_cleanup(run.id, facts)
        return status, error, outcome

    def _is_open(self, run_id: str) -> bool:
        return self._store.get_run(run_id).status is RunStatus.RUNNING

    def _record_activity(self, run: ProviderRun, event: ProviderEvent) -> bool:
        """Persist tool use for execution runs. False means authority ended meanwhile."""
        if run.mission_id is None or event.kind is ProviderEventKind.TEXT:
            return True
        denied = event.kind is ProviderEventKind.PERMISSION_DENIED
        try:
            self._store.record_event(
                ExecutionEvent(
                    workspace_id=run.workspace_id,
                    kind=EventKind.ERROR if denied else EventKind.ACTIVITY,
                    summary=f"{'Permission denied' if denied else 'Tool used'}: {event.name}",
                    session_id=run.session_id,
                    mission_id=run.mission_id,
                    attributes={"run_id": run.id},
                )
            )
        except (AuthorizationError, TransitionError):
            return False
        return True

    async def _stop(self, stream: object, pending: asyncio.Future | None) -> bool:
        """Cancel and close the provider stream within the grace period."""
        if pending is not None:
            pending.cancel()
            done, _ = await asyncio.wait({pending}, timeout=self._grace)
            if not done:
                return False
            if not pending.cancelled() and isinstance(pending.exception(), StopUnconfirmed):
                return False
        if stream is None:
            return True
        close = getattr(stream, "aclose", None)
        if close is None:  # Not an async generator: stopping cannot be confirmed.
            return False
        closing = asyncio.ensure_future(close())
        done, _ = await asyncio.wait({closing}, timeout=self._grace)
        if not done:
            closing.cancel()
            return False
        return closing.exception() is None
