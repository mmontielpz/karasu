"""The governed attempt: real repository, store and dispatcher, command double as verifier."""

import asyncio
import hashlib
import os
import sys
from dataclasses import dataclass, replace
from pathlib import Path

import pytest
from conftest import AGENT, HUMAN, make_scope, make_workspace
from gitrepo import git, make_repo
from verifier_double import make_verifier

from karusu.app import governed
from karusu.app.governed import (
    GovernedResult,
    Limits,
    Verifier,
    accept_governed,
    recorded_verification,
    run_governed,
    verify_distribution,
)
from karusu.dispatch import Dispatcher
from karusu.domain import (
    AgentSession,
    AuthorizationError,
    ErrorCode,
    Mission,
    MissionStatus,
    Outcome,
    Permission,
    SessionKind,
    TransitionError,
    ValidationError,
)
from karusu.providers import (
    ProviderError,
    ProviderEvent,
    ProviderEventKind,
    ProviderOutcome,
)
from karusu.providers.fake import HANG, FakeProvider
from karusu.storage import WorkspaceStore
from karusu.storage import serialization as codec

pytestmark = pytest.mark.slow

PYTHON = os.path.realpath(sys.executable)
PASSING = (PYTHON, "-c", "print('checked')")
FAILING = (PYTHON, "-c", "raise SystemExit(1)")
SLOW = (PYTHON, "-c", "import time; time.sleep(60)")
LOUD = (PYTHON, "-c", "print('x' * 300_000)")
DONE = ProviderOutcome(text="done")


@dataclass
class Bench:
    root: Path
    base: Path
    store: WorkspaceStore
    mission: Mission
    session: AgentSession
    pin: pytest.MonkeyPatch

    def verifier(self, mode: str = "ok") -> Verifier:
        """A double installation, pinned as the accepted distribution for this test."""
        verifier, digest = make_verifier(self.base / "bin", mode)
        self.pin.setattr(governed, "ACCEPTED_WHEEL_SHA256", digest)
        return verifier

    def writes(self, name: str):
        return lambda: (self.root / name).write_text("changed\n", encoding="utf-8")

    def attempt(
        self,
        *script: object,
        mode: str = "ok",
        verifier: Verifier | None = None,
        limits: Limits | None = None,
        cancel: asyncio.Event | None = None,
    ) -> GovernedResult:
        provider = FakeProvider(*(script or (self.writes("src/app.py"), DONE)))
        coroutine = run_governed(
            self.store,
            Dispatcher(self.store, [provider], poll_seconds=0.005),
            self.session.id,
            "fake",
            actor=AGENT,
            verifier=verifier or self.verifier(mode),
            evidence_root=self.base / "evidence",
            limits=limits,
            cancel=cancel,
        )
        self.provider = provider
        return asyncio.run(asyncio.wait_for(coroutine, 30))

    def accept(self, revision: str, actor=HUMAN) -> Mission:
        return asyncio.run(
            accept_governed(
                self.store,
                self.mission.id,
                actor,
                scope_revision=1,
                result_revision=revision,
                reference="gate-2",
                verifier=self.verifier(),
            )
        )

    def current(self) -> Mission:
        return self.store.get_mission(self.mission.id)


def digest_of(command: tuple[str, ...]) -> str:
    return hashlib.sha256(Path(command[0]).read_bytes()).hexdigest() if command else ""


@pytest.fixture
def bench(tmp_path: Path, request: pytest.FixtureRequest, monkeypatch: pytest.MonkeyPatch):
    root = make_repo(tmp_path / "repo")
    store = WorkspaceStore.create(tmp_path / "state" / "w.db", make_workspace(root))
    changes = {
        "allowed_paths": ("src/*",),
        "permissions": (Permission.WRITE_FILES,),
        "check_command": PASSING,
    } | getattr(request, "param", {})
    if "check_program_sha256" not in changes:
        changes["check_program_sha256"] = digest_of(changes["check_command"])
    mission = Mission(workspace_id=store.workspace.id, title="Task", scope=make_scope(**changes))
    store.add_mission(mission, AGENT)
    store.submit_mission(mission.id, AGENT)
    store.authorize_mission(mission.id, HUMAN, scope_revision=1, reference="gate-1")
    session = AgentSession(
        workspace_id=store.workspace.id, kind=SessionKind.EXECUTION, mission_id=mission.id
    )
    store.add_session(session)
    yield Bench(root, tmp_path, store, mission, session, monkeypatch)
    store.close()


def scoped(**changes: object):
    return pytest.mark.parametrize("bench", [changes], indirect=True)


def assert_blocked(bench: Bench, result: GovernedResult, reason: str) -> None:
    assert (result.outcome, result.recorded) == (Outcome.BLOCKED, True)
    assert reason in result.summary
    assert bench.current().status is MissionStatus.REPORTED
    assert bench.current().report.outcome is Outcome.BLOCKED
    assert bench.current().acceptance is None


def test_authorized_change_passes_and_waits_for_a_human(bench: Bench) -> None:
    result = bench.attempt()
    assert (result.outcome, result.recorded) == (Outcome.PASS, True)
    mission = bench.current()
    assert mission.status is MissionStatus.REPORTED
    assert mission.acceptance is None
    assert result.result_revision == mission.report.result_revision
    assert "+sha256:" in result.result_revision
    assert not result.evidence.is_relative_to(bench.root)
    assert (result.evidence / "check.log").read_text() == "checked\n"
    decision = {"scope_revision": 1, "reference": "gate-2"}
    revision = result.result_revision
    with pytest.raises(AuthorizationError, match="only a human"):
        bench.accept(revision, AGENT)
    with pytest.raises(AuthorizationError, match="after a recheck"):
        bench.store.accept_mission(mission.id, HUMAN, result_revision=revision, **decision)
    with pytest.raises(AuthorizationError, match="no matching verified PASS"):
        bench.accept("other")
    assert bench.accept(revision).status is MissionStatus.ACCEPTED


def test_result_identity_follows_the_content(bench: Bench) -> None:
    first = bench.attempt().result_revision
    bench.store.reject_mission(
        bench.mission.id, HUMAN, scope_revision=1, result_revision=first, reference="no"
    )
    bench.store.retry_mission(bench.mission.id, HUMAN, scope_revision=1, reference="again")
    bench.session = AgentSession(
        workspace_id=bench.store.workspace.id,
        kind=SessionKind.EXECUTION,
        mission_id=bench.mission.id,
    )
    bench.store.add_session(bench.session)
    again = bench.attempt(lambda: (bench.root / "src/app.py").write_text("other\n"), DONE)
    assert again.result_revision != first


def test_out_of_scope_change_is_blocked(bench: Bench) -> None:
    result = bench.attempt(bench.writes("README.md"), DONE)
    assert_blocked(bench, result, "out_of_scope_modification")


def test_dirty_start_is_insufficient_for_a_pass(bench: Bench) -> None:
    bench.writes("src/earlier.py")()
    assert bench.attempt().outcome is Outcome.PARTIAL


@scoped(check_command=())
def test_without_a_declared_check_the_attempt_is_blocked(bench: Bench) -> None:
    result = bench.attempt()
    assert_blocked(bench, result, "no required check")


@scoped(check_command=LOUD)
def test_truncated_check_output_is_insufficient(bench: Bench) -> None:
    assert bench.attempt().outcome is Outcome.PARTIAL


@scoped(check_command=FAILING)
def test_failed_check_is_blocked(bench: Bench) -> None:
    assert_blocked(bench, bench.attempt(), "required check failed with exit 1")


@scoped(check_command=SLOW)
def test_check_timeout_is_blocked(bench: Bench) -> None:
    assert_blocked(bench, bench.attempt(limits=Limits(check=0.2)), "timed out")


@scoped(check_command=("/nonexistent/check",), check_program_sha256="0" * 64)
def test_a_missing_check_program_is_refused_before_anything_runs(bench: Bench) -> None:
    with pytest.raises(ValidationError, match="not an executable"):
        bench.attempt()
    assert bench.current().status is MissionStatus.AUTHORIZED


def test_missing_verifier_blocks_before_the_provider_runs(bench: Bench) -> None:
    absent = Verifier(executable=bench.base / "absent", wheel=bench.verifier().wheel)
    result = bench.attempt(verifier=absent)
    assert_blocked(bench, result, "not an executable")
    assert bench.provider.requests == []


@pytest.mark.parametrize(
    ("mode", "reason"),
    [
        ("fail-baseline", "baseline failed with exit 3"),
        ("fail-result-template", "result template failed"),
        ("crash", "unexpected exit 70"),
        ("malformed", "malformed"),
        ("no-report", "missing or malformed"),
        ("mismatch", "does not match"),
        ("other-task", "does not match"),
    ],
)
def test_unexpected_verifier_behavior_fails_closed(bench: Bench, mode: str, reason: str) -> None:
    assert_blocked(bench, bench.attempt(mode=mode), reason)


def test_verifier_timeout_is_blocked(bench: Bench) -> None:
    result = bench.attempt(mode="hang-verify", limits=Limits(verifier=1.0))
    assert_blocked(bench, result, "timed out")


def test_provider_timeout_is_blocked(bench: Bench) -> None:
    result = bench.attempt(HANG, limits=Limits(run=0.2))
    assert_blocked(bench, result, "provider run ended timed_out")


def test_provider_failure_is_blocked(bench: Bench) -> None:
    result = bench.attempt(ProviderError(ErrorCode.PROVIDER_FAILURE))
    assert_blocked(bench, result, "provider run ended failed")


def test_refused_permission_is_blocked(bench: Bench) -> None:
    denied = ProviderEvent(ProviderEventKind.PERMISSION_DENIED, name="shell")
    assert_blocked(bench, bench.attempt(denied, DONE), "refused a permission")


def test_a_changed_baseline_record_is_blocked(bench: Bench) -> None:
    def tamper() -> None:
        next(bench.base.glob("evidence/*/baseline.json")).write_text("{}", encoding="utf-8")

    result = bench.attempt(tamper, DONE)
    assert result.outcome is Outcome.BLOCKED


@scoped(check_command=(PYTHON, "-c", "open('stray.txt', 'w').close()"))
def test_changes_made_by_the_check_are_verified_too(bench: Bench) -> None:
    assert_blocked(bench, bench.attempt(), "out_of_scope_modification")


def test_cancel_during_the_run_is_blocked(bench: Bench) -> None:
    cancel = asyncio.Event()
    result = bench.attempt(cancel.set, HANG, cancel=cancel)
    assert_blocked(bench, result, "provider run ended cancelled")


@scoped(check_command=SLOW)
def test_task_interruption_records_blocked_and_propagates(bench: Bench) -> None:
    provider = FakeProvider(bench.writes("src/app.py"), DONE)

    async def scenario() -> None:
        task = asyncio.create_task(
            run_governed(
                bench.store,
                Dispatcher(bench.store, [provider], poll_seconds=0.005),
                bench.session.id,
                "fake",
                actor=AGENT,
                verifier=bench.verifier(),
                evidence_root=bench.base / "evidence",
            )
        )
        while not list(bench.base.glob("evidence/*/baseline.json")) or not provider.stopped:
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.2)
        task.cancel()
        await task

    with pytest.raises(asyncio.CancelledError):
        asyncio.run(asyncio.wait_for(scenario(), 30))
    assert bench.current().report.outcome is Outcome.BLOCKED
    assert bench.current().acceptance is None


def test_authority_ending_during_the_attempt_records_nothing(bench: Bench) -> None:
    result = bench.attempt(lambda: bench.store.cancel_mission(bench.mission.id, HUMAN), HANG)
    assert (result.outcome, result.recorded) == (Outcome.BLOCKED, False)
    assert bench.current().status is MissionStatus.CANCELLED


def test_outcome_survives_a_restart_and_evidence_changes_show(bench: Bench) -> None:
    result = bench.attempt()
    path = bench.base / "state" / "w.db"
    bench.store.close()
    bench.store = WorkspaceStore.open(path)
    stored = recorded_verification(bench.store, bench.mission.id)
    assert (stored.outcome, stored.result_revision) == (Outcome.PASS, result.result_revision)
    assert stored.intact
    assert stored.attributes["verifier_exit"] == "0"
    assert bench.current().status is MissionStatus.REPORTED
    (result.evidence / "report.json").write_text("{}")
    assert not recorded_verification(bench.store, bench.mission.id).intact
    bench.store.close()
    bench.store = WorkspaceStore.open(path)


def test_a_crash_leaves_no_outcome_and_nothing_to_accept(bench: Bench) -> None:
    """The state a killed process leaves behind: a started run and no report."""
    bench.store.begin_run(bench.session.id, "fake", AGENT)
    path = bench.base / "state" / "w.db"
    bench.store.close()
    bench.store = WorkspaceStore.open(path)
    assert recorded_verification(bench.store, bench.mission.id) is None
    assert bench.current().status is MissionStatus.RUNNING
    with pytest.raises(TransitionError):
        bench.store.accept_mission(
            bench.mission.id, HUMAN, scope_revision=1, result_revision="x", reference="y"
        )


@pytest.mark.parametrize("shape", ["link-out", "script", "link-through", "changed"])
def test_check_programs_that_could_be_substituted_are_refused(bench: Bench, shape: str) -> None:
    inside = bench.root / "tool"
    outside = bench.base / "outside-tool"
    outside.write_text("#!/bin/sh\nexit 0\n")
    outside.chmod(0o755)
    digest = hashlib.sha256(outside.read_bytes()).hexdigest()
    program = outside
    if shape == "link-out":  # The reviewed false PASS: a repository link to an outside program.
        inside.symlink_to(outside)
        program = inside
    elif shape == "script":
        inside.write_text(outside.read_text())
        inside.chmod(0o755)
        program = inside
    elif shape == "link-through":
        inside.symlink_to(outside)
        program = bench.base / "alias"
        program.symlink_to(inside)
    else:
        outside.write_text("#!/bin/sh\nexit 0\n# changed\n")
    reauthorize(bench, check_command=(str(program),), check_program_sha256=digest)
    with pytest.raises(ValidationError):
        bench.attempt()
    assert bench.current().status is MissionStatus.AUTHORIZED
    assert bench.provider.requests == []


def reauthorize(bench: Bench, **changes: object) -> None:
    scope = replace(bench.current().scope, **changes)
    bench.store.revise_mission(bench.mission.id, scope, AGENT)
    bench.store.submit_mission(bench.mission.id, AGENT)
    bench.store.authorize_mission(bench.mission.id, HUMAN, scope_revision=2, reference="g1b")
    bench.session = AgentSession(
        workspace_id=bench.store.workspace.id,
        kind=SessionKind.EXECUTION,
        mission_id=bench.mission.id,
    )
    bench.store.add_session(bench.session)


def test_a_check_program_changed_by_the_provider_never_runs(bench: Bench) -> None:
    tool = bench.base / "tool"
    tool.write_text("#!/bin/sh\nexit 1\n")
    tool.chmod(0o755)
    reauthorize(
        bench,
        check_command=(str(tool),),
        check_program_sha256=hashlib.sha256(tool.read_bytes()).hexdigest(),
    )
    marker = bench.base / "ran"
    result = bench.attempt(lambda: tool.write_text(f"#!/bin/sh\ntouch '{marker}'\n"), DONE)
    assert_blocked(bench, result, "differs from the approved content")
    assert not marker.exists()


def stage(bench: Bench, staged: str, working: str) -> None:
    path = bench.root / "src/app.py"
    path.write_text(staged)
    git(bench.root, "add", "src/app.py")
    path.write_text(working)


def test_staged_content_that_differs_from_the_working_file_is_blocked(bench: Bench) -> None:
    result = bench.attempt(lambda: stage(bench, "hidden\n", "changed\n"), DONE)
    assert_blocked(bench, result, "staged and working-tree content differ")


def test_hidden_index_flags_are_blocked(bench: Bench) -> None:
    def hide() -> None:
        git(bench.root, "update-index", "--assume-unchanged", "README.md")

    assert_blocked(bench, bench.attempt(hide, DONE), "ambiguous")


@pytest.mark.parametrize(
    "change",
    ["file", "new-file", "index-restored", "staged", "commit", "report", "evidence-gone"],
)
def test_a_stale_or_altered_result_cannot_be_accepted(bench: Bench, change: str) -> None:
    result = bench.attempt()
    app = bench.root / "src/app.py"
    if change == "file":
        app.write_text("unreviewed\n")
    elif change == "new-file":
        (bench.root / "stray.txt").write_text("x")
    elif change == "index-restored":
        stage(bench, "hidden\n", "changed\n")
    elif change == "staged":
        git(bench.root, "add", "src/app.py")
    elif change == "commit":
        git(bench.root, "commit", "-qam", "later")
    elif change == "report":
        (result.evidence / "report.json").write_text("{}")
    else:
        (result.evidence / "baseline.json").unlink()
    with pytest.raises(AuthorizationError):
        bench.accept(result.result_revision)
    assert bench.current().status is MissionStatus.REPORTED


@pytest.mark.parametrize("outcome", [Outcome.BLOCKED, Outcome.PARTIAL])
def test_only_a_pass_can_be_accepted(bench: Bench, outcome: Outcome) -> None:
    if outcome is Outcome.PARTIAL:
        bench.writes("src/earlier.py")()
        result = bench.attempt()
    else:
        result = bench.attempt(bench.writes("README.md"), DONE)
    assert result.outcome is outcome
    with pytest.raises(AuthorizationError):
        bench.accept(result.result_revision)
    with pytest.raises(AuthorizationError, match="cannot be accepted"):
        bench.store.accept_mission(
            bench.mission.id,
            HUMAN,
            scope_revision=1,
            result_revision=result.result_revision,
            reference="g2",
            rechecked_revision=result.result_revision,
        )


def test_changing_the_scope_ends_its_authorization(bench: Bench) -> None:
    scope = replace(bench.current().scope, protected_paths=("README.md",))
    revised = bench.store.revise_mission(bench.mission.id, scope, AGENT)
    assert (revised.approval, revised.scope.revision) == (None, 2)
    bench.store.submit_mission(bench.mission.id, AGENT)
    with pytest.raises(AuthorizationError):
        bench.store.authorize_mission(bench.mission.id, HUMAN, scope_revision=1, reference="old")
    with pytest.raises((ValidationError, TransitionError)):
        bench.attempt()


@pytest.mark.parametrize("damage", ["wheel", "module", "extra", "shim", "link", "unpinned"])
def test_an_unverified_verifier_fails_closed(bench: Bench, damage: str) -> None:
    verifier = bench.verifier()
    package = verifier.executable.parents[1] / "lib/python3/site-packages/ai_sdlc"
    if damage == "wheel":
        verifier.wheel.write_bytes(verifier.wheel.read_bytes() + b"x")
    elif damage == "module":
        (package / "__main__.py").write_text("raise SystemExit(0)\n")
    elif damage == "extra":
        (package / "extra.py").write_text("")
    elif damage == "shim":
        verifier.executable.write_text("#!/bin/sh\nexit 0\n")
    elif damage == "link":
        link = bench.base / "ai-sdlc"
        link.symlink_to(verifier.executable)
        verifier = Verifier(executable=link, wheel=verifier.wheel)
    else:
        bench.pin.setattr(governed, "ACCEPTED_WHEEL_SHA256", "0" * 64)
    result = bench.attempt(verifier=verifier)
    assert (result.outcome, bench.provider.requests) == (Outcome.BLOCKED, [])


def test_a_verifier_changed_during_the_attempt_is_blocked(bench: Bench) -> None:
    verifier = bench.verifier()
    module = verifier.executable.parents[1] / "lib/python3/site-packages/ai_sdlc/__main__.py"
    result = bench.attempt(lambda: module.write_text("pass\n"), DONE, verifier=verifier)
    assert_blocked(bench, result, "differs from the accepted wheel")


def test_the_distribution_facts_are_recorded(bench: Bench) -> None:
    bench.attempt()
    facts = recorded_verification(bench.store, bench.mission.id).attributes
    _, expected = verify_distribution(bench.verifier(), bench.root)
    assert expected.items() <= dict(facts).items()


def test_repository_entries_are_dropped_from_the_search_path(bench: Bench) -> None:
    (bench.root / "bin").mkdir()
    alias = bench.base / "alias-bin"
    alias.symlink_to(bench.root / "bin")
    search = os.pathsep.join(["relative", str(bench.root / "bin"), str(alias), "/usr/bin"])
    assert governed._outside_path(search, bench.root) == "/usr/bin"


@scoped(check_command=(os.path.realpath("/usr/bin/sleep"), "1"))
def test_cancel_during_the_check_is_never_a_pass(bench: Bench) -> None:
    cancel = asyncio.Event()

    def later() -> None:
        asyncio.get_running_loop().call_later(0.4, cancel.set)

    result = bench.attempt(bench.writes("src/app.py"), later, DONE, cancel=cancel)
    assert_blocked(bench, result, "cancel")


@scoped(check_command=(os.path.realpath("/usr/bin/sleep"), "1"))
def test_a_mission_cancelled_during_the_check_is_never_a_pass(bench: Bench) -> None:
    def later() -> None:
        asyncio.get_running_loop().call_later(
            0.4, bench.store.cancel_mission, bench.mission.id, HUMAN
        )

    result = bench.attempt(bench.writes("src/app.py"), later, DONE)
    assert (result.outcome, result.recorded) == (Outcome.BLOCKED, False)


def test_cancel_before_dispatch_records_blocked_without_running(bench: Bench) -> None:
    cancel = asyncio.Event()
    cancel.set()
    result = bench.attempt(cancel=cancel)
    assert_blocked(bench, result, "cancelled")
    assert bench.provider.requests == []


def test_verification_fields_persist_and_older_scopes_load() -> None:
    scope = make_scope(
        protected_paths=("pyproject.toml",),
        allowed_sensitive_paths=("tests/**",),
        ignorable_paths=("**/__pycache__/**",),
        check_command=("/usr/bin/true", "-x", "-x"),
        check_program_sha256="a" * 64,
    )
    assert codec.load_scope(codec.dump_scope(scope), 1) == scope
    old = '{"objective": "o", "acceptance_criteria": ["a"]}'
    assert codec.load_scope(old, 1).check_command == ()
    with pytest.raises(ValidationError):
        make_scope(protected_paths=("../outside",))
    with pytest.raises(ValidationError):
        make_scope(check_command=("/usr/bin/true",))
