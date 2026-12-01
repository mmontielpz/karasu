"""Negative controls for cleanup truth, using real surviving sandbox processes.

Whenever the product looks for a run's processes, this makes sure a real process is there:
a separate bubblewrap sandbox that mounts the run's directory. If the product kills it, the
next look finds another. The interruption is delivered from inside that look. Whatever
happens afterwards, nothing may say the cleanup was confirmed and live requests stay blocked.
"""

import asyncio
import os
import shutil
import signal
import subprocess
import sys
import tempfile
import time
from collections.abc import Callable
from dataclasses import replace
from pathlib import Path

import pytest
from cli_double import CliDouble
from test_live_planning import Bench, bounded, choose_live, send

from karusu.providers import CleanupLedger
from karusu.providers.claude_code import adapter as module
from karusu.providers.instance import LiveInstance
from karusu.providers.process import ProcessTree

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(
        sys.platform != "linux" or shutil.which("bwrap", path="/usr/bin") is None,
        reason="needs bubblewrap",
    ),
]


class Survivor:
    """Keeps a real sandbox alive under a marker, and knows whether it is."""

    def __init__(self) -> None:
        self.held: list[subprocess.Popen] = []

    def ensure(self, marker: str) -> None:
        directory = Path(tempfile.gettempdir()) / marker
        if not directory.is_dir() or any(self._holds(p, marker) for p in self.held):
            return
        process = subprocess.Popen(
            [
                *("/usr/bin/bwrap", "--die-with-parent", "--ro-bind", "/usr", "/usr"),
                *("--symlink", "usr/lib64", "/lib64", "--symlink", "usr/lib", "/lib"),
                *("--ro-bind", str(directory), "/kept", "--", "/usr/bin/sleep", "30"),
            ]
        )
        self.held.append(process)
        for _ in range(200):
            if self._holds(process, marker):
                return
            time.sleep(0.005)
        raise AssertionError("the control could not start its surviving sandbox")

    @staticmethod
    def _holds(process: subprocess.Popen, marker: str) -> bool:
        if process.poll() is not None:
            return False
        children = Path(f"/proc/{process.pid}/task/{process.pid}/children")
        try:
            pids = [process.pid, *map(int, children.read_text().split())]
        except OSError:
            return False
        for pid in pids:
            try:
                if marker.encode() in Path(f"/proc/{pid}/mountinfo").read_bytes():
                    return True
            except OSError:
                continue
        return False

    def stop(self) -> None:
        for process in self.held:
            process.send_signal(signal.SIGKILL)
            process.wait()


@pytest.fixture
def survivor():
    held = Survivor()
    yield held
    held.stop()


@pytest.fixture
def bench(tmp_path: Path):
    made = Bench(tmp_path)
    yield made
    made.cli.kill_leftovers()


def on_look(
    monkeypatch: pytest.MonkeyPatch,
    survivor: Survivor,
    prefix: str,
    action: Callable[[], None] = lambda: None,
    *,
    nth: int = 1,
) -> list[str]:
    """Act inside the first look at the `nth` directory with this prefix."""
    real = module.residents
    seen: list[str] = []
    acted: list[bool] = []

    def looking(marker: str):
        if marker.startswith(prefix):
            if marker not in seen:
                seen.append(marker)
            if len(seen) >= nth and marker == seen[nth - 1]:
                survivor.ensure(marker)
                if not acted:
                    acted.append(True)
                    action()
        return real(marker)

    monkeypatch.setattr(module, "residents", looking)
    return seen


async def settle(task: asyncio.Task) -> None:
    await asyncio.wait({task}, timeout=20)
    if task.done() and not task.cancelled():
        task.exception()


async def assert_blocked_after_restart(bench: Bench, *, run: bool = True) -> None:
    again = await bench.open()
    try:
        if run:
            latest = again.store.list_runs()[-1]
            facts = again.store.run_facts()[latest.id]
            assert facts.get("cleanup") != "confirmed", facts
        assert again.cleanup_blocked, "a live request would be allowed"
    finally:
        await again.shutdown()


INTERRUPTIONS = (
    "nothing",
    "escape",
    "timeout",
    "revocation",
    "quit",
    "cancel_once",
    "cancel_repeatedly",
    "teardown",
    "scan_error",
)


@pytest.mark.parametrize("interruption", INTERRUPTIONS)
def test_interrupting_the_check_never_confirms_cleanup(
    bench: Bench, survivor: Survivor, monkeypatch: pytest.MonkeyPatch, interruption: str
) -> None:
    async def scenario() -> None:
        controller = await bench.open()
        await choose_live(controller)
        if interruption == "timeout":
            short = replace(controller.planner, timeout_seconds=1.2)
            controller.planners = (controller.planners[0], short)
            controller.planner = short
            monkeypatch.setattr(module.confirm_gone, "__defaults__", (2.0,))
        loop = asyncio.get_running_loop()
        held: dict = {}

        def hammer() -> None:
            if not held["task"].done():
                held["task"].cancel()
                loop.call_soon(hammer)

        def act() -> None:
            task = held["task"]
            if interruption == "escape":
                controller.stop_planning()
            elif interruption == "revocation":
                controller.store.close_session(controller.planning_session.id)
            elif interruption == "quit":
                held["quit"] = loop.create_task(controller.shutdown())
            elif interruption == "cancel_once":
                task.cancel()
            elif interruption == "cancel_repeatedly":
                hammer()
            elif interruption == "teardown":
                for other in asyncio.all_tasks():
                    if other is not held["main"]:
                        other.cancel()
            elif interruption == "scan_error":
                raise PermissionError("a process could not be read")

        looked = on_look(monkeypatch, survivor, "karusu-run-", act)
        held["main"] = asyncio.current_task()
        held["task"] = send(controller, "Plan")
        await settle(held["task"])
        if "quit" in held:
            await settle(held["quit"])
        assert looked, "the product looked for the run's processes"
        await controller.shutdown()
        await assert_blocked_after_restart(bench)

    bounded(scenario())


@pytest.mark.parametrize("probe", [4, 5, 6, 7, 8, 9])  # Before a run, and inside it.
def test_an_unconfirmed_probe_blocks(
    bench: Bench, survivor: Survivor, monkeypatch: pytest.MonkeyPatch, probe: int
) -> None:
    async def scenario() -> None:
        controller = await bench.open()
        await choose_live(controller)  # Probes 1 to 3.
        looked = on_look(monkeypatch, survivor, "karusu-probe-", nth=probe - 3)
        await settle(send(controller, "Plan"))
        assert len(looked) >= probe - 3
        assert controller.cleanup_blocked
        assert "cleanup not confirmed" in controller.planning_outcome.lower()
        runs = bool(controller.store.list_runs())
        await controller.shutdown()
        await assert_blocked_after_restart(bench, run=runs)

    bounded(scenario())


@pytest.mark.parametrize("probe", [1, 2, 3])
def test_an_unconfirmed_readiness_check_blocks(
    bench: Bench, survivor: Survivor, monkeypatch: pytest.MonkeyPatch, probe: int
) -> None:
    async def scenario() -> None:
        controller = await bench.open()
        on_look(monkeypatch, survivor, "karusu-probe-", nth=probe)
        await choose_live(controller)
        assert controller.cleanup_blocked and not controller.planner_ready
        assert "cleanup" in controller.planner_readiness
        await controller.shutdown()
        await assert_blocked_after_restart(bench, run=False)

    bounded(scenario())


def test_cancelling_repeatedly_from_the_stop_decision_never_confirms(
    bench: Bench, survivor: Survivor, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cancellation at every await from the start of termination to the record."""

    async def scenario() -> None:
        controller = await bench.open()
        await choose_live(controller)
        loop = asyncio.get_running_loop()
        real = ProcessTree.terminate
        held: dict = {}

        def hammer() -> None:
            if not held["task"].done():
                held["task"].cancel()
                for other in asyncio.all_tasks():
                    if other is not held["main"]:
                        other.cancel()
                loop.call_soon(hammer)

        async def terminate(tree: ProcessTree) -> None:
            if bench.cli.runs and "started" not in held:
                held["started"] = True
                loop.call_soon(hammer)
            await real(tree)

        monkeypatch.setattr(ProcessTree, "terminate", terminate)
        on_look(monkeypatch, survivor, "karusu-run-")
        held["main"] = asyncio.current_task()
        held["task"] = send(controller, "Plan")
        await settle(held["task"])
        assert "started" in held
        await controller.shutdown()
        await assert_blocked_after_restart(bench)

    bounded(scenario())


def test_abandoning_after_restart_does_not_unblock(
    bench: Bench, survivor: Survivor, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        controller = await bench.open()
        await choose_live(controller)
        on_look(monkeypatch, survivor, "karusu-run-")
        await settle(send(controller, "Plan"))
        await controller.shutdown()
        again = await bench.open()
        stale = again.unfinished_planning_run()
        assert stale is not None
        again.abandon_run(stale.id)
        assert again.cleanup_blocked, "abandonment lifted the block"
        await again.shutdown()
        await assert_blocked_after_restart(bench, run=False)

    bounded(scenario())


def _kill_orphans(program: str) -> None:
    """The double the killed host left running: this test's own process, found by its path."""
    for entry in Path("/proc").glob("[0-9]*"):
        try:
            if program.encode() in (entry / "cmdline").read_bytes():
                os.kill(int(entry.name), signal.SIGKILL)
        except OSError:
            continue


HOST = """
import asyncio, os, sys
from pathlib import Path
from karusu.providers import instance
instance.DEFAULT_NAME = f"karusu-test-host-{os.getpid()}"
from cli_double import init
from test_live_planning import Bench, choose_live, send

async def main():
    bench = Bench(Path(sys.argv[1]))
    bench.cli.configure(stream=(init(),), hang=True)
    controller = await bench.open()
    await choose_live(controller)
    send(controller, "Plan")
    while not bench.cli.runs:
        await asyncio.sleep(0.01)
    print("running", flush=True)
    await asyncio.sleep(30)

asyncio.run(main())
"""


def test_a_killed_host_leaves_live_requests_blocked(tmp_path: Path) -> None:
    environment = os.environ | {"PYTHONPATH": os.pathsep.join(sys.path)}
    host = subprocess.Popen(
        [sys.executable, "-c", HOST, str(tmp_path)],
        stdout=subprocess.PIPE,
        text=True,
        env=environment,
    )
    bench = Bench.__new__(Bench)
    bench.repository, bench.state = tmp_path / "repository", tmp_path / "state"
    bench.signin = tmp_path / "signin"
    try:
        assert host.stdout.readline().strip() == "running"
    finally:
        host.kill()
        host.wait(timeout=10)
        host.stdout.close()
    bench.cli = CliDouble(tmp_path / "bin")
    try:
        bounded(assert_blocked_after_restart(bench))
    finally:
        bench.cli.kill_leftovers()
        _kill_orphans(str(bench.cli.path))


def test_only_verified_absence_lifts_the_block(
    bench: Bench, survivor: Survivor, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def scenario() -> None:
        controller = await bench.open()
        await choose_live(controller)
        on_look(monkeypatch, survivor, "karusu-run-")
        await settle(send(controller, "Plan"))
        run = controller.store.list_runs()[-1]
        marker = tempfile.mkdtemp(prefix="karusu-run-")
        survivor.ensure(Path(marker).name)  # A process that is still there.
        found = controller.verify_cleanup()
        assert found.found and found.remaining and controller.cleanup_blocked
        survivor.stop()
        monkeypatch.undo()

        def unreadable() -> set[int]:
            raise PermissionError

        real, controller._dispatcher._scan = controller._dispatcher._scan, unreadable
        assert controller.verify_cleanup().unknown and controller.cleanup_blocked
        controller._dispatcher._scan = real
        assert controller.verify_cleanup().lifted == 1 and not controller.cleanup_blocked
        facts = controller.store.run_facts()[run.id]
        assert (facts["cleanup"], facts["absence"]) == ("unconfirmed", "verified")
        os.rmdir(marker)
        await controller.shutdown()

    bounded(scenario())


def test_a_restart_alone_proves_nothing(bench: Bench, monkeypatch: pytest.MonkeyPatch) -> None:
    async def scenario() -> None:
        controller = await bench.open()
        await choose_live(controller)
        controller.store.record_unconfirmed_probe("claude-code", "karusu-probe-x", "earlier")
        controller._dispatcher._scan = lambda: {1}  # Still consulted after a restart.
        assert controller.verify_cleanup().found and controller.cleanup_blocked
        controller._dispatcher._scan = lambda: set()
        with monkeypatch.context() as patched:
            patched.setattr("karusu.dispatch.boot_id", lambda: "")  # Boot unidentified.
            assert controller.verify_cleanup().unknown and controller.cleanup_blocked
        assert controller.verify_cleanup().lifted == 1 and not controller.cleanup_blocked
        recorded = [e.attributes for e in controller.store.list_events()]
        assert any(a.get("absence_method") == "scan_after_restart" for a in recorded)
        await controller.shutdown()

    bounded(scenario())


def test_a_sandbox_nobody_recorded_prevents_a_live_request(
    bench: Bench, survivor: Survivor
) -> None:
    orphan = tempfile.mkdtemp(prefix="karusu-run-")

    async def scenario() -> None:
        controller = await bench.open()
        await choose_live(controller)
        survivor.ensure(Path(orphan).name)
        await settle(send(controller, "Plan"))
        assert bench.cli.runs == [] and controller.store.list_runs() == ()
        await controller.shutdown()

    try:
        bounded(scenario())
    finally:
        survivor.stop()
        os.rmdir(orphan)


def test_only_one_instance_may_use_a_live_provider(bench: Bench, own_live_claim: str) -> None:
    """The kernel refuses a second holder, and releases the claim when the holder is killed."""
    hold = (
        "import sys, time; from karusu.providers.instance import LiveInstance as L; "
        "claim = L(sys.argv[1]); print(claim.acquire(), flush=True); time.sleep(30)"
    )
    environment = os.environ | {"PYTHONPATH": os.pathsep.join(sys.path)}
    other = subprocess.Popen(
        [sys.executable, "-c", hold, own_live_claim],
        stdout=subprocess.PIPE,
        text=True,
        env=environment,
    )

    async def refused() -> None:
        controller = await bench.open()
        await choose_live(controller)
        assert not controller.planner_ready
        assert "another KARUSU" in controller.planner_readiness
        assert bench.cli.calls == []  # Not even a readiness check ran.
        await controller.shutdown()

    async def allowed() -> None:
        controller = await bench.open()
        await choose_live(controller)
        assert controller.planner_ready
        assert not LiveInstance(own_live_claim).acquire(), "held until closing"
        await controller.shutdown()
        later = LiveInstance(own_live_claim)
        assert later.acquire()
        later.release()

    try:
        assert other.stdout.readline().strip() == "True"
        bounded(refused())
    finally:
        other.kill()
        other.wait(timeout=10)
        other.stdout.close()
    bounded(allowed())


def test_a_probe_cancelled_while_starting_is_still_looked_for(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """Cancellation during spawn must not skip the independent check (R4 review, M-2)."""

    async def cancelled(*args: object, **kwargs: object) -> None:
        raise asyncio.CancelledError

    async def scenario() -> None:
        controller = await bench.open()
        try:
            adapter = controller._dispatcher._providers["claude-code"]
            monkeypatch.setattr(ProcessTree, "spawn", cancelled)
            ledger = CleanupLedger()
            with pytest.raises(asyncio.CancelledError):
                await adapter._probe(bench.cli.path.resolve(), "--version", ledger=ledger)
            assert ledger.clean, "an empty sandbox was left unproved"
        finally:
            await controller.shutdown()

    bounded(scenario())


def test_quitting_waits_for_an_earlier_readiness_check_too(
    bench: Bench, survivor: Survivor, monkeypatch: pytest.MonkeyPatch
) -> None:
    """A superseded check must still record its cleanup before the store closes (M-1)."""

    async def scenario() -> None:
        controller = await bench.open()
        looked = on_look(monkeypatch, survivor, "karusu-probe-")
        bench.cli.configure(probe_hang=True)
        controller.next_planner()  # Live: the first check starts.
        earlier = controller._checking
        while not bench.cli.calls:  # Its first probe is running.
            await asyncio.sleep(0.01)
        controller.next_planner()  # Simulated.
        controller.next_planner()  # Live again, while the first check may still run.
        await controller.shutdown()
        assert earlier.done() and looked
        await assert_blocked_after_restart(bench, run=False)

    bounded(scenario())
