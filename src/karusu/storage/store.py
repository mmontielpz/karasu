"""One SQLite database per workspace. Rules live in the domain; this module makes them atomic."""

import json
import os
import sqlite3
import tempfile
from collections.abc import Callable, Iterator, Sequence
from contextlib import contextmanager
from dataclasses import replace
from pathlib import Path
from typing import Self

from karusu.domain import (
    Actor,
    ActorKind,
    AgentSession,
    AuthorizationError,
    ContextLimits,
    ContextTransfer,
    Conversation,
    Decision,
    DocumentReference,
    EventKind,
    ExecutionEvent,
    ExecutionScope,
    Message,
    Mission,
    MissionReport,
    MissionStatus,
    PlanningRecord,
    RecordStatus,
    RepositoryContext,
    Requirement,
    SessionKind,
    SessionStatus,
    Transferable,
    TransitionError,
    ValidationError,
    Workspace,
)
from karusu.domain.common import require_text
from karusu.domain.events import mission_event, require_activity_allowed
from karusu.domain.planning import RETIRED_STATUSES
from karusu.storage import schema
from karusu.storage import serialization as codec
from karusu.storage.errors import (
    ConflictError,
    InvalidStoreError,
    NotFoundError,
    SchemaVersionError,
    StorageError,
    WorkspaceMismatchError,
)
from karusu.storage.runs import RunRecords

MAX_PAGE = 500
BUSY_TIMEOUT_SECONDS = 5.0

_MISSION_QUERY = """SELECT m.*, s.scope FROM missions m
    JOIN mission_scopes s ON s.mission_id = m.id AND s.revision = m.scope_revision"""


def _connect(path: Path) -> sqlite3.Connection:
    connection = sqlite3.connect(
        f"{path.resolve().as_uri()}?mode=rw",
        uri=True,
        isolation_level=None,  # Transactions are explicit.
        timeout=BUSY_TIMEOUT_SECONDS,
    )
    connection.row_factory = sqlite3.Row
    return connection


def _migrate(connection: sqlite3.Connection) -> None:
    """Apply pending migrations in one transaction."""
    connection.execute("BEGIN IMMEDIATE")
    try:
        version = connection.execute("PRAGMA user_version").fetchone()[0]
        for statements in schema.MIGRATIONS[version:]:
            for statement in statements:
                connection.execute(statement)
        # Never lower the version: another process may have migrated further.
        connection.execute(f"PRAGMA user_version = {max(version, len(schema.MIGRATIONS))}")
        connection.execute(f"PRAGMA application_id = {schema.APPLICATION_ID}")
        connection.execute("COMMIT")
    except BaseException:
        connection.execute("ROLLBACK")
        raise


class WorkspaceStore(RunRecords):
    """Persistent state of exactly one workspace. Use from a single thread."""

    def __init__(self, connection: sqlite3.Connection) -> None:
        """Internal. Use `create` or `open`."""
        self._db = connection
        self._depth = 0
        row = self._db.execute("SELECT * FROM workspace").fetchone()
        if row is None:
            raise InvalidStoreError("store has no workspace")
        self.workspace = Workspace(
            id=row["id"],
            name=row["name"],
            repository=RepositoryContext(root=row["root"], remote_url=row["remote_url"]),
            created_at=codec.timestamp(row["created_at"]),
        )

    # Lifecycle

    @classmethod
    def create(cls, path: Path | str, workspace: Workspace) -> Self:
        """Create a new store outside the repository. Never overwrites a file."""
        path = Path(path)
        root = Path(workspace.repository.root).resolve()
        if path.resolve().is_relative_to(root):
            raise ValidationError("the state database must live outside the repository")
        path.parent.mkdir(mode=0o700, parents=True, exist_ok=True)
        # Build aside, then link into place, so a crash never leaves a partial store at `path`.
        handle, name = tempfile.mkstemp(dir=path.parent, prefix=".karusu-", suffix=".tmp")
        os.close(handle)
        temporary = Path(name)
        try:
            connection = _connect(temporary)
            try:
                _migrate(connection)
                connection.execute(
                    "INSERT INTO workspace VALUES (1, ?, ?, ?, ?, ?)",
                    (
                        workspace.id,
                        workspace.name,
                        workspace.repository.root,
                        workspace.repository.remote_url,
                        workspace.created_at.isoformat(),
                    ),
                )
            finally:
                connection.close()
            try:
                os.link(temporary, path)
            except FileExistsError:
                raise ConflictError("a file already exists at the store path") from None
        finally:
            temporary.unlink(missing_ok=True)
        return cls.open(path)

    @classmethod
    def open(cls, path: Path | str) -> Self:
        """Open an existing store. Opening never resumes or changes any mission or session."""
        path = Path(path)
        if not path.is_file():
            raise NotFoundError("no workspace store at this path")
        connection = _connect(path)
        try:
            if connection.execute("PRAGMA application_id").fetchone()[0] != schema.APPLICATION_ID:
                raise InvalidStoreError("file is not a KARUSU workspace store")
            version = connection.execute("PRAGMA user_version").fetchone()[0]
            if not 1 <= version <= len(schema.MIGRATIONS):
                raise SchemaVersionError(
                    f"store schema {version} is unsupported; this version supports "
                    f"up to {len(schema.MIGRATIONS)}"
                )
            if connection.execute("PRAGMA quick_check").fetchone()[0] != "ok":
                raise InvalidStoreError("store failed its integrity check")
            connection.execute("PRAGMA foreign_keys = ON")
            connection.execute("PRAGMA journal_mode = WAL")
            connection.execute("PRAGMA synchronous = FULL")
            if version < len(schema.MIGRATIONS):
                _migrate(connection)
            return cls(connection)
        except sqlite3.DatabaseError as error:
            connection.close()
            raise InvalidStoreError(f"store could not be opened: {error}") from error
        except BaseException:
            connection.close()
            raise

    def close(self) -> None:
        self._db.close()

    def __enter__(self) -> Self:
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    @contextmanager
    def transaction(self) -> Iterator[None]:
        """Commit everything inside the block, or nothing. Blocks may nest."""
        name = f"level_{self._depth}"
        outermost = self._depth == 0
        if not outermost and not self._db.in_transaction:
            raise StorageError("the enclosing transaction was already rolled back")
        self._db.execute("BEGIN IMMEDIATE" if outermost else f"SAVEPOINT {name}")
        self._depth += 1
        try:
            yield
            self._db.execute("COMMIT" if outermost else f"RELEASE {name}")
        except BaseException as error:
            if self._db.in_transaction:
                if outermost:
                    self._db.execute("ROLLBACK")
                else:
                    self._db.execute(f"ROLLBACK TO {name}")
                    self._db.execute(f"RELEASE {name}")
            if isinstance(error, sqlite3.IntegrityError):
                raise ConflictError(str(error)) from error
            raise
        finally:
            self._depth -= 1

    # Documents, requirements and decisions

    def add_document(self, document: DocumentReference) -> None:
        self._require_own(document.workspace_id)
        self._insert(
            "documents",
            id=document.id,
            path=document.path,
            title=document.title,
            sha256=document.sha256,
            size_bytes=document.size_bytes,
            created_at=document.created_at.isoformat(),
        )

    def get_document(self, document_id: str) -> DocumentReference:
        row = self._one("SELECT * FROM documents WHERE id = ?", document_id)
        return self._document(row)

    def list_documents(self) -> tuple[DocumentReference, ...]:
        rows = self._db.execute("SELECT * FROM documents ORDER BY rowid")
        return tuple(self._document(row) for row in rows)

    def add_record(self, record: Requirement | Decision) -> None:
        self._require_own(record.workspace_id)
        if record.status is not RecordStatus.PROPOSED:
            raise TransitionError("new records start as proposed")
        self._insert(
            "records",
            id=record.id,
            statement=record.statement,
            rationale=record.rationale if isinstance(record, Decision) else None,
            status=record.status.value,
            superseded_by=None,
            document_id=record.document_id,
            created_at=record.created_at.isoformat(),
        )

    def get_record(self, record_id: str) -> Requirement | Decision:
        return self._record(self._one("SELECT * FROM records WHERE id = ?", record_id))

    def list_records(self, kind: type[PlanningRecord]) -> tuple[Requirement | Decision, ...]:
        rows = self._db.execute(
            "SELECT * FROM records WHERE substr(id, 1, 4) = ? ORDER BY rowid", (f"{kind.prefix}_",)
        )
        return tuple(self._record(row) for row in rows)

    def move_record(
        self,
        record_id: str,
        status: RecordStatus,
        actor: Actor,
        *,
        superseded_by: str | None = None,
    ) -> Requirement | Decision:
        """Change a record's status. Retiring a requirement revokes authority that relies on it."""
        with self.transaction():
            record = self.get_record(record_id).move_to(status, superseded_by=superseded_by)
            if superseded_by and self.get_record(superseded_by).status in RETIRED_STATUSES:
                raise TransitionError("the replacement record is itself retired")
            self._db.execute(
                "UPDATE records SET status = ?, superseded_by = ? WHERE id = ?",
                (record.status.value, record.superseded_by, record.id),
            )
            if status in RETIRED_STATUSES:
                self._revoke_missions_relying_on(record, actor)
        return record

    # Missions

    def add_mission(self, mission: Mission, actor: Actor) -> None:
        self._require_own(mission.workspace_id)
        if mission.status is not MissionStatus.DRAFT or mission.scope.revision != 1:
            raise TransitionError("new missions start as a first-revision draft")
        with self.transaction():
            self._require_requirements(mission.scope)
            self._insert(
                "missions",
                id=mission.id,
                title=mission.title,
                status=mission.status.value,
                scope_revision=mission.scope.revision,
                created_at=mission.created_at.isoformat(),
                updated_at=mission.updated_at.isoformat(),
            )
            self._insert_scope(mission)
            self._append_event(mission_event(None, mission, actor))

    def get_mission(self, mission_id: str) -> Mission:
        row = self._one(f"{_MISSION_QUERY} WHERE m.id = ?", mission_id)
        return self._mission(row)

    def list_missions(self) -> tuple[Mission, ...]:
        rows = self._db.execute(f"{_MISSION_QUERY} ORDER BY m.rowid")
        return tuple(self._mission(row) for row in rows)

    def get_scope(self, mission_id: str, revision: int) -> ExecutionScope:
        """Any scope revision, including superseded ones."""
        row = self._one(
            "SELECT * FROM mission_scopes WHERE mission_id = ? AND revision = ?",
            mission_id,
            revision,
        )
        return codec.load_scope(row["scope"], row["revision"])

    def revise_mission(self, mission_id: str, scope: ExecutionScope, actor: Actor) -> Mission:
        return self._advance(mission_id, actor, lambda mission: mission.revise(scope))

    def submit_mission(self, mission_id: str, actor: Actor) -> Mission:
        return self._advance(mission_id, actor, Mission.submit)

    def authorize_mission(
        self, mission_id: str, actor: Actor, *, scope_revision: int, reference: str
    ) -> Mission:
        def authorize(mission: Mission) -> Mission:
            authorized = mission.authorize(
                actor, scope_revision=scope_revision, reference=reference
            )
            self._require_current(mission.scope)
            return authorized

        return self._advance(mission_id, actor, authorize)

    def retry_mission(
        self, mission_id: str, actor: Actor, *, scope_revision: int, reference: str
    ) -> Mission:
        """Reopen a rejected mission for another attempt, without changing its scope."""
        require_text(reference, "retry.reference", 500)

        def retry(mission: Mission) -> Mission:
            authorized = mission.retry(actor, scope_revision=scope_revision)
            self._require_current(mission.scope)
            self._require_attempt_left(mission)
            return authorized

        return self._advance(mission_id, actor, retry, reason=reference)

    def start_mission(self, mission_id: str, session_id: str, actor: Actor) -> Mission:
        return self._advance(
            mission_id, actor, lambda mission: mission.start(self.get_session(session_id))
        )

    def report_mission(self, mission_id: str, report: MissionReport) -> Mission:
        def record(mission: Mission) -> Mission:
            reported = mission.record_report(report)
            if self._has_open_run(mission_id=mission.id):
                raise TransitionError("a mission cannot be reported while a run is unfinished")
            return reported

        return self._advance(mission_id, report.actor, record)

    def accept_mission(
        self,
        mission_id: str,
        actor: Actor,
        *,
        scope_revision: int,
        result_revision: str,
        reference: str,
        rechecked_revision: str | None = None,
    ) -> Mission:
        """A mission with a check command is accepted only after its result was rechecked.

        `app.governed.accept_governed` supplies `rechecked_revision`. This stops the ordinary
        call from skipping that step; it cannot stop code in this process from claiming it.
        """

        def accept(mission: Mission) -> Mission:
            accepted = mission.accept(
                actor,
                scope_revision=scope_revision,
                result_revision=result_revision,
                reference=reference,
            )
            if mission.scope.check_command and rechecked_revision != result_revision:
                raise AuthorizationError("a verified mission is accepted only after a recheck")
            self._require_current(mission.scope)
            return accepted

        return self._advance(mission_id, actor, accept)

    def reject_mission(
        self,
        mission_id: str,
        actor: Actor,
        *,
        scope_revision: int,
        result_revision: str,
        reference: str,
    ) -> Mission:
        return self._advance(
            mission_id,
            actor,
            lambda mission: mission.reject(
                actor,
                scope_revision=scope_revision,
                result_revision=result_revision,
                reference=reference,
            ),
        )

    def cancel_mission(self, mission_id: str, actor: Actor, *, reason: str = "") -> Mission:
        return self._advance(
            mission_id, actor, lambda mission: mission.cancel(actor), reason=reason
        )

    def _advance(
        self,
        mission_id: str,
        actor: Actor,
        step: Callable[[Mission], Mission],
        *,
        reason: str = "",
    ) -> Mission:
        """Read, apply a domain transition, and write state and audit events atomically."""
        with self.transaction():
            before = self.get_mission(mission_id)
            after = step(before)
            if after.scope.revision != before.scope.revision:
                self._require_requirements(after.scope)
                self._insert_scope(after)
            self._db.execute(
                """UPDATE missions SET status = ?, scope_revision = ?, approval = ?,
                    report = ?, acceptance = ?, updated_at = ? WHERE id = ?""",
                (
                    after.status.value,
                    after.scope.revision,
                    codec.dump_decision(after.approval),
                    codec.dump_report(after.report),
                    codec.dump_decision(after.acceptance),
                    after.updated_at.isoformat(),
                    after.id,
                ),
            )
            self._append_event(mission_event(before, after, actor, reason=reason))
            if not after.permits_execution_sessions:
                for session in self.list_sessions(status=SessionStatus.OPEN):
                    if session.mission_id == after.id:
                        self.close_session(session.id)
        return after

    # Sessions

    def add_session(self, session: AgentSession) -> None:
        self._require_own(session.workspace_id)
        if session.status is not SessionStatus.OPEN:
            raise TransitionError("new sessions start open")
        with self.transaction():
            mission_id = session.mission_id
            if mission_id and not self.get_mission(mission_id).permits_execution_sessions:
                raise TransitionError("execution sessions require an authorized mission")
            self._insert(
                "sessions",
                id=session.id,
                kind=session.kind.value,
                mission_id=session.mission_id,
                provider=codec.dump_provider(session.provider),
                status=session.status.value,
                created_at=session.created_at.isoformat(),
                closed_at=None,
            )
            self._append_session_event(EventKind.SESSION_OPENED, session)

    def get_session(self, session_id: str) -> AgentSession:
        return self._session(self._one("SELECT * FROM sessions WHERE id = ?", session_id))

    def list_sessions(self, *, status: SessionStatus | None = None) -> tuple[AgentSession, ...]:
        wanted = None if status is None else status.value
        rows = self._db.execute(
            "SELECT * FROM sessions WHERE ?1 IS NULL OR status = ?1 ORDER BY rowid", (wanted,)
        ).fetchall()
        return tuple(self._session(row) for row in rows)

    def close_session(self, session_id: str) -> AgentSession:
        with self.transaction():
            session = self.get_session(session_id).close()
            self._db.execute(
                "UPDATE sessions SET status = ?, closed_at = ? WHERE id = ?",
                (session.status.value, session.closed_at.isoformat(), session.id),
            )
            self._append_session_event(EventKind.SESSION_CLOSED, session)
        return session

    # Planning conversations

    def add_conversation(self, conversation: Conversation) -> None:
        self._require_own(conversation.workspace_id)
        self._insert(
            "conversations",
            id=conversation.id,
            title=conversation.title,
            created_at=conversation.created_at.isoformat(),
        )

    def list_conversations(self) -> tuple[Conversation, ...]:
        rows = self._db.execute("SELECT * FROM conversations ORDER BY rowid")
        return tuple(
            Conversation(
                workspace_id=self.workspace.id,
                id=row["id"],
                title=row["title"],
                created_at=codec.timestamp(row["created_at"]),
            )
            for row in rows
        )

    def add_message(self, message: Message) -> Message:
        """Persist one message the caller chose to keep. Nothing is captured automatically."""
        self._require_own(message.workspace_id)
        with self.transaction():
            self.get_session(message.session_id).require_open(SessionKind.PLANNING)
            sequence = self._insert(
                "messages",
                id=message.id,
                conversation_id=message.conversation_id,
                session_id=message.session_id,
                author=message.author.value,
                content=message.content,
                created_at=message.created_at.isoformat(),
            )
        return replace(message, sequence=sequence)

    def list_messages(
        self, conversation_id: str, *, after: int = 0, limit: int = 100
    ) -> tuple[Message, ...]:
        self._require_page(limit)
        rows = self._db.execute(
            """SELECT * FROM messages WHERE conversation_id = ? AND sequence > ?
                ORDER BY sequence LIMIT ?""",
            (conversation_id, after, limit),
        )
        return tuple(
            Message(
                workspace_id=self.workspace.id,
                id=row["id"],
                conversation_id=row["conversation_id"],
                session_id=row["session_id"],
                author=ActorKind(row["author"]),
                content=row["content"],
                created_at=codec.timestamp(row["created_at"]),
                sequence=row["sequence"],
            )
            for row in rows
        )

    # Context transfer

    def transfer_context(
        self,
        source_session_id: str,
        target_session_id: str,
        record_ids: Sequence[str],
        *,
        actor: Actor,
        brief: str = "",
        limits: ContextLimits | None = None,
    ) -> ContextTransfer:
        with self.transaction():
            source = self.get_session(source_session_id)
            target = self.get_session(target_session_id)
            transfer = ContextTransfer.compose(
                source,
                target,
                [self._transferable(record_id) for record_id in record_ids],
                actor=actor,
                brief=brief,
                limits=limits,
            )
            self._insert(
                "transfers",
                id=transfer.id,
                source_session_id=transfer.source_session_id,
                target_session_id=transfer.target_session_id,
                actor=codec.dump(codec.actor_data(transfer.actor)),
                items=codec.dump_items(transfer.items),
                size_bytes=transfer.size_bytes,
                brief=transfer.brief,
                created_at=transfer.created_at.isoformat(),
            )
            self._append_event(
                ExecutionEvent(
                    workspace_id=self.workspace.id,
                    kind=EventKind.CONTEXT_TRANSFERRED,
                    summary="Context transferred",
                    session_id=target.id,
                    mission_id=target.mission_id or source.mission_id,
                    attributes={
                        "transfer_id": transfer.id,
                        "source_session_id": source.id,
                        "item_count": len(transfer.items),
                        "size_bytes": transfer.size_bytes,
                        "actor_kind": actor.kind.value,
                        "actor_name": actor.name,
                    },
                    occurred_at=transfer.created_at,
                )
            )
        return transfer

    def incoming_context(self, session_id: str) -> tuple[ContextTransfer, ...]:
        """Only what was explicitly transferred to this session."""
        rows = self._db.execute(
            "SELECT * FROM transfers WHERE target_session_id = ? ORDER BY sequence", (session_id,)
        )
        return tuple(self._transfer(row) for row in rows)

    def context_records(self, transfer_id: str) -> tuple[Transferable, ...]:
        row = self._one("SELECT * FROM transfers WHERE id = ?", transfer_id)
        return tuple(self._transferable(item.record_id) for item in self._transfer(row).items)

    # Events

    def record_event(self, event: ExecutionEvent) -> ExecutionEvent:
        self._require_own(event.workspace_id)
        if event.session_id is None or event.mission_id is None:
            raise ValidationError("activity needs a session and a mission")
        with self.transaction():
            require_activity_allowed(
                event, self.get_session(event.session_id), self.get_mission(event.mission_id)
            )
            return self._append_event(event)

    def list_events(
        self,
        *,
        mission_id: str | None = None,
        session_id: str | None = None,
        after: int = 0,
        limit: int = 100,
    ) -> tuple[ExecutionEvent, ...]:
        """A bounded page in recording order. Pass the last `sequence` as `after` to continue."""
        self._require_page(limit)
        rows = self._db.execute(
            """SELECT * FROM events WHERE sequence > ?1
                AND (?2 IS NULL OR mission_id = ?2) AND (?3 IS NULL OR session_id = ?3)
                ORDER BY sequence LIMIT ?4""",
            (after, mission_id, session_id, limit),
        )
        return tuple(
            ExecutionEvent(
                workspace_id=self.workspace.id,
                id=row["id"],
                kind=EventKind(row["kind"]),
                summary=row["summary"],
                session_id=row["session_id"],
                mission_id=row["mission_id"],
                attributes=json.loads(row["attributes"]),
                occurred_at=codec.timestamp(row["occurred_at"]),
                sequence=row["sequence"],
            )
            for row in rows
        )

    # Internals

    def _require_own(self, workspace_id: str) -> None:
        if workspace_id != self.workspace.id:
            raise WorkspaceMismatchError("record belongs to another workspace")

    def _require_current(self, scope: ExecutionScope) -> None:
        for requirement_id in scope.requirement_ids:
            status = self.get_record(requirement_id).status
            if status in RETIRED_STATUSES:
                raise AuthorizationError(f"scope relies on {status} {requirement_id}")

    def _revoke_missions_relying_on(self, record: PlanningRecord, actor: Actor) -> None:
        for mission in self.list_missions():
            if record.id in mission.scope.requirement_ids and mission.permits_execution_sessions:
                self._advance(
                    mission.id,
                    actor,
                    lambda current: current.revise(current.scope),
                    reason=f"requirement {record.id} {record.status}",
                )

    def _require_page(self, limit: int) -> None:
        if not 1 <= limit <= MAX_PAGE:
            raise ValidationError(f"limit must be 1 to {MAX_PAGE}")

    def _require_requirements(self, scope: ExecutionScope) -> None:
        for requirement_id in scope.requirement_ids:
            self.get_record(requirement_id)

    def _one(self, query: str, *parameters: object) -> sqlite3.Row:
        row = self._db.execute(query, parameters).fetchone()
        if row is None:
            raise NotFoundError(f"not found: {parameters[0]}")
        return row

    def _insert(self, table: str, **values: object) -> int:
        """Insert one row. Table and column names come only from this module."""
        columns = ", ".join(values)
        marks = ", ".join("?" * len(values))
        with self.transaction():
            cursor = self._db.execute(
                f"INSERT INTO {table} ({columns}) VALUES ({marks})", tuple(values.values())
            )
        return cursor.lastrowid

    def _insert_scope(self, mission: Mission) -> None:
        self._insert(
            "mission_scopes",
            mission_id=mission.id,
            revision=mission.scope.revision,
            scope=codec.dump_scope(mission.scope),
        )

    def _append_event(self, event: ExecutionEvent) -> ExecutionEvent:
        sequence = self._insert(
            "events",
            id=event.id,
            kind=event.kind.value,
            summary=event.summary,
            session_id=event.session_id,
            mission_id=event.mission_id,
            attributes=codec.dump(dict(event.attributes)),
            occurred_at=event.occurred_at.isoformat(),
        )
        return replace(event, sequence=sequence)

    def _append_session_event(self, kind: EventKind, session: AgentSession) -> None:
        opened = kind is EventKind.SESSION_OPENED
        self._append_event(
            ExecutionEvent(
                workspace_id=self.workspace.id,
                kind=kind,
                summary=f"{session.kind.value.title()} session {'opened' if opened else 'closed'}",
                session_id=session.id,
                mission_id=session.mission_id,
                occurred_at=session.created_at if opened else session.closed_at,
            )
        )

    def _transferable(self, record_id: str) -> Transferable:
        if record_id.startswith("doc_"):
            return self.get_document(record_id)
        return self.get_record(record_id)

    def _document(self, row: sqlite3.Row) -> DocumentReference:
        return DocumentReference(
            workspace_id=self.workspace.id,
            id=row["id"],
            path=row["path"],
            title=row["title"],
            sha256=row["sha256"],
            size_bytes=row["size_bytes"],
            created_at=codec.timestamp(row["created_at"]),
        )

    def _record(self, row: sqlite3.Row) -> Requirement | Decision:
        values = {
            "workspace_id": self.workspace.id,
            "id": row["id"],
            "statement": row["statement"],
            "status": RecordStatus(row["status"]),
            "superseded_by": row["superseded_by"],
            "document_id": row["document_id"],
            "created_at": codec.timestamp(row["created_at"]),
        }
        if row["id"].startswith(f"{Decision.prefix}_"):
            return Decision(**values, rationale=row["rationale"])
        return Requirement(**values)

    def _mission(self, row: sqlite3.Row) -> Mission:
        return Mission(
            workspace_id=self.workspace.id,
            id=row["id"],
            title=row["title"],
            status=MissionStatus(row["status"]),
            scope=codec.load_scope(row["scope"], row["scope_revision"]),
            approval=codec.load_decision(row["approval"]),
            report=codec.load_report(row["report"]),
            acceptance=codec.load_decision(row["acceptance"]),
            created_at=codec.timestamp(row["created_at"]),
            updated_at=codec.timestamp(row["updated_at"]),
        )

    def _session(self, row: sqlite3.Row) -> AgentSession:
        return AgentSession(
            workspace_id=self.workspace.id,
            id=row["id"],
            kind=SessionKind(row["kind"]),
            mission_id=row["mission_id"],
            provider=codec.load_provider(row["provider"]),
            status=SessionStatus(row["status"]),
            created_at=codec.timestamp(row["created_at"]),
            closed_at=codec.timestamp(row["closed_at"]),
        )

    def _transfer(self, row: sqlite3.Row) -> ContextTransfer:
        return ContextTransfer(
            workspace_id=self.workspace.id,
            id=row["id"],
            source_session_id=row["source_session_id"],
            target_session_id=row["target_session_id"],
            actor=codec.load_actor(json.loads(row["actor"])),
            items=codec.load_items(row["items"]),
            size_bytes=row["size_bytes"],
            brief=row["brief"],
            created_at=codec.timestamp(row["created_at"]),
        )
