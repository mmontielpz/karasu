"""The workspace's application layer: what the interface can ask for.

It composes the store, the dispatcher and the simulated provider. Every rule is the domain's:
this module asks for transitions and shows what the store allowed. Use it from one event loop.
"""

import asyncio
from collections.abc import Callable, Coroutine, Sequence
from dataclasses import dataclass, replace
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from karusu.app.location import (
    Preferences,
    WorkspaceError,
    WorkspaceLock,
    default_state_directory,
    load_preferences,
    open_store,
    save_preferences,
    workspace_directory,
)
from karusu.app.providers import (
    LIVE_PROVIDERS,
    SIMULATED_PLANNER,
    Planner,
    ProviderReport,
    live_planner,
    provider_label,
    provider_reports,
)
from karusu.app.status import Action, MissionSituation, assess, latest_run
from karusu.app.timeline import REASONS, UNCONFIRMED, Entry, planning_timeline
from karusu.dispatch import (
    Confirmation,
    Dispatcher,
    RunResult,
    StreamEvent,
    StreamEventKind,
    Verification,
    exact_text,
)
from karusu.domain import (
    MAX_MESSAGE_CHARS,
    RETIRED_STATUSES,
    Actor,
    ActorKind,
    AgentSession,
    AuthorizationError,
    Conversation,
    Decision,
    DocumentReference,
    DomainError,
    EventKind,
    ExecutionEvent,
    ExecutionScope,
    Message,
    Mission,
    MissionReport,
    MissionStatus,
    Outcome,
    ProviderRef,
    ProviderRun,
    RecordStatus,
    Requirement,
    RunStatus,
    SessionKind,
    SessionStatus,
    TransitionError,
    ValidationError,
)
from karusu.environment import EnvironmentReport, inspect_environment
from karusu.providers import Provider, ProviderError
from karusu.providers.instance import LiveInstance
from karusu.providers.simulated import SIMULATED_PROVIDER_ID, Scenario, SimulatedProvider
from karusu.repository import RepositoryError, RepositorySnapshot, find_root, inspect
from karusu.storage import StorageError, WorkspaceStore, describe_document, document_is_current

# Declared, not authenticated: whoever uses this local interface acts as the human.
HUMAN = Actor(ActorKind.HUMAN, "local user")
AGENT = Actor(ActorKind.AGENT, "simulated agent")
MAX_SHOWN_MESSAGES = 200
MAX_SHOWN_EVENTS = 300
MAX_STREAM_ITEMS = 500
RUN_TIMEOUT_SECONDS = 600.0
SHUTDOWN_SECONDS = 10.0

# What a failed request can raise. Messages from these are written to be shown.
EXPECTED_ERRORS = (DomainError, StorageError, ProviderError, RepositoryError, OSError)

Listener = Callable[[], None]
Notice = Callable[[str, str], None]  # message, severity: information, warning or error


@dataclass
class LiveRun:
    """An execution run this process is driving."""

    mission_id: str
    cancel: asyncio.Event
    run_id: str | None = None
    last_event: StreamEventKind | None = None


@dataclass(frozen=True)
class ExecutionView:
    mission: Mission | None
    run: ProviderRun | None  # The mission's latest run.
    live: bool
    last_event: StreamEventKind | None
    situation: MissionSituation
    attempts_used: int
    history: tuple[ExecutionEvent, ...]
    stream: tuple[StreamEvent, ...]  # This session's live output; never persisted.


class WorkspaceController:
    def __init__(
        self,
        store: WorkspaceStore,
        directory: Path,
        snapshot: RepositorySnapshot,
        *,
        lock: WorkspaceLock | None = None,
        provider: SimulatedProvider | None = None,
        live: tuple[Provider, Planner] | None = None,
        created: bool = False,
    ) -> None:
        self.store = store
        self.directory = directory
        self.repository: RepositorySnapshot = snapshot
        self.repository_problem = ""
        self.environment: EnvironmentReport | None = None
        self.providers: tuple[ProviderReport, ...] = ()
        self.created = created
        self.preferences: Preferences = load_preferences(directory)
        self.provider = provider or SimulatedProvider()
        if self.preferences.scenario in {scenario.value for scenario in Scenario}:
            self.provider.scenario = Scenario(self.preferences.scenario)
        self._instance = LiveInstance()
        self._claimed = False  # Held from choosing the live planner until closing.
        self._dispatcher = Dispatcher(
            store,
            [self.provider, *([live[0]] if live else [])],
            live_providers=LIVE_PROVIDERS,
            exclusion=self._instance,
        )
        self.planners = (SIMULATED_PLANNER, *([live[1]] if live else []))
        self.planner = SIMULATED_PLANNER  # Live use is always chosen by the person.
        self.planner_readiness = ""
        self.planner_ready = True
        self.planning_outcome = ""  # How the latest attempt in this session ended.
        self.activity_subject = "mission"  # Or "planning": whichever was chosen last.
        self._checking: asyncio.Task | None = None  # The latest readiness check.
        self._checks: set[asyncio.Task] = set()  # Every one still running.
        self._lock = lock
        self._listeners: list[Listener] = []
        self._notice: Notice = lambda message, severity: None
        self._planning_task: asyncio.Task | None = None
        self._execution_task: asyncio.Task | None = None
        self._planning_cancel: asyncio.Event | None = None
        self.planning_partial = ""
        self.live: LiveRun | None = None
        self._stream: dict[str, list[StreamEvent]] = {}  # By mission.
        self._closed = False
        self.planning_session = self._open_planning_session()
        self.conversation = self._open_conversation()

    @classmethod
    async def open(
        cls,
        path: Path | str,
        state_directory: Path | str | None = None,
        *,
        provider: SimulatedProvider | None = None,
        offer_live: bool = False,
        live: tuple[Provider, Planner] | None = None,
    ) -> "WorkspaceController":
        """Open the workspace of the repository containing `path`."""
        root = await find_root(path)
        snapshot = await inspect(root)
        state = Path(state_directory or default_state_directory()).expanduser().resolve()
        if state.is_relative_to(root):
            raise WorkspaceError("the state directory must be outside the repository")
        directory = workspace_directory(state, root)
        lock = WorkspaceLock(directory)
        store = None
        try:
            store, created = open_store(directory, snapshot)
            return cls(
                store,
                directory,
                snapshot,
                lock=lock,
                provider=provider,
                live=live
                or (live_planner(store.workspace.repository.root) if offer_live else None),
                created=created,
            )
        except BaseException:
            if store is not None:
                store.close()
            lock.release()
            raise

    # Observation

    def subscribe(self, listener: Listener, notice: Notice | None = None) -> None:
        self._listeners.append(listener)
        if notice is not None:
            self._notice = notice

    def _changed(self) -> None:
        for listener in self._listeners:
            listener()

    def _report_error(self, context: str, error: Exception) -> None:
        self._notice(f"{context}: {error}", "error")

    async def refresh_repository(self) -> None:
        try:
            self.repository = await inspect(self.repository.root)
            self.repository_problem = ""
        except (RepositoryError, OSError) as error:
            self.repository_problem = str(error)
        self._changed()

    async def refresh_environment(self) -> None:
        self.environment = await inspect_environment(self.repository.root)
        # A live provider's program runs only once the person has chosen it.
        chosen = {SIMULATED_PROVIDER_ID, self.planner.provider}
        self.providers = provider_reports(
            await self._dispatcher.discover(only=tuple(chosen)),
            offered=tuple(p.provider for p in self.planners if p.live),
        )
        self._changed()

    def save_preferences(self) -> None:
        try:
            save_preferences(self.directory, self.preferences)
        except OSError as error:
            self._report_error("Preferences were not saved", error)

    def set_scenario(self, scenario: Scenario) -> None:
        self.provider.scenario = scenario
        self.preferences.scenario = scenario.value
        self.save_preferences()
        self._changed()

    # Planning

    def _open_planning_session(self, planner: str = SIMULATED_PROVIDER_ID) -> AgentSession:
        for session in reversed(self.store.list_sessions(status=SessionStatus.OPEN)):
            if session.kind is SessionKind.PLANNING and (
                session.provider and session.provider.provider == planner
            ):
                return session
        session = AgentSession(
            workspace_id=self.store.workspace.id,
            kind=SessionKind.PLANNING,
            provider=ProviderRef(provider=planner),
        )
        self.store.add_session(session)
        return session

    def _open_conversation(self) -> Conversation:
        existing = self.store.list_conversations()
        if existing:
            return existing[-1]
        conversation = Conversation(workspace_id=self.store.workspace.id, title="Planning")
        self.store.add_conversation(conversation)
        return conversation

    def messages(self, after: int = 0) -> tuple[Message, ...]:
        """The latest messages recorded after `after`, oldest first."""
        found: list[Message] = []
        while page := self.store.list_messages(self.conversation.id, after=after, limit=500):
            found = [*found, *page][-MAX_SHOWN_MESSAGES:]
            after = page[-1].sequence
        return tuple(found)

    def timeline(self) -> tuple[Entry, ...]:
        """Messages and requests with their recorded endings, oldest first."""
        return planning_timeline(self.store, self.messages(), running=self.planning_busy)

    def planning_activity(self) -> tuple[Entry, ...]:
        """What the activity pane shows for planning: nothing while a mission is its subject."""
        if self._closed or self.live is not None:
            return ()
        if self.activity_subject == "mission" and self.selected_mission() is not None:
            return ()
        entries = self.timeline()
        return entries if any(entry.run is not None for entry in entries) else ()

    @property
    def can_switch_activity(self) -> bool:
        if self._closed or self.live is not None or self.selected_mission() is None:
            return False
        return bool(self.store.list_runs()) and any(e.run is not None for e in self.timeline())

    def switch_activity(self) -> None:
        """The person's change of subject. Nothing else moves it away from what they chose."""
        self.activity_subject = "mission" if self.planning_activity() else "planning"
        self._changed()

    @property
    def cleanup_blocked(self) -> bool:
        return not self._closed and self._dispatcher.cleanup_blocked

    def confirm(self, text: str) -> Confirmation:
        """The person's confirmation of exactly this text and what they were just told."""
        return self._dispatcher.confirmation(self.planner.provider, text)

    def decided(self, confirmation: Confirmation) -> Confirmation:
        """The same confirmation, timed at the moment the person decided."""
        return replace(confirmation, confirmed_at=datetime.now(UTC))

    def speaker(self, message: Message) -> str:
        """Who wrote an agent message, from the provider its session is bound to."""
        provider = self.store.get_session(message.session_id).provider
        return "Agent" if provider is None else provider_label(provider.provider)

    def next_planner(self) -> None:
        """Choose the next planner and check it. Nothing is sent to any model."""
        if self.planning_busy:
            raise ValidationError("wait for the current reply, or stop it")
        position = self.planners.index(self.planner)
        self.planner = self.planners[(position + 1) % len(self.planners)]
        self.planning_session = self._open_planning_session(self.planner.provider)
        self.planning_outcome = ""
        self.check_planner()

    def check_planner(self) -> asyncio.Task | None:
        """Ask the chosen planner whether it is ready. Live checks make no model request."""
        if not self.planner.live:
            self.planner_ready, self.planner_readiness = True, ""
            self._changed()
            return None
        self._claimed = self._claimed or self._instance.acquire()
        self.planner_ready, self.planner_readiness = False, "Checking readiness…"
        chosen = self.planner

        earlier = tuple(self._checks)

        async def check() -> None:
            if earlier:  # One readiness check at a time: two would see each other's sandbox.
                await asyncio.wait(earlier)
            if self._closed or self.planner is not chosen:
                return
            statuses = await self._dispatcher.discover(only=(chosen.provider,))
            if self._closed or self.planner is not chosen:
                return
            (status,) = statuses
            self.planner_ready = status.availability == "available"
            self.planner_readiness = status.detail
            self._changed()

        self._checking = asyncio.get_running_loop().create_task(check())
        self._checks.add(self._checking)
        self._checking.add_done_callback(self._checks.discard)
        self._changed()
        return self._checking

    @property
    def planning_busy(self) -> bool:
        return self._planning_task is not None and not self._planning_task.done()

    def send(self, text: str, confirmation: Confirmation | None = None) -> asyncio.Task:
        """Record the human's message, then ask the planning provider for a reply."""
        if self.planning_busy:
            raise ValidationError("wait for the current reply, or stop it")
        if self.planner.live and self.cleanup_blocked:
            raise ValidationError("a cleanup was not confirmed; live requests are blocked")
        if self.unfinished_planning_run() is not None:
            raise ValidationError("abandon the unfinished request first")
        if not self.planner_ready:
            raise ValidationError(f"{self.planner.label} is not ready")
        content = exact_text(text) if self.planner.live else text.strip()
        if self.planner.live and not self._dispatcher.confirms(
            confirmation, self.planner.provider, content
        ):
            raise ValidationError("confirm this request before it is sent")
        self.planning_outcome = ""
        self.activity_subject = "planning"
        asked = self._message(ActorKind.HUMAN, content)
        self.store.add_message(asked)
        self._planning_cancel = asyncio.Event()
        self.planning_partial = ""
        self._planning_task = self._start(
            self._plan(asked, self._planning_cancel, confirmation), "Planning"
        )
        self._changed()
        return self._planning_task

    def _message(
        self, author: ActorKind, content: str, session: AgentSession | None = None
    ) -> Message:
        return Message(
            workspace_id=self.store.workspace.id,
            conversation_id=self.conversation.id,
            session_id=(session or self.planning_session).id,
            author=author,
            content=content,
        )

    async def _plan(
        self, asked: Message, cancel: asyncio.Event, confirmation: Confirmation | None
    ) -> RunResult:
        session, planner = self.planning_session, self.planner
        instruction = asked.content

        def on_event(event: StreamEvent) -> None:
            if event.kind is StreamEventKind.TEXT:
                self.planning_partial += event.text
            if event.kind in (StreamEventKind.TEXT, StreamEventKind.STARTED):
                self._changed()  # A started request is now on record and can be shown.

        try:
            continuing = self.store.continuation_for(session.id, planner.provider)
            result = await self._dispatcher.plan(
                session.id,
                planner.provider,
                instruction,
                actor=HUMAN,
                continue_session=continuing is not None,
                timeout_seconds=planner.timeout_seconds,
                on_event=on_event,
                cancel=cancel,
                confirmation=confirmation,
            )
            if result.status is RunStatus.COMPLETED and result.text.strip():
                # A live reply keeps its origin with it. The run record holds status and usage.
                origin = (
                    f"\n\n[{planner.label} · {planner.model} · no tools · not verified · "
                    f"{result.run.id}]"
                    if planner.live
                    else ""
                )
                reply = result.text[: MAX_MESSAGE_CHARS - len(origin)]
                self.store.add_message(self._message(ActorKind.AGENT, reply + origin, session))
                cut = " It was cut to fit." if len(result.text) > len(reply) else ""
                self.planning_outcome = f"Plan received and saved.{cut}" if planner.live else ""
            else:
                facts = self.store.run_facts().get(result.run.id, {})
                if not result.provider_stopped:
                    self.planning_outcome = UNCONFIRMED
                else:
                    advice = REASONS.get(str(facts.get("reason")), "")
                    ended = result.status.value.replace("_", " ")
                    self.planning_outcome = f"No reply: the planning run {ended}. {advice}"
                    self.planning_outcome = self.planning_outcome.strip()
            return result
        except (ProviderError, AuthorizationError, TransitionError) as error:
            code = error.code.value if isinstance(error, ProviderError) else "refused"
            self.store.record_refusal(session.id, asked.id, planner.provider, code)
            self.planning_outcome = (
                UNCONFIRMED if self.cleanup_blocked else f"Not started: {REASONS.get(code, error)}"
            )
            return None  # The refusal's card explains it.
        finally:
            self.planning_partial = ""

    def stop_planning(self) -> None:
        if self.planning_busy:
            self._planning_cancel.set()

    def unfinished_planning_run(self) -> ProviderRun | None:
        """A planning run of any planner left open, for example by a crash."""
        if self._closed or self.planning_busy:
            return None
        return next(
            (
                entry.run
                for entry in self.timeline()
                if entry.run is not None and entry.run.status is RunStatus.RUNNING
            ),
            None,
        )

    # Requirements, decisions and documents

    def records(self) -> tuple[Requirement | Decision, ...]:
        return (*self.store.list_records(Requirement), *self.store.list_records(Decision))

    def add_requirement(self, statement: str) -> Requirement:
        record = Requirement(workspace_id=self.store.workspace.id, statement=statement.strip())
        self.store.add_record(record)
        self._changed()
        return record

    def add_decision(self, statement: str, rationale: str = "") -> Decision:
        record = Decision(
            workspace_id=self.store.workspace.id,
            statement=statement.strip(),
            rationale=rationale.strip(),
        )
        self.store.add_record(record)
        self._changed()
        return record

    def move_record(self, record_id: str, status: RecordStatus) -> None:
        self.store.move_record(record_id, status, HUMAN)
        self._changed()

    def documents(self) -> tuple[tuple[DocumentReference, bool], ...]:
        """Each reference with whether the file still matches it."""
        return tuple(
            (document, document_is_current(self.store.workspace, document))
            for document in self.store.list_documents()
        )

    def add_document(self, path: str) -> DocumentReference:
        document = describe_document(self.store.workspace, path, Path(path).name[:200])
        if any(
            (known.path, known.sha256) == (document.path, document.sha256)
            for known in self.store.list_documents()
        ):
            raise ValidationError("this version of the document is already referenced")
        self.store.add_document(document)
        self._changed()
        return document

    def transferable(self) -> tuple[Requirement | Decision | DocumentReference, ...]:
        """What may be handed to execution now: live records and unchanged documents."""
        records = tuple(r for r in self.records() if r.status not in RETIRED_STATUSES)
        return (*records, *(document for document, current in self.documents() if current))

    # Missions

    def missions(self) -> tuple[Mission, ...]:
        return self.store.list_missions()

    def selected_mission(self) -> Mission | None:
        """The remembered choice, else the newest unfinished mission, else the newest."""
        missions = self.missions()
        if not missions:
            return None
        for mission in missions:
            if mission.id == self.preferences.mission_id:
                return mission
        closed = (MissionStatus.ACCEPTED, MissionStatus.CANCELLED)
        return next((m for m in reversed(missions) if m.status not in closed), missions[-1])

    def select_mission(self, mission_id: str) -> None:
        self.activity_subject = "mission"
        if mission_id != self.preferences.mission_id:
            self.preferences.mission_id = mission_id
            self.save_preferences()
            self._changed()

    def propose_mission(self, title: str, scope: ExecutionScope) -> Mission:
        """Create a mission and submit it for approval. This authorizes nothing."""
        mission = Mission(workspace_id=self.store.workspace.id, title=title.strip(), scope=scope)
        with self.store.transaction():
            self.store.add_mission(mission, HUMAN)
            mission = self.store.submit_mission(mission.id, HUMAN)
        self.select_mission(mission.id)
        self._changed()
        return mission

    def submit(self, mission_id: str) -> None:
        self.store.submit_mission(mission_id, HUMAN)
        self._changed()

    def authorize(self, mission_id: str, *, scope_revision: int, reference: str) -> None:
        """Gate 1, for the revision the person was shown."""
        self.store.authorize_mission(
            mission_id, HUMAN, scope_revision=scope_revision, reference=reference
        )
        self._changed()

    def accept(
        self, mission_id: str, *, scope_revision: int, result_revision: str, reference: str
    ) -> None:
        """Gate 2, for the result the person was shown."""
        self.store.accept_mission(
            mission_id,
            HUMAN,
            scope_revision=scope_revision,
            result_revision=result_revision,
            reference=reference,
        )
        self._changed()

    def reject(
        self, mission_id: str, *, scope_revision: int, result_revision: str, reference: str
    ) -> None:
        self.store.reject_mission(
            mission_id,
            HUMAN,
            scope_revision=scope_revision,
            result_revision=result_revision,
            reference=reference,
        )
        self._changed()

    def retry(self, mission_id: str, *, scope_revision: int, reference: str) -> None:
        self.store.retry_mission(
            mission_id, HUMAN, scope_revision=scope_revision, reference=reference
        )
        self._changed()

    def cancel_mission(self, mission_id: str, *, reason: str) -> None:
        self.store.cancel_mission(mission_id, HUMAN, reason=reason)  # Ends any live run.
        self._changed()

    def abandon_run(self, run_id: str) -> None:
        if self.live and self.live.run_id == run_id:
            raise ValidationError("this run is live; stop it instead")
        self._dispatcher.abandon(run_id, HUMAN)
        self._changed()

    def verify_cleanup(self) -> Verification:
        """The person's request to look for the processes behind a block on live runs."""
        if self.planning_busy or self.execution_busy:
            raise ValidationError("wait for the current run to end")
        found = self._dispatcher.verify_absence()
        self._changed()
        return found

    def execution_view(self) -> ExecutionView:
        mission = self.selected_mission()
        run = None
        history: tuple[ExecutionEvent, ...] = ()
        live = False
        used = made = 0
        if mission is not None:
            runs = self.store.list_runs()
            run = latest_run(runs, mission.id)
            made = sum(
                r.mission_id == mission.id and r.scope_revision == mission.scope.revision
                for r in runs
            )
            used = self.store.count_attempts(mission.id, mission.scope.revision)
            history = self._history(mission.id)
            live = self.live is not None and self.live.mission_id == mission.id
        situation = assess(
            mission,
            run,
            live=live,
            attempts_used=used,
            runs_made=made,
            busy=self.live is not None and not live,
        )
        return ExecutionView(
            mission=mission,
            run=run,
            live=live,
            last_event=self.live.last_event if live else None,
            situation=situation,
            attempts_used=used,
            history=history,
            stream=tuple(self._stream.get(mission.id, ())) if mission else (),
        )

    def _history(self, mission_id: str) -> tuple[ExecutionEvent, ...]:
        found: list[ExecutionEvent] = []
        after = 0
        while page := self.store.list_events(mission_id=mission_id, after=after, limit=500):
            found = [*found, *page][-MAX_SHOWN_EVENTS:]
            after = page[-1].sequence
        return tuple(found)

    def _require_allowed(self, mission_id: str, action: Action) -> Mission:
        mission = self.store.get_mission(mission_id)
        self.select_mission(mission_id)
        if action not in self.execution_view().situation.actions:
            raise ValidationError(f"this mission cannot {action} now")
        return mission

    # Execution

    @property
    def execution_busy(self) -> bool:
        return self._execution_task is not None and not self._execution_task.done()

    def run(
        self, mission_id: str, *, record_ids: Sequence[str] = (), brief: str = ""
    ) -> asyncio.Task:
        """Start one simulated attempt, handing over exactly the chosen context."""
        if self.execution_busy:
            raise ValidationError("another run is in progress")
        self._require_allowed(mission_id, Action.RUN)
        self.activity_subject = "mission"
        with self.store.transaction():
            session = self._execution_session(mission_id)
            transfers: list[str] = []
            if record_ids or brief.strip():
                transfer = self.store.transfer_context(
                    self.planning_session.id,
                    session.id,
                    list(record_ids),
                    actor=HUMAN,
                    brief=brief.strip(),
                )
                transfers.append(transfer.id)
        self.live = LiveRun(mission_id, asyncio.Event())
        self._stream[mission_id] = []
        self._execution_task = self._start(
            self._execute(self.live, session.id, transfers), "Execution"
        )
        self._changed()
        return self._execution_task

    def _execution_session(self, mission_id: str) -> AgentSession:
        for session in reversed(self.store.list_sessions(status=SessionStatus.OPEN)):
            if session.mission_id == mission_id:
                return session
        session = AgentSession(
            workspace_id=self.store.workspace.id,
            kind=SessionKind.EXECUTION,
            mission_id=mission_id,
            provider=ProviderRef(provider=SIMULATED_PROVIDER_ID),
        )
        self.store.add_session(session)
        return session

    def stop_run(self) -> None:
        if self.live is not None:
            self.live.cancel.set()

    async def _observe(self) -> RepositorySnapshot | None:
        try:
            return await inspect(self.repository.root)
        except (RepositoryError, OSError):
            return None

    async def _execute(self, live: LiveRun, session_id: str, transfers: list[str]) -> RunResult:
        def on_event(event: StreamEvent) -> None:
            live.run_id, live.last_event = event.run_id, event.kind
            stream = self._stream[live.mission_id]
            stream.append(event)
            del stream[:-MAX_STREAM_ITEMS]
            self._changed()

        try:
            before = await self._observe()
            result = await self._dispatcher.execute(
                session_id,
                SIMULATED_PROVIDER_ID,
                actor=HUMAN,
                transfer_ids=transfers,
                timeout_seconds=RUN_TIMEOUT_SECONDS,
                on_event=on_event,
                cancel=live.cancel,
            )
            if result.status is RunStatus.COMPLETED:
                after = await self._observe()
                if after is not None:
                    self.repository = after
                self._record_report(result, session_id, before, after)
            return result
        finally:
            self.live = None

    def _record_report(
        self,
        result: RunResult,
        session_id: str,
        before: RepositorySnapshot | None,
        after: RepositorySnapshot | None,
    ) -> None:
        """Report a finished simulation as what it is: nothing done and nothing verified."""
        run = result.run
        observed = before is not None and after is not None
        same = observed and (before.head, before.changes) == (after.head, after.changes)
        if not observed:
            finding = "Repository could not be observed around the run"
        elif same:
            finding = "Observed: HEAD and the changed-file list were the same before and after"
        else:
            finding = "Observed: HEAD or the changed-file list differed after the run"
        blocked = bool(result.denied_tools)
        with self.store.transaction():
            mission = self.store.get_mission(run.mission_id)
            if (
                mission.status is not MissionStatus.RUNNING
                or mission.scope.revision != run.scope_revision
            ):
                return  # Authority ended meanwhile; there is nothing to report into.
            attributes: dict[str, str | int | bool] = {"run_id": run.id, "observed": observed}
            if observed:
                attributes |= {
                    "head": after.head or "none",
                    "changed_files": len(after.changes),
                    "unchanged": same,
                }
            self.store.record_event(
                ExecutionEvent(
                    workspace_id=run.workspace_id,
                    kind=EventKind.CHECK,
                    summary=finding,
                    session_id=session_id,
                    mission_id=mission.id,
                    attributes=attributes,
                )
            )
            if blocked:
                summary = (
                    f"Simulated run blocked: permission refused for "
                    f"{', '.join(result.denied_tools)[:200]}. Nothing was changed."
                )
            else:
                summary = (
                    "Simulated run finished. No work was performed and no acceptance "
                    "criterion was checked."
                )
            self.store.report_mission(
                mission.id,
                MissionReport(
                    actor=AGENT,
                    # Never PASS: a simulation verifies nothing.
                    outcome=Outcome.BLOCKED if blocked else Outcome.PARTIAL,
                    result_revision=f"simulated:{run.id}",
                    summary=summary,
                ),
            )

    # Lifecycle

    def _start(self, work: Coroutine[Any, Any, RunResult], label: str) -> asyncio.Task:
        async def guarded() -> RunResult | None:
            try:
                return await work
            except EXPECTED_ERRORS as error:
                self._report_error(f"{label} stopped", error)
                return None
            finally:
                asyncio.get_running_loop().call_soon(self._after_task)

        return asyncio.get_running_loop().create_task(guarded())

    def _after_task(self) -> None:
        if not self._closed:
            self._changed()

    async def shutdown(self) -> None:
        """Stop live work, then release the store. Safe to call more than once."""
        if self._closed:
            return
        self._listeners.clear()  # Nothing may redraw from a store that is about to close.
        self.stop_planning()
        self.stop_run()
        for check in self._checks:
            check.cancel()
        started = (self._planning_task, self._execution_task, *self._checks)
        tasks = {t for t in started if t and not t.done()}
        if tasks:
            _, pending = await asyncio.wait(tasks, timeout=SHUTDOWN_SECONDS)
            for task in pending:
                task.cancel()
            if pending:
                await asyncio.wait(pending, timeout=SHUTDOWN_SECONDS)
        self.close()

    @property
    def closed(self) -> bool:
        return self._closed

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._listeners.clear()
        self.store.close()
        if self._claimed:
            self._instance.release()
        if self._lock is not None:
            self._lock.release()
