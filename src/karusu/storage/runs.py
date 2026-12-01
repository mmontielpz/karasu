"""Persistence of provider runs: attempt limits, single flight and session continuation."""

import json
import sqlite3
from collections.abc import Collection, Mapping
from dataclasses import dataclass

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
from karusu.domain.common import utc_now
from karusu.storage import serialization as codec
from karusu.storage.errors import ConflictError


@dataclass(frozen=True, kw_only=True)
class CleanupBlock:
    """One run, or one readiness check, that forbids live runs."""

    run_id: str = ""
    event_id: str = ""
    boot_id: str = ""  # Of the boot it happened in; empty if that was never recorded.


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
            used = (annotations or {}).get("confirmation_id")
            if used and self.confirmation_used(str(used)):
                raise AuthorizationError("this confirmation has already started a request")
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

    def confirmation_used(self, confirmation_id: str) -> bool:
        return any(
            a.get("confirmation_id") == confirmation_id for _, a in self._record_attributes()
        )

    def record_refusal(self, session_id: str, message_id: str, provider: str, reason: str) -> None:
        """A request that was refused before any run: kept with the message that asked."""
        with self.transaction():
            self._append_event(
                ExecutionEvent(
                    workspace_id=self.workspace.id,
                    kind=EventKind.ACTIVITY,
                    summary="Request refused before it started",
                    session_id=session_id,
                    attributes={
                        "refused_message": message_id,
                        "provider": provider,
                        "reason": reason,
                    },
                )
            )

    def refusals(self) -> dict[str, dict[str, str | int]]:
        """Refused requests by the message that asked."""
        return {
            a["refused_message"]: a for _, a in self._record_attributes() if "refused_message" in a
        }

    def record_unconfirmed_cleanup(self, run_id: str, facts: Mapping[str, str | int]) -> None:
        """An explicit cleanup failure. It is never rewritten, only followed by what is found.
        The run stays unfinished until a human abandons it."""
        self.record_cleanup(run_id, {**facts, "cleanup": "unconfirmed"})

    def record_cleanup(self, run_id: str, facts: Mapping[str, str | int]) -> None:
        with self.transaction():
            run = self.get_run(run_id)
            state = facts.get("cleanup", "unknown")
            kind = EventKind.ERROR if state == "unconfirmed" else EventKind.ACTIVITY
            attributes = {**facts, "run_id": run.id}
            self._append_cleanup(kind, f"Provider cleanup {state}", attributes, run)

    def record_unconfirmed_probe(self, provider: str, marker: str, boot_id: str) -> None:
        """A readiness check, which belongs to no run, left processes unaccounted for."""
        attributes = {"probe": marker, "provider": provider, "boot_id": boot_id}
        self._append_cleanup(
            EventKind.ERROR,
            "Provider cleanup unconfirmed",
            attributes | {"cleanup": "unconfirmed"},
        )

    def record_absence(self, block: CleanupBlock, *, method: str, boot_id: str) -> None:
        """Absence established later. The cleanup recorded at the time stays as it was."""
        found = {
            "absence": "verified",
            "absence_method": method,
            "absence_at": utc_now().isoformat(),
            "absence_boot_id": boot_id,
        }
        with self.transaction():
            run = None
            if block.run_id:
                run = self.get_run(block.run_id)
                found["run_id"] = run.id
            else:
                found["probe_event"] = block.event_id
            self._append_cleanup(
                EventKind.ACTIVITY, "Provider processes verified absent", found, run
            )

    def _append_cleanup(
        self,
        kind: EventKind,
        summary: str,
        attributes: dict[str, str | int],
        run: ProviderRun | None = None,
    ) -> None:
        with self.transaction():
            self._append_event(
                ExecutionEvent(
                    workspace_id=self.workspace.id,
                    kind=kind,
                    summary=summary,
                    session_id=run.session_id if run else None,
                    mission_id=run.mission_id if run else None,
                    attributes=attributes,
                )
            )

    def _record_attributes(self) -> list[tuple[str, dict]]:
        rows = self._db.execute(
            "SELECT id, attributes FROM events WHERE kind IN (?, ?, ?, ?) ORDER BY sequence",
            (
                EventKind.RUN_STARTED.value,
                EventKind.RUN_FINISHED.value,
                EventKind.ERROR.value,
                EventKind.ACTIVITY.value,
            ),
        ).fetchall()
        return [(row["id"], json.loads(row["attributes"])) for row in rows]

    def run_facts(self) -> dict[str, dict[str, str | int]]:
        """Everything recorded about each run, merged from its events in order."""
        found: dict[str, dict[str, str | int]] = {}
        for _, attributes in self._record_attributes():
            if "run_id" in attributes:
                found.setdefault(attributes["run_id"], {}).update(attributes)
        return found

    def cleanup_blocks(
        self, live_providers: Collection[str] = (), *, driving: Collection[str] = ()
    ) -> tuple[CleanupBlock, ...]:
        """Everything whose processes are not established to be gone.

        A run blocks if its cleanup was recorded as unconfirmed, or if it was live and has no
        proof: unfinished, or confirmed by a person yet never proved clean. A finished live run
        saved before confirmations existed stays unknown without blocking. A readiness check
        blocks if recorded as unconfirmed. Only a recorded verification of absence lifts either.
        """
        events = self._record_attributes()
        facts = self.run_facts()
        blocks = []
        for run in self.list_runs():
            known = facts.get(run.id, {})
            if run.id in driving or known.get("absence") == "verified":
                continue
            confirmed = "confirmation" in known
            unproved = (
                (confirmed or run.provider in live_providers)
                and known.get("cleanup") != "confirmed"
                and (run.finished_at is None or confirmed)
            )
            if known.get("cleanup") == "unconfirmed" or unproved:
                boot = str(known.get("boot_id", ""))
                blocks.append(CleanupBlock(run_id=run.id, boot_id=boot))
        lifted = {a["probe_event"] for _, a in events if "probe_event" in a}
        blocks += [
            CleanupBlock(event_id=event, boot_id=str(a.get("boot_id", "")))
            for event, a in events
            if "probe" in a and event not in lifted
        ]
        return tuple(blocks)

    def unconfirmed_cleanups(self) -> tuple[str, ...]:
        """Runs recorded as unconfirmed, or confirmed live runs never proved clean."""
        return tuple(block.run_id for block in self.cleanup_blocks() if block.run_id)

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
