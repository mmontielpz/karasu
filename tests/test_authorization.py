"""What one confirmation covers, what older records mean, and how far the guarantees reach."""

import os
import subprocess
import sys
import tempfile
from dataclasses import replace
from pathlib import Path

import pytest
from cli_double import init, result
from test_live_planning import Bench, bounded, choose_live
from test_planning_experience import Screen, drive
from textual.widgets import Static

from karusu.app import WorkspaceController
from karusu.app.controller import HUMAN
from karusu.domain import AuthorizationError, RunStatus, ValidationError
from karusu.providers import instance, residents
from karusu.providers.residents import RUN_PREFIX

pytestmark = pytest.mark.slow

LINUX_SANDBOX = os.access("/usr/bin/bwrap", os.X_OK)


@pytest.fixture
def bench(tmp_path: Path):
    made = Bench(tmp_path)
    yield made
    made.cli.kill_leftovers()


def run_live(bench: Bench, scenario) -> None:
    async def session() -> None:
        controller = await bench.open()
        try:
            await choose_live(controller)
            await scenario(controller)
        finally:
            await controller.shutdown()

    bounded(session())


def test_a_confirmation_starts_one_request_even_after_reopening(bench: Bench) -> None:
    kept = {}

    async def first(controller: WorkspaceController) -> None:
        kept["once"] = controller.confirm("Plan")
        await controller.send("Plan", kept["once"])
        with pytest.raises(ValidationError, match="confirm"):
            controller.send("Plan", kept["once"])

    async def later(controller: WorkspaceController) -> None:
        with pytest.raises(ValidationError, match="confirm"):
            controller.send("Plan", kept["once"])
        session = controller.planning_session.id
        with pytest.raises(AuthorizationError):
            await controller._dispatcher.plan(
                session, "claude-code", "Plan", actor=HUMAN, confirmation=kept["once"]
            )
        with pytest.raises(AuthorizationError, match="already started"):
            controller.store.begin_run(
                session, "claude-code", HUMAN, annotations=kept["once"].record()
            )

    run_live(bench, first)
    run_live(bench, later)
    assert len(bench.cli.runs) == 1


CHANGES = {
    "provider": {"provider": "another"},
    "payload": {"payload_sha256": "0" * 64},
    "disclosure": {"disclosure_sha256": "0" * 64},
    "model": "model",
    "cli_version": "cli_version",
    "binary_sha256": "binary_sha256",
    "config_sha256": "config_sha256",
}


@pytest.mark.parametrize("field", CHANGES)
def test_any_bound_field_that_differs_stops_the_request(bench: Bench, field: str) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        given = controller.confirm("Plan")
        change = CHANGES[field]
        if isinstance(change, str):
            identity = dict(given.identity) | {change: "different"}
            change = {"identity": tuple(sorted(identity.items()))}
        with pytest.raises(AuthorizationError):
            await controller._dispatcher.plan(
                controller.planning_session.id,
                "claude-code",
                "Plan",
                actor=HUMAN,
                confirmation=replace(given, **change),
            )

    run_live(bench, scenario)
    assert bench.cli.runs == []


@pytest.mark.parametrize("changed", ["binary", "payload"])
def test_the_launch_rechecks_what_was_confirmed(
    bench: Bench, monkeypatch: pytest.MonkeyPatch, changed: str
) -> None:
    """The executable or the bytes change after the dispatcher's check, before the start."""

    async def scenario(controller: WorkspaceController) -> None:
        adapter = controller._dispatcher._providers["claude-code"]
        confirmation = controller.confirm("Plan")
        real = controller._dispatcher._require_no_sandbox

        def then_change() -> None:
            real()
            if changed == "binary":
                monkeypatch.setattr(adapter, "_identify", lambda executable: "replaced")
            else:
                monkeypatch.setattr(
                    "karusu.providers.claude_code.adapter.build_prompt", lambda r: "other"
                )

        controller._dispatcher._require_no_sandbox = then_change
        await controller.send("Plan", confirmation)
        assert controller.store.list_runs()[-1].status is RunStatus.FAILED

    run_live(bench, scenario)
    assert bench.cli.runs == []


@pytest.mark.parametrize("hidden", ["\u200b", "\x1b[2J", "\u202e", "\xa0"])
def test_text_that_cannot_be_shown_is_refused_with_its_position(bench: Bench, hidden: str) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        with pytest.raises(ValidationError, match="character 5"):
            controller.confirm(f"Plan{hidden}this")
        with pytest.raises(ValidationError, match="character 5"):
            controller.send(f"Plan{hidden}this", None)
        assert controller.messages() == ()

    run_live(bench, scenario)
    assert bench.cli.runs == []


def test_tabs_and_line_endings_are_normalized_before_confirming(bench: Bench) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        text = "a\tb\r\nc"
        await controller.send(text, controller.confirm(text))
        assert controller.messages()[0].content == "a    b\nc"

    run_live(bench, scenario)
    assert bench.cli.runs[0]["stdin"].startswith("a    b\nc\n\n")


def test_a_rejected_reply_keeps_counts_and_says_unknown(bench: Bench) -> None:
    bench.cli.configure(stream=(init(), result(result='{"steps": ["PRIVATE"]}', usage={})))

    async def scenario(controller: WorkspaceController) -> None:
        await controller.send("Plan", controller.confirm("Plan"))
        facts = controller.store.run_facts()[controller.store.list_runs()[-1].id]
        assert facts["reason"] == "missing_key" and facts["output_units"] == "unknown"
        assert facts["reply_shape"].startswith("steps=1 risks=0")
        assert "PRIVATE" not in str(controller.store.list_events())

    run_live(bench, scenario)


def test_a_request_refused_before_it_starts_keeps_its_outcome(bench: Bench) -> None:
    async def scenario(controller: WorkspaceController) -> None:
        confirmation = controller.confirm("Plan")
        bench.cli.configure(auth="{}")
        await controller.send("Plan", confirmation)
        assert controller.store.list_runs() == ()
        assert [e.state for e in controller.timeline()] == ["message", "refused"]

    run_live(bench, scenario)

    async def reopened() -> None:
        controller = await WorkspaceController.open(bench.repository, bench.state)
        assert [e.state for e in controller.timeline()] == ["message", "refused"]
        await controller.shutdown()

    bounded(reopened())


@pytest.mark.parametrize("finished", [True, False])
def test_a_live_run_saved_without_a_confirmation(bench: Bench, finished: bool) -> None:
    """Finished: unknown and not blocking. Unfinished: blocking until verified absent."""

    async def saved() -> None:
        controller = await bench.open()
        session = controller._open_planning_session("claude-code")
        run = controller.store.begin_run(session.id, "claude-code", HUMAN)
        if finished:
            controller.store.finish_run(run.id, RunStatus.COMPLETED)
        await controller.shutdown()

    async def reopened() -> None:
        controller = await WorkspaceController.open(bench.repository, bench.state)
        entry = controller.timeline()[-1]
        assert entry.live and "cleanup" not in entry.facts  # Even with live planning off.
        assert controller.cleanup_blocked is not finished
        if not finished:
            controller.abandon_run(entry.run.id)
            assert controller.cleanup_blocked, "abandonment is not evidence"
            assert controller.verify_cleanup().lifted == 1
            assert not controller.cleanup_blocked
        await controller.shutdown()

    bounded(saved())
    bounded(reopened())


@pytest.mark.parametrize("size", [(80, 24), (150, 44)])
def test_a_saved_live_run_without_a_confirmation_is_shown_as_live(
    bench: Bench, size: tuple
) -> None:
    async def scenario(screen: Screen) -> None:
        controller = screen.controller
        session = controller._open_planning_session("claude-code")
        run = controller.store.begin_run(session.id, "claude-code", HUMAN)
        controller.store.finish_run(run.id, RunStatus.COMPLETED)
        controller._changed()
        await screen.pilot.pause(0.1)
        await screen.press("f5")
        widgets = screen.app.panes["execution"].query(Static)
        activity = "\n".join(str(w.render()) for w in widgets if w.region.area)
        assert "Live planning" in activity and "unknown" in activity.lower(), activity
        details = str(screen.app.panes["execution"].query_one("#planning-details", Static).render())
        assert "Claude Code" in details and "Model     unknown" in details  # On demand.
        assert "no model called" not in activity and "simulated ·" not in activity.lower()
        assert "Cleanup unknown" in screen.card_text(screen.cards[-1])

    drive(bench, scenario, size, live=False)


def test_text_that_only_mentions_a_sandbox_is_not_a_resident() -> None:
    marker = f"{RUN_PREFIX}mention{os.getpid()}"
    sleep = [sys.executable, "-c", "import time; time.sleep(30)"]
    path = f"{tempfile.gettempdir()}/{marker}/work"
    mention = subprocess.Popen([*sleep, f"ls {path}", marker])
    named = subprocess.Popen([*sleep, path])
    try:
        assert residents.residents(marker) == {named.pid}
    finally:
        for process in (mention, named):
            process.kill()
            process.wait(timeout=10)


INSIDE = """
import importlib.util, sys
spec = importlib.util.spec_from_file_location("found", sys.argv[1])
found = importlib.util.module_from_spec(spec)
spec.loader.exec_module(found)
print(found.LiveInstance(sys.argv[2]).acquire() if sys.argv[2:] else found.residents(MARK))
"""


def inside(*isolation: str, module: str, arguments: tuple = (), mark: str = "") -> str:
    command = ["/usr/bin/bwrap", *isolation, "/usr/bin/python3", "-I", "-B", "-c"]
    command += [INSIDE.replace("MARK", repr(mark)), module, *arguments]
    done = subprocess.run(command, capture_output=True, text=True, timeout=20, check=True)
    return done.stdout.strip()


@pytest.mark.skipif(not LINUX_SANDBOX, reason="needs bubblewrap")
def test_the_claim_covers_one_network_namespace_only(own_live_claim: str) -> None:
    held = instance.LiveInstance(own_live_claim)
    assert held.acquire()
    shared = ("--bind", "/", "/", "--dev-bind", "/dev", "/dev")
    try:
        module = instance.__file__
        arguments = (own_live_claim,)
        assert inside(*shared, module=module, arguments=arguments) == "False"
        # A documented limit, not a guarantee: another network namespace is not excluded.
        apart = inside("--unshare-net", *shared, module=module, arguments=arguments)
        assert apart == "True"
    finally:
        held.release()


@pytest.mark.skipif(not LINUX_SANDBOX, reason="needs bubblewrap")
def test_the_scan_sees_one_process_namespace_only() -> None:
    marker = f"{RUN_PREFIX}outside{os.getpid()}"
    sleep = [sys.executable, "-c", "import time; time.sleep(30)", f"/x/{marker}"]
    outside = subprocess.Popen(sleep)
    shared = ("--bind", "/", "/", "--dev-bind", "/dev", "/dev")
    try:
        module = residents.__file__
        assert str(outside.pid) in inside(*shared, module=module, mark=marker)
        apart = inside("--unshare-pid", *shared, "--proc", "/proc", module=module, mark=marker)
        assert apart == "set()"  # A documented limit: unseen is not proof outside it.
    finally:
        outside.kill()
        outside.wait(timeout=10)
