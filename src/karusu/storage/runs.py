"""Persistence of provider runs: attempt limits, single flight and session continuation."""

import json
import sqlite3
from collections.abc import Mapping

from karusu.domain import (
    MAX_RUNS_PER_REVISION,
    Actor,
    ActorKind,
    AttemptLimitError,
    AuthorizationError,
    ErrorCode,
    EventKind,
    ExecutionEvent,
    Mission,
    MissionStatus,
    ProviderRun,
    RunStatus,
    SessionStatus,
    TransitionError,
    Usage,
)
from karusu.storage import serialization as codec
from karusu.storage.errors import ConflictError


class RunRecords:
    """Run methods of `WorkspaceStore`, which supplies the connection and shared helpers."""

    def begin_run(
        self,
        session_id: str,
        provider: str,
        actor: Actor,
        *,
        context_bytes: int = 0,
        continuation: bool = False,
        annotations: Mapping[str, str | int] | None = None,
    ) -> ProviderRun:
        """Check authority and record a run before any provider is invoked.

        Continuing a completed run is ordinary conversation. Anything else, including
        continuing a run that did not complete, spends one of the approved attempts.
        """
        with self.transaction():
            session = self.get_session(session_id)
            session.require_open(session.kind)
            if session.provider is not None and session.provider.provider != provider:
                raise AuthorizationError("session is bound to another provider")
            if continuation and self.continuation_for(session.id, provider) is None:
                raise TransitionError("this session has no provider session to continue")
            follow_up = continuation and self._last_run_completed(session.id, provider)
            mission = None
            if session.mission_id is not None:
                mission = self.get_mission(session.mission_id)
                if not mission.permits_execution_sessions:
                    raise AuthorizationError("execution requires an authorized mission")
                self._require_current(mission.scope)
                if self._count_runs(mission.id, mission.scope.revision) >= MAX_RUNS_PER_REVISION:
                    raise AttemptLimitError(
                        f"a scope revision allows at most {MAX_RUNS_PER_REVISION} runs"
                    )
                if not follow_up:
                    self._require_attempt_left(mission)
            if self._has_open_run(session_id=session.id) or (
                mission and self._has_open_run(mission_id=mission.id)
            ):
                raise TransitionError("an earlier run is unfinished; finish or abandon it first")
            if mission and mission.status is MissionStatus.AUTHORIZED:
                self.start_mission(mission.id, session.id, actor)
            run = ProviderRun(
                workspace_id=self.workspace.id,
                session_id=session.id,
                provider=provider,
                mission_id=mission.id if mission else None,
                scope_revision=mission.scope.revision if mission else None,
                follow_up=follow_up,
            )
            self._insert(
                "runs",
                id=run.id,
                session_id=run.session_id,
                mission_id=run.mission_id,
                scope_revision=run.scope_revision,
                follow_up=int(run.follow_up),
                provider=run.provider,
                status=run.status.value,
                started_at=run.started_at.isoformat(),
            )
            attributes: dict[str, str | int] = {
                **(annotations or {}),
                "run_id": run.id,
                "provider": provider,
                "actor_kind": actor.kind.value,
                "actor_name": actor.name,
                "context_bytes": context_bytes,
                "follow_up": follow_up,
            }
            if mission:
                attributes["scope_revision"] = mission.scope.revision
                attributes["attempts_used"] = self.count_attempts(
                    mission.id, mission.scope.revision
                )
            self._append_run_event(EventKind.RUN_STARTED, run, "Provider run started", attributes)
        return run

    def finish_run(
        self,
        run_id: str,
        status: RunStatus,
        *,
        error: ErrorCode | None = None,
        external_session_id: str | None = None,
        usage: Usage | None = None,
        actor: Actor | None = None,
        facts: Mapping[str, str | int] | None = None,
    ) -> ProviderRun:
        with self.transaction():
            run = self.get_run(run_id).finish(
                status, error=error, external_session_id=external_session_id, usage=usage
            )
            if run.external_session_id is not None:
                shared = self._db.execute(
                    """SELECT 1 FROM runs WHERE provider = ? AND external_session_id = ?
                        AND session_id <> ?""",
                    (run.provider, run.external_session_id, run.session_id),
                ).fetchone()
                if shared:
                    raise ConflictError("provider session already belongs to another session")
            self._db.execute(
                """UPDATE runs SET status = ?, error = ?, external_session_id = ?, usage = ?,
                    finished_at = ? WHERE id = ?""",
                (
                    run.status.value,
                    None if run.error is None else run.error.value,
                    run.external_session_id,
                    codec.dump_usage(run.usage),
                    run.finished_at.isoformat(),
                    run.id,
                ),
            )
            attributes: dict[str, str | int] = {
                **(facts or {}),
                "run_id": run.id,
                "status": run.status.value,
            }
            if run.error is not None:
                attributes["error"] = run.error.value
            if actor is not None:
                attributes["actor_kind"] = actor.kind.value
                attributes["actor_name"] = actor.name
            self._append_run_event(
                EventKind.RUN_FINISHED, run, f"Provider run {run.status}", attributes
            )
        return run

    def abandon_run(self, run_id: str, actor: Actor) -> ProviderRun:
        """A human declares that an unfinished run is dead, for example after a crash."""
        if actor.kind is not ActorKind.HUMAN:
            raise AuthorizationError("only a human can abandon a run")
        return self.finish_run(run_id, RunStatus.INTERRUPTED, actor=actor)

    def record_unconfirmed_cleanup(self, run_id: str, facts: Mapping[str, str | int]) -> None:
        """An explicit cleanup failure. The run stays unfinished until a human abandons it."""
        with self.transaction():
            run = self.get_run(run_id)
            self._append_event(
                ExecutionEvent(
                    workspace_id=self.workspace.id,
                    kind=EventKind.ERROR,
                    summary="Provider cleanup unconfirmed",
                    session_id=run.session_id,
                    mission_id=run.mission_id,
                    attributes={**facts, "run_id": run.id, "cleanup": "unconfirmed"},
                )
            )

    def run_facts(self) -> dict[str, dict[str, str | int]]:
        """Everything recorded about each run, merged from its events in order."""
        rows = self._db.execute(
            "SELECT attributes FROM events WHERE kind IN (?, ?, ?) ORDER BY sequence",
            (EventKind.RUN_STARTED.value, EventKind.RUN_FINISHED.value, EventKind.ERROR.value),
        ).fetchall()
        found: dict[str, dict[str, str | int]] = {}
        for row in rows:
            attributes = json.loads(row["attributes"])
            if "run_id" in attributes:
                found.setdefault(attributes["run_id"], {}).update(attributes)
        return found

    def unconfirmed_cleanups(self) -> tuple[str, ...]:
        """Unfinished runs whose processes were not confirmed gone."""
        facts = self.run_facts()
        return tuple(
            run.id
            for run in self.list_runs()
            if run.finished_at is None and facts.get(run.id, {}).get("cleanup") == "unconfirmed"
        )

    def get_run(self, run_id: str) -> ProviderRun:
        return self._run(self._one("SELECT * FROM runs WHERE id = ?", run_id))

    def list_runs(self, *, session_id: str | None = None) -> tuple[ProviderRun, ...]:
        rows = self._db.execute(
            "SELECT * FROM runs WHERE ?1 IS NULL OR session_id = ?1 ORDER BY sequence",
            (session_id,),
        ).fetchall()
        return tuple(self._run(row) for row in rows)

    def count_attempts(self, mission_id: str, scope_revision: int) -> int:
        """Runs spending the attempt budget: all but follow-ups that completed."""
        return self._db.execute(
            """SELECT count(*) FROM runs WHERE mission_id = ? AND scope_revision = ?
                AND NOT (follow_up = 1 AND status = ?)""",
            (mission_id, scope_revision, RunStatus.COMPLETED.value),
        ).fetchone()[0]

    def run_is_authorized(self, run_id: str) -> bool:
        """Whether a run may still proceed."""
        run = self.get_run(run_id)
        if run.status is not RunStatus.RUNNING:
            return False
        if self.get_session(run.session_id).status is not SessionStatus.OPEN:
            return False
        if run.mission_id is None:
            return True
        mission = self.get_mission(run.mission_id)
        return (
            mission.status is MissionStatus.RUNNING and mission.scope.revision == run.scope_revision
        )

    def continuation_for(self, session_id: str, provider: str) -> str | None:
        """The latest provider session recorded for this session, and no other."""
        row = self._db.execute(
            """SELECT external_session_id FROM runs
                WHERE session_id = ? AND provider = ? AND external_session_id IS NOT NULL
                ORDER BY sequence DESC LIMIT 1""",
            (session_id, provider),
        ).fetchone()
        return None if row is None else row[0]

    def _count_runs(self, mission_id: str, scope_revision: int) -> int:
        return self._db.execute(
            "SELECT count(*) FROM runs WHERE mission_id = ? AND scope_revision = ?",
            (mission_id, scope_revision),
        ).fetchone()[0]

    def _last_run_completed(self, session_id: str, provider: str) -> bool:
        """Whether the latest run completed and left the provider session to continue from."""
        row = self._db.execute(
            """SELECT status, external_session_id FROM runs
                WHERE session_id = ? AND provider = ? ORDER BY sequence DESC LIMIT 1""",
            (session_id, provider),
        ).fetchone()
        return (
            row is not None
            and row["status"] == RunStatus.COMPLETED.value
            and row["external_session_id"] is not None
        )

    def _require_attempt_left(self, mission: Mission) -> None:
        used = self.count_attempts(mission.id, mission.scope.revision)
        if used >= mission.scope.max_attempts:
            raise AttemptLimitError(
                f"all {mission.scope.max_attempts} approved attempts have been used"
            )

    def _has_open_run(
        self, *, session_id: str | None = None, mission_id: str | None = None
    ) -> bool:
        column, value = ("session_id", session_id) if session_id else ("mission_id", mission_id)
        query = f"SELECT 1 FROM runs WHERE {column} = ? AND finished_at IS NULL"
        return self._db.execute(query, (value,)).fetchone() is not None

    def _append_run_event(
        self, kind: EventKind, run: ProviderRun, summary: str, attributes: dict[str, str | int]
    ) -> None:
        self._append_event(
            ExecutionEvent(
                workspace_id=self.workspace.id,
                kind=kind,
                summary=summary,
                session_id=run.session_id,
                mission_id=run.mission_id,
                attributes=attributes,
                occurred_at=run.finished_at or run.started_at,
            )
        )

    def _run(self, row: sqlite3.Row) -> ProviderRun:
        return ProviderRun(
            workspace_id=self.workspace.id,
            id=row["id"],
            session_id=row["session_id"],
            mission_id=row["mission_id"],
            scope_revision=row["scope_revision"],
            follow_up=bool(row["follow_up"]),
            provider=row["provider"],
            status=RunStatus(row["status"]),
            error=None if row["error"] is None else ErrorCode(row["error"]),
            external_session_id=row["external_session_id"],
            usage=codec.load_usage(row["usage"]),
            started_at=codec.timestamp(row["started_at"]),
            finished_at=codec.timestamp(row["finished_at"]),
        )
