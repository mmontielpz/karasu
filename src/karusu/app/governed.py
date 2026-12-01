"""One mission attempt verified by the AI-SDLC Lite command line.

Order: check the verifier, capture a baseline, dispatch, run the approved check, write the
result contract, verify, and record the outcome. Anything missing, unexpected, interrupted or
out of time ends BLOCKED or PARTIAL, never PASS. Nothing here accepts a result.

This detects changes after the fact. It confines no process: the provider and the check run
with the user's own rights, and the user can rewrite the evidence, the verifier or the check.
Validation narrows substitution; it cannot close the race between checking and executing.
"""

import asyncio
import hashlib
import json
import os
import shutil
import sys
import tempfile
import zipfile
from collections.abc import Mapping, Sequence
from contextlib import suppress
from dataclasses import asdict, dataclass
from pathlib import Path

from karusu.dispatch import Dispatcher
from karusu.domain import (
    Actor,
    ActorKind,
    AuthorizationError,
    EventKind,
    ExecutionEvent,
    ExecutionScope,
    Mission,
    MissionReport,
    MissionStatus,
    Outcome,
    RunStatus,
    SessionKind,
    ValidationError,
)
from karusu.providers import StopUnconfirmed
from karusu.providers.process import ProcessTree
from karusu.repository import RepositoryError, index_state
from karusu.storage import WorkspaceStore

# The accepted distribution (see the reuse manifest). The version string alone proves nothing.
ACCEPTED_VERSION = "2.0.0.dev2"
ACCEPTED_WHEEL_SHA256 = "36d202bcbc96047444acacee0a8e49188d0a9fc45632d82df0c10b65d1f568ba"
# Runs the verified package with no site hooks, no user paths and no existing bytecode.
_BOOTSTRAP = (
    "import runpy,sys; sys.path.append(sys.argv.pop(1)); "
    "runpy.run_module('ai_sdlc', run_name='__main__', alter_sys=True)"
)
_SHIM = b"""import sys
from ai_sdlc.cli import main
if __name__ == '__main__':
    sys.argv[0] = sys.argv[0].removesuffix('.exe')
    sys.exit(main())
"""

MAX_OUTPUT_BYTES = 256 * 1024
MAX_JSON_BYTES = 1024 * 1024
EVIDENCE_EVENT = "Verification evidence recorded"

_ENVIRONMENT = ("PATH", "HOME", "XDG_CONFIG_HOME", "LANG", "LC_CTYPE")
_OUTCOMES = {0: Outcome.PASS, 1: Outcome.PARTIAL, 2: Outcome.BLOCKED}
_SEVERITY = (Outcome.PASS, Outcome.PARTIAL, Outcome.BLOCKED)


@dataclass(frozen=True, kw_only=True)
class Limits:
    """Seconds allowed to each step."""

    run: float = 600.0
    check: float = 300.0
    verifier: float = 120.0


@dataclass(frozen=True, kw_only=True)
class Verifier:
    """Where the host installed the verifier, and the accepted wheel it was installed from."""

    executable: Path
    wheel: Path


@dataclass(frozen=True, kw_only=True)
class GovernedResult:
    outcome: Outcome
    result_revision: str
    summary: str
    evidence: Path
    recorded: bool  # False: the mission could not take a report, so nothing may be accepted.


class _Blocked(Exception):
    """The attempt cannot be verified. The message is a short, safe reason."""


@dataclass(frozen=True)
class _Command:
    code: int
    output: bytes
    truncated: bool


def _within(path: Path, repository: Path) -> bool:
    """Whether any step of resolving `path`, links included, passes through the repository."""
    pending = list(path.parts[1:])
    current = Path(path.anchor)
    for _ in range(200):
        if not pending:
            return current.is_relative_to(repository)
        part = pending.pop(0)
        current = current.parent if part == ".." else current / part
        if current.is_relative_to(repository):
            return True
        if current.is_symlink():
            target = Path(os.readlink(current))
            current = Path(target.anchor) if target.is_absolute() else current.parent
            pending[:0] = target.parts[1:] if target.is_absolute() else target.parts
    return True  # Too many links to follow: treat as unsafe.


def _outside_path(search: str, repository: Path) -> str:
    """PATH without relative entries or entries leading into the repository."""
    return os.pathsep.join(
        entry
        for entry in search.split(os.pathsep)
        if os.path.isabs(entry) and not _within(Path(entry), repository)
    )


def _require_program(program: Path, repository: Path, name: str) -> None:
    """An executable file named by its resolved path, never reached through the repository.

    Requiring the resolved path means the approved, validated and executed program are one.
    """
    if not program.is_absolute() or _within(program, repository):
        raise ValidationError(f"{name} must be an absolute path outside the repository")
    if os.path.realpath(program) != str(program):
        raise ValidationError(f"{name} must be given as its resolved path, without links")
    if not (program.is_file() and os.access(program, os.X_OK)):
        raise ValidationError(f"{name} is not an executable file")


def _require_check(scope: ExecutionScope, repository: Path) -> None:
    program = Path(scope.check_command[0])
    _require_program(program, repository, "the check program")
    if _digest(program) != scope.check_program_sha256:
        raise ValidationError("the check program differs from the approved content")


def verify_distribution(verifier: Verifier, repository: Path) -> tuple[Path, dict[str, str]]:
    """Compare the installed package with the accepted wheel. Returns its directory and facts."""
    executable, wheel = verifier.executable, verifier.wheel
    try:
        if _within(wheel, repository) or _digest(wheel) != ACCEPTED_WHEEL_SHA256:
            raise _Blocked("verifier wheel is not the accepted distribution")
        _require_program(executable, repository, "the verifier")
        script = executable.read_bytes()
        shebang, _, body = script.partition(b"\n")
        interpreter = f"#!{executable.parent}/python".encode()
        if not shebang.startswith(interpreter) or body != _SHIM:
            raise _Blocked("verifier executable is not the installed entry point")
        found = list(executable.parent.parent.glob("lib/python*/site-packages"))
        if len(found) != 1 or _within(found[0], repository):
            raise _Blocked("verifier installation layout is not recognized")
        site = found[0]
        with zipfile.ZipFile(wheel) as archive:
            expected = {
                name: archive.read(name)
                for name in archive.namelist()
                if name.startswith("ai_sdlc/") and not name.endswith("/")
            }
        installed = {}
        for path in (site / "ai_sdlc").rglob("*"):
            if "__pycache__" in path.parts:
                continue  # Never loaded: the interpreter is pointed away from caches.
            if path.is_symlink():
                raise _Blocked("verifier installation contains a link")
            if path.is_file():
                installed[path.relative_to(site).as_posix()] = path.read_bytes()
        if (site / "ai_sdlc").is_symlink() or not expected or installed != expected:
            raise _Blocked("verifier installation differs from the accepted wheel")
    except ValidationError as error:
        raise _Blocked(str(error)) from error
    except (OSError, zipfile.BadZipFile) as error:
        raise _Blocked("verifier executable or wheel is missing or unreadable") from error
    manifest = json.dumps(
        {name: hashlib.sha256(data).hexdigest() for name, data in installed.items()},
        sort_keys=True,
    )
    facts = {
        "verifier_path": str(executable)[:500],
        "verifier_version": ACCEPTED_VERSION,
        "verifier_wheel_sha256": ACCEPTED_WHEEL_SHA256,
        "verifier_package_sha256": hashlib.sha256(manifest.encode()).hexdigest(),
    }
    return site, facts


async def _command(
    argv: Sequence[str], cwd: str, timeout: float, name: str, repository: Path
) -> _Command:
    """Run one fixed argument vector with bounded time and output, then end its process tree."""
    environment = {key: os.environ[key] for key in _ENVIRONMENT if key in os.environ}
    # Inherited by any interpreter the command starts: no user hooks, no existing bytecode.
    environment["PYTHONDONTWRITEBYTECODE"] = "1"
    environment["PYTHONNOUSERSITE"] = "1"
    environment["PYTHONPYCACHEPREFIX"] = f"{os.devnull}/none"
    environment["PATH"] = _outside_path(environment.get("PATH", ""), repository)
    try:
        tree = await ProcessTree.spawn(argv, cwd=cwd, env=environment)
    except (OSError, ValueError) as error:
        raise _Blocked(f"{name} could not be started") from error
    output = bytearray()
    truncated = False

    async def drain(stream: asyncio.StreamReader) -> None:
        nonlocal truncated
        while chunk := await stream.read(65536):
            room = MAX_OUTPUT_BYTES - len(output)
            truncated = truncated or len(chunk) > room
            output.extend(chunk[: max(0, room)])

    readers = [
        asyncio.ensure_future(drain(stream))
        for stream in (tree.process.stdout, tree.process.stderr)
    ]
    try:
        tree.process.stdin.close()
        code = await tree.exit_code(timeout)
        if code is not None:
            # Read what is left. A descendant holding a pipe open makes the output incomplete.
            _, unfinished = await asyncio.wait(readers, timeout=1.0)
            truncated = truncated or bool(unfinished)
    finally:
        try:
            await tree.terminate()
        except StopUnconfirmed as error:
            raise _Blocked(f"{name} left processes that could not be stopped") from error
        finally:
            for reader in readers:
                reader.cancel()
            await asyncio.gather(*readers, return_exceptions=True)
    if code is None:
        raise _Blocked(f"{name} timed out")
    return _Command(code, bytes(output), truncated)


def _digest(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _write(path: Path, data: bytes) -> None:
    """Create a new evidence file. An existing one is never overwritten."""
    with path.open("xb") as handle:
        handle.write(data)


def _scope_digest(scope: ExecutionScope) -> str:
    return hashlib.sha256(json.dumps(asdict(scope), sort_keys=True).encode()).hexdigest()


def _load(path: Path, name: str) -> dict:
    try:
        if path.is_symlink() or path.stat().st_size > MAX_JSON_BYTES:
            raise _Blocked(f"{name} is not a bounded regular file")
        data = json.loads(path.read_bytes())
    except (OSError, ValueError, RecursionError) as error:
        raise _Blocked(f"{name} is missing or malformed") from error
    if not isinstance(data, dict):
        raise _Blocked(f"{name} is malformed")
    return data


def _content(root: Path, relative: str) -> str:
    """Identity of one changed path as it is now."""
    path = root / relative
    if path.is_symlink():
        return f"link:{os.readlink(path)}"
    if not path.exists():
        return "absent"
    if not path.is_file():
        raise _Blocked("a changed path is not a regular file")
    mode = "x" if path.stat().st_mode & 0o100 else "-"
    return f"file:{mode}:{_digest(path)}"


def _as_staged(root: Path, relative: str, algorithm: str) -> str | None:
    """The index entry this working-tree path would have, or None if it is absent."""
    path = root / relative
    if path.is_symlink():
        mode, data = "120000", os.fsencode(os.readlink(path))
    elif path.is_file():
        mode = "100755" if path.stat().st_mode & 0o100 else "100644"
        data = path.read_bytes()
    elif path.exists():
        raise _Blocked("a changed path is not a regular file")
    else:
        return None
    blob = b"blob %d\0" % len(data) + data
    return f"{mode} {hashlib.new(algorithm, blob).hexdigest()}"


def _codes(report: dict) -> str:
    """The verifier's stable failure codes, for the summary."""
    reasons = report.get("failure_reasons")
    if not isinstance(reasons, list):
        return ""
    codes = sorted({str(item.get("code", "")) for item in reasons if isinstance(item, dict)} - {""})
    return f" ({', '.join(codes)[:200]})" if codes else ""


class _Attempt:
    def __init__(self, root: Path, verifier: Verifier, evidence: Path, limits: Limits) -> None:
        self.root = root
        self.verifier = verifier
        self.evidence = evidence
        self.limits = limits
        self.digests: dict[str, str] = {}

    def keep(self, key: str, name: str) -> None:
        self.digests[key] = _digest(self.evidence / name)

    async def tool(self, name: str, *arguments: str) -> _Command:
        """Run the accepted package, validated again immediately before each use."""
        site, facts = verify_distribution(self.verifier, self.root)
        self.digests |= facts
        python = os.path.realpath(sys.executable)
        if _within(Path(python), self.root):
            raise _Blocked("the host interpreter lies in the repository")
        argv = (
            python,
            "-I",
            "-S",
            "-B",
            "-X",
            f"pycache_prefix={os.devnull}/none",
            "-c",
            _BOOTSTRAP,
            str(site),
            *arguments,
        )
        return await _command(argv, str(self.evidence), self.limits.verifier, name, self.root)

    async def baseline(self) -> None:
        target = self.evidence / "baseline.json"
        done = await self.tool(
            "baseline", "baseline", "--repo", str(self.root), "--out", str(target)
        )
        if done.code != 0:
            raise _Blocked(f"baseline failed with exit {done.code}")
        _load(target, "baseline record")
        self.keep("baseline_sha256", "baseline.json")

    async def check(self, scope: ExecutionScope) -> tuple[int, bool]:
        try:
            _require_check(scope, self.root)  # Again: the provider has run since.
        except (ValidationError, OSError) as error:
            raise _Blocked(str(error)) from error
        done = await _command(
            scope.check_command,
            str(self.root),
            self.limits.check,
            "required check",
            self.root,
        )
        _write(self.evidence / "check.log", done.output)
        self.keep("check_sha256", "check.log")
        return done.code, done.truncated

    async def identity(self) -> tuple[str, dict]:
        """The result revision: HEAD, the whole index and the content of every changed path.

        A path whose index entry matches neither HEAD nor the working tree is refused.
        """
        template = self.evidence / f"template-{len(os.listdir(self.evidence))}.json"
        done = await self.tool(
            "result template",
            "result-template",
            "--repo",
            str(self.root),
            "--baseline-record",
            str(self.evidence / "baseline.json"),
            "--out",
            str(template),
        )
        if done.code != 0:
            raise _Blocked(f"result template failed with exit {done.code}")
        contract = _load(template, "result template")
        paths = contract.get("modified_paths")
        if not isinstance(paths, list) or not all(isinstance(path, str) for path in paths):
            raise _Blocked("result template lists no changed paths")
        try:
            state = await index_state(self.root)
        except RepositoryError as error:
            raise _Blocked(f"the repository state is ambiguous: {error}"[:300]) from error
        algorithm = "sha256" if len(state.head) == 64 else "sha1"
        differing = {
            path
            for path in state.staged.keys() | state.committed.keys()
            if state.staged.get(path) != state.committed.get(path)
        }
        for path in differing:
            if state.staged.get(path) != _as_staged(self.root, path, algorithm):
                raise _Blocked("staged and working-tree content differ")
        content = {
            "head": state.head,
            "index": sorted(state.staged.items()),
            "paths": {path: _content(self.root, path) for path in sorted({*paths, *differing})},
        }
        digest = hashlib.sha256(json.dumps(content, sort_keys=True).encode()).hexdigest()
        return f"{state.head}+sha256:{digest}", contract

    async def verify(
        self, task_id: str, scope: ExecutionScope, checked: tuple[int, bool] | None, failure: str
    ) -> tuple[Outcome, str, str]:
        """Write the contract, run the verifier and combine its verdict with the host's."""
        revision, contract = await self.identity()
        command = json.dumps(scope.check_command)
        host, reason = Outcome.PASS, ""
        if failure:
            host, reason = Outcome.BLOCKED, failure
        elif checked is None:
            host, reason = Outcome.BLOCKED, "no required check was declared"
        elif checked[0] != 0:
            host, reason = Outcome.BLOCKED, f"required check failed with exit {checked[0]}"
        elif checked[1]:
            host, reason = Outcome.PARTIAL, "required check output is incomplete"
        contract |= {
            "task_id": task_id,
            "allowed_paths": list(scope.allowed_paths),
            "allowed_sensitive_paths": list(scope.allowed_sensitive_paths),
            "protected_paths": list(scope.protected_paths),
            "ignorable_paths": list(scope.ignorable_paths),
            "required_verification": [command] if scope.check_command else [],
            "verification": [],
            "claimed_status": host.value.upper(),
            "execution_state": "interrupted" if failure else "complete",
        }
        if checked is not None:
            contract["verification"] = [
                {
                    "command": command,
                    "exit_code": checked[0],
                    "evidence": "check.log",
                    "sha256": self.digests["check_sha256"],
                    "execution": {"mode": "live"},
                }
            ]
        result = self.evidence / "result.json"
        _write(result, json.dumps(contract, indent=2, sort_keys=True).encode())
        self.keep("result_sha256", "result.json")
        if _digest(self.evidence / "baseline.json") != self.digests["baseline_sha256"]:
            raise _Blocked("baseline record changed during the attempt")
        report = self.evidence / "report.json"
        done = await self.tool(
            "verifier",
            "verify",
            "--repo",
            str(self.root),
            "--result",
            str(result),
            "--baseline-record",
            str(self.evidence / "baseline.json"),
            "--out",
            str(report),
        )
        self.digests["verifier_exit"] = str(done.code)
        verdict = _OUTCOMES.get(done.code)
        if verdict is None:
            raise _Blocked(f"verifier ended with unexpected exit {done.code}")
        data = _load(report, "verifier report")
        self.keep("report_sha256", "report.json")
        if (
            data.get("schema") != "ai-sdlc-lite-verification/1"
            or data.get("status") != verdict.value.upper()
            or data.get("task_id") != task_id
        ):
            raise _Blocked("verifier report does not match its exit or this mission")
        if (await self.identity())[0] != revision:
            raise _Blocked("the repository changed during verification")
        outcome = max(host, verdict, key=_SEVERITY.index)
        if not reason and verdict is not Outcome.PASS:
            reason = f"verifier returned {verdict.value.upper()}{_codes(data)}"
        return outcome, revision, reason


def _cancelled(cancel: asyncio.Event | None) -> bool:
    return cancel is not None and cancel.is_set()


def _evidence_directory(evidence_root: Path, repository: Path, mission_id: str) -> Path:
    if not evidence_root.is_absolute() or evidence_root.resolve().is_relative_to(repository):
        raise ValidationError("evidence must be stored at an absolute path outside the repository")
    evidence_root.mkdir(mode=0o700, parents=True, exist_ok=True)
    return Path(tempfile.mkdtemp(prefix=f"{mission_id}-", dir=evidence_root.resolve()))


def _record(
    store: WorkspaceStore,
    session_id: str,
    mission_id: str,
    scope_revision: int,
    actor: Actor,
    outcome: Outcome,
    revision: str,
    summary: str,
    attributes: Mapping[str, str],
) -> bool:
    """Store evidence and report together, only while the same authority still stands."""
    with store.transaction():
        mission = store.get_mission(mission_id)
        if mission.scope.revision != scope_revision:
            return False
        if any(run.mission_id == mission_id and not run.finished_at for run in store.list_runs()):
            return False
        if mission.status is MissionStatus.AUTHORIZED:
            mission = store.start_mission(mission_id, session_id, actor)
        if mission.status is not MissionStatus.RUNNING:
            return False
        store.record_event(
            ExecutionEvent(
                workspace_id=mission.workspace_id,
                kind=EventKind.CHECK,
                summary=EVIDENCE_EVENT,
                session_id=session_id,
                mission_id=mission_id,
                attributes=dict(attributes),
            )
        )
        store.report_mission(
            mission_id,
            MissionReport(actor=actor, outcome=outcome, result_revision=revision, summary=summary),
        )
    return True


async def run_governed(
    store: WorkspaceStore,
    dispatcher: Dispatcher,
    session_id: str,
    provider_id: str,
    *,
    actor: Actor,
    verifier: Verifier,
    evidence_root: Path,
    limits: Limits | None = None,
    cancel: asyncio.Event | None = None,
) -> GovernedResult:
    """Attempt one authorized mission and record a verified outcome. Acceptance stays human.

    A result that could not be recorded is always BLOCKED.
    """
    limits = limits or Limits()
    if actor.kind is ActorKind.HUMAN:
        raise ValidationError("the report is made by an agent or the system, not a person")
    session = store.get_session(session_id)
    session.require_open(SessionKind.EXECUTION)
    mission = store.get_mission(session.mission_id)
    if mission.status is not MissionStatus.AUTHORIZED:
        raise ValidationError("a governed attempt starts from an authorized mission")
    scope = mission.scope
    if not scope.allowed_paths:
        raise ValidationError("a governed attempt needs allowed paths")
    root = Path(store.workspace.repository.root).resolve()
    if scope.check_command:
        _require_check(scope, root)
    attempt = _Attempt(root, verifier, _evidence_directory(evidence_root, root, mission.id), limits)
    outcome, reason = Outcome.BLOCKED, ""
    revision = f"unverified:{attempt.evidence.name}"

    def finish() -> GovernedResult:
        nonlocal outcome
        summary = f"Verified attempt {outcome.value.upper()}"
        summary = f"{summary}: {reason}"[:500] if reason else summary
        attributes = {
            "evidence_directory": str(attempt.evidence)[:500],
            "scope_sha256": _scope_digest(scope),
            **attempt.digests,
        }
        recorded = _record(
            store,
            session_id,
            mission.id,
            scope.revision,
            actor,
            outcome,
            revision,
            summary,
            attributes,
        )
        if not recorded:
            outcome = Outcome.BLOCKED
            summary = f"Attempt BLOCKED: not recorded. {reason}"[:500]
        return GovernedResult(
            outcome=outcome,
            result_revision=revision,
            summary=summary,
            evidence=attempt.evidence,
            recorded=recorded,
        )

    try:
        await attempt.baseline()
        if _cancelled(cancel):
            raise _Blocked("the attempt was cancelled")
        run = await dispatcher.execute(
            session_id,
            provider_id,
            actor=actor,
            timeout_seconds=limits.run,
            cancel=cancel,
        )
        failure = ""
        if not run.provider_stopped:
            raise _Blocked("the provider could not be stopped")
        if run.status is not RunStatus.COMPLETED:
            failure = f"provider run ended {run.status.value}"
        elif run.denied_tools:
            failure = "provider was refused a permission"
        checked = None
        if not failure and scope.check_command and not _cancelled(cancel):
            try:
                checked = await attempt.check(scope)
            except _Blocked as error:  # Still verified, as an interrupted attempt.
                failure = str(error)
        if not failure and _cancelled(cancel):
            failure = "the attempt was cancelled"
        outcome, revision, reason = await attempt.verify(mission.id, scope, checked, failure)
        if _cancelled(cancel):
            outcome, reason = Outcome.BLOCKED, reason or "the attempt was cancelled"
    except _Blocked as error:
        reason = str(error)
    except OSError:
        reason = "an evidence or repository file could not be accessed"
    except BaseException:
        # Interrupted or broken: leave a BLOCKED record if the store still allows one.
        reason = "the attempt was interrupted or failed"
        with suppress(Exception):
            finish()
        raise
    return finish()


@dataclass(frozen=True, kw_only=True)
class RecordedVerification:
    outcome: Outcome
    result_revision: str
    attributes: Mapping[str, str | int | bool]
    intact: bool  # Every recorded evidence digest still matches its file.


_FILES = {
    "baseline_sha256": "baseline.json",
    "check_sha256": "check.log",
    "result_sha256": "result.json",
    "report_sha256": "report.json",
}


def recorded_verification(store: WorkspaceStore, mission_id: str) -> RecordedVerification | None:
    """Read back a stored outcome, for example after a restart. None: nothing was reported."""
    mission = store.get_mission(mission_id)
    if mission.report is None:
        return None
    attributes = None
    after = 0
    while page := store.list_events(mission_id=mission_id, after=after, limit=500):
        for event in page:
            if event.kind is EventKind.CHECK and event.summary == EVIDENCE_EVENT:
                attributes = event.attributes
        after = page[-1].sequence
    if attributes is None:
        return None
    directory = Path(str(attributes["evidence_directory"]))
    intact = True
    for key, name in _FILES.items():
        if key in attributes:
            try:
                intact = intact and _digest(directory / name) == attributes[key]
            except OSError:
                intact = False
    return RecordedVerification(
        outcome=mission.report.outcome,
        result_revision=mission.report.result_revision,
        attributes=attributes,
        intact=intact,
    )


_REQUIRED_EVIDENCE = (*_FILES, "verifier_exit", "verifier_package_sha256", "scope_sha256")


async def accept_governed(
    store: WorkspaceStore,
    mission_id: str,
    actor: Actor,
    *,
    scope_revision: int,
    result_revision: str,
    reference: str,
    verifier: Verifier,
    limits: Limits | None = None,
) -> Mission:
    """Gate 2 for a verified attempt: accept only if the PASS still describes the repository.

    The evidence must be intact and consistent, the verifier must still pass the stored
    contract, and the result revision must be unchanged. A change between this recheck and
    the stored decision is not detected.
    """
    if actor.kind is not ActorKind.HUMAN:
        raise AuthorizationError("only a human can accept")

    def standing() -> tuple[Mission, Path]:
        mission = store.get_mission(mission_id)
        stored = recorded_verification(store, mission_id)
        if (
            mission.status is not MissionStatus.REPORTED
            or mission.scope.revision != scope_revision
            or stored is None
            or stored.result_revision != result_revision
            or stored.outcome is not Outcome.PASS
        ):
            raise AuthorizationError("there is no matching verified PASS to accept")
        attributes = stored.attributes
        if not stored.intact or any(key not in attributes for key in _REQUIRED_EVIDENCE):
            raise AuthorizationError("verification evidence is missing or was modified")
        if attributes["verifier_exit"] != "0" or attributes["scope_sha256"] != _scope_digest(
            mission.scope
        ):
            raise AuthorizationError("verification evidence does not match this mission")
        return mission, Path(str(attributes["evidence_directory"]))

    _, evidence = standing()
    root = Path(store.workspace.repository.root).resolve()
    try:
        report = _load(evidence / "report.json", "verifier report")
        if report.get("status") != "PASS" or report.get("task_id") != mission_id:
            raise _Blocked("the stored report is not a PASS for this mission")
        scratch = Path(tempfile.mkdtemp(prefix="recheck-", dir=evidence))
        shutil.copyfile(evidence / "baseline.json", scratch / "baseline.json")
        attempt = _Attempt(root, verifier, scratch, limits or Limits())
        attempt.keep("baseline_sha256", "baseline.json")
        if (await attempt.identity())[0] != result_revision:
            raise _Blocked("the repository no longer matches the accepted result")
        shutil.copyfile(evidence / "check.log", scratch / "check.log")
        shutil.copyfile(evidence / "result.json", scratch / "result.json")
        again = await attempt.tool(
            "verifier",
            "verify",
            "--repo",
            str(root),
            "--result",
            str(scratch / "result.json"),
            "--baseline-record",
            str(scratch / "baseline.json"),
            "--out",
            str(scratch / "report.json"),
        )
        if again.code != 0 or _load(scratch / "report.json", "report").get("status") != "PASS":
            raise _Blocked("the verifier no longer passes this result")
        if (await attempt.identity())[0] != result_revision:
            raise _Blocked("the repository changed during the recheck")
    except (_Blocked, OSError) as error:
        raise AuthorizationError(f"result cannot be accepted: {error}"[:300]) from error
    with store.transaction():
        standing()  # Authority and evidence may have changed while rechecking.
        return store.accept_mission(
            mission_id,
            actor,
            scope_revision=scope_revision,
            result_revision=result_revision,
            reference=reference,
            rechecked_revision=result_revision,
        )
