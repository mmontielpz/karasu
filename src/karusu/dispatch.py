"""One explicit, authorized, bounded provider call at a time.

This is a gate and a stream pump, not an agent runtime: the provider decides how to work.
Nothing here runs unless `plan` or `execute` is called, and nothing is retried automatically.
"""

import asyncio
from collections.abc import Callable, Iterable, Sequence
from dataclasses import dataclass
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
from karusu.domain.common import require_text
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
from karusu.storage import ConflictError, WorkspaceStore, document_is_current

DEFAULT_TIMEOUT_SECONDS = 600.0
MAX_TIMEOUT_SECONDS = 3600.0
MAX_EVENTS = 5000
MAX_TEXT_CHARS = 64_000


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
    ) -> None:
        self._store = store
        self._providers: dict[str, Provider] = {}
        for provider in providers:
            if provider.provider_id in self._providers:
                raise ValidationError(f"provider {provider.provider_id} is registered twice")
            self._providers[provider.provider_id] = provider
        self._limits = limits or ContextLimits()
        self._poll = poll_seconds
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
    ) -> RunResult:
        if not 0 < timeout_seconds <= MAX_TIMEOUT_SECONDS:
            raise ValidationError(f"timeout must be above 0 and at most {MAX_TIMEOUT_SECONDS}s")
        provider = self._providers.get(provider_id)
        if provider is None:
            raise ProviderError(ErrorCode.UNAVAILABLE, "provider is not registered")
        status = await self._status(provider)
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
            )
            run = self._store.begin_run(
                session_id,
                provider_id,
                actor,
                context_bytes=size,
                continuation=continue_session,
            )
        return await self._drive(provider, request, run, on_event, cancel)

    async def _status(self, provider: Provider) -> ProviderStatus:
        try:
            async with asyncio.timeout(self._status_timeout):
                status = await provider.status()
        except Exception:  # A broken adapter is unavailable, not a crash. Details may be unsafe.
            status = None
        if isinstance(status, ProviderStatus) and status.provider == provider.provider_id:
            return status
        return ProviderStatus(
            provider=provider.provider_id,
            availability=Availability.UNAVAILABLE,
            detail="status check failed",
        )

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
            if await self._stop(stream, pending) and self._is_open(run.id):
                cancelled = isinstance(interrupted, asyncio.CancelledError)
                self._store.finish_run(
                    run.id, RunStatus.CANCELLED if cancelled else RunStatus.INTERRUPTED
                )
            raise

        stopped = await self._stop(stream, pending)
        if stopped and self._is_open(run.id):
            try:
                self._store.finish_run(
                    run.id,
                    status,
                    error=error,
                    external_session_id=outcome.external_session_id if outcome else None,
                    usage=outcome.usage if outcome else None,
                )
            except ConflictError:  # The provider handed back another session's identifier.
                status, error, outcome = RunStatus.FAILED, ErrorCode.PROTOCOL_ERROR, None
                self._store.finish_run(run.id, status, error=error)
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
