"""Host process lifecycle in the real sandbox, checked independently of the implementation.

The provider program is a synthetic script run by the system Python inside the real
bubblewrap sandbox with the real relay; no vendor program and no network are involved.
Set KARUSU_LIFECYCLE_REPEATS to repeat every ending; KARUSU_LIFECYCLE_REPORT appends one
JSON line per run.
"""

import asyncio
import json
import os
import shutil
import sys
from collections.abc import Coroutine
from pathlib import Path
from typing import Any

import pytest
from cli_double import PLAN, SUBSCRIPTION, init, result, synthetic_help
from gitrepo import make_repo

from karusu.app import WorkspaceController
from karusu.app.providers import describe_live
from karusu.domain import ErrorCode, RunStatus
from karusu.providers import ProviderError
from karusu.providers.claude_code import ClaudeCodeProvider

pytestmark = [
    pytest.mark.slow,
    pytest.mark.skipif(
        sys.platform != "linux" or shutil.which("bwrap", path="/usr/bin") is None,
        reason="needs bubblewrap",
    ),
]
REPEATS = int(os.environ.get("KARUSU_LIFECYCLE_REPEATS", "1"))
REPORT = os.environ.get("KARUSU_LIFECYCLE_REPORT")
ENDINGS = {
    "success": RunStatus.COMPLETED,
    "invalid": RunStatus.FAILED,
    "error": RunStatus.FAILED,
    "crash": RunStatus.FAILED,
    "continuation": RunStatus.FAILED,
    "cancel": RunStatus.CANCELLED,
    "timeout": RunStatus.TIMED_OUT,
    "quit": RunStatus.CANCELLED,
}
STAND_IN = """#!/usr/bin/python3
import os, subprocess, sys, time
args = sys.argv[1:]
if args == ["--version"]:
    print("2.1.333 (Claude Code)"); sys.exit()
if args == ["--help"]:
    print(HELP); sys.exit()
if args[:2] == ["auth", "status"]:
    print(AUTH); sys.exit()
sys.stdin.read()
sleep = [sys.executable, "-c", "import time; time.sleep(60)"]
subprocess.Popen(sleep)
subprocess.Popen(sleep, start_new_session=True)
orphan = "import subprocess, sys; subprocess.Popen(sys.argv[1:])"
subprocess.run([sys.executable, "-c", orphan, *sleep])
if os.fork() == 0:  # A detached grandchild that ignores termination.
    os.setsid()
    import signal
    signal.signal(signal.SIGTERM, signal.SIG_IGN)
    time.sleep(60)
    os._exit(0)
for line in STREAM:
    print(line, flush=True)
if HANG:
    time.sleep(60)
os._exit(CODE)
"""


def scenario_of(ending: str) -> tuple[list, bool, int]:
    streams = {
        "success": [init(), result()],
        "invalid": [init(), result(result="no plan")],
        "error": [init(), result(is_error=True)],
        "crash": [init()],
        "continuation": [init(), {"type": "user", "isSynthetic": True}],
    }
    hang = ending in ("continuation", "cancel", "timeout", "quit")
    return streams.get(ending, [init()]), hang, 1 if ending == "crash" else 0


class Confined(ClaudeCodeProvider):
    """The product's sandbox, relay and cleanup; only the binary pin accepts the stand-in."""

    def __init__(self, program: Path, **options: Any) -> None:
        self._program = program.resolve()
        super().__init__(str(program), enabled=True, managed_paths=(), **options)

    def _identify(self, executable: Path) -> str:
        if executable != self._program:
            raise ProviderError(ErrorCode.UNSUPPORTED_CAPABILITY, "not this test's stand-in")
        return "stand-in"


def processes_mounting(marker: str) -> set[int]:
    """This test's own look at the host: who has the run's sign-in directory mounted."""
    found = set()
    for entry in Path("/proc").glob("[0-9]*"):
        try:
            if marker.encode() in (entry / "mountinfo").read_bytes():
                found.add(int(entry.name))
        except OSError:
            continue
    return found


def bounded(coroutine: Coroutine) -> Any:
    return asyncio.run(asyncio.wait_for(coroutine, 60))


@pytest.mark.parametrize("repeat", range(REPEATS))
@pytest.mark.parametrize("ending", ENDINGS)
def test_no_process_remains_when_an_ending_is_recorded(
    tmp_path: Path, ending: str, repeat: int
) -> None:
    base = Path(os.path.realpath(tmp_path))
    repository = make_repo(base / "repository")
    sign_in = base / "signin"
    sign_in.mkdir(mode=0o700)
    stream, hang, code = scenario_of(ending)
    program = base / "stand-in"
    values = {
        "HELP": synthetic_help(),
        "AUTH": json.dumps(SUBSCRIPTION),
        "STREAM": [json.dumps(line) for line in stream],
        "HANG": hang,
        "CODE": code,
    }
    header = "".join(f"{name} = {value!r}\n" for name, value in values.items())
    program.write_text(STAND_IN.replace("args = ", header + "args = ", 1), encoding="utf-8")
    program.chmod(0o755)
    marker = f"/{tmp_path.name}/signin"
    at_record: list[set[int]] = []
    seen_running = 0

    async def scenario() -> tuple[RunStatus, dict]:
        nonlocal seen_running
        adapter = Confined(
            program,
            repository=repository,
            environ={"PATH": "/usr/bin:/bin"},
            config_directory=sign_in,
        )
        planner = describe_live(adapter)
        if ending == "timeout":
            from dataclasses import replace

            planner = replace(planner, timeout_seconds=1.5)
        controller = await WorkspaceController.open(
            repository, base / "state", live=(adapter, planner)
        )
        finish = controller.store.finish_run

        def watched(*args: Any, **kwargs: Any) -> Any:
            at_record.append(processes_mounting(marker))
            return finish(*args, **kwargs)

        controller.store.finish_run = watched
        controller.next_planner()
        await controller._checking
        assert controller.planner_ready, controller.planner_readiness
        text = "Synthetic lifecycle request"
        task = controller.send(text, controller.confirm(text))
        if hang and ending != "continuation":
            for _ in range(300):
                seen_running = max(seen_running, len(processes_mounting(marker)))
                if seen_running >= 7:  # Sandbox, program, relay and its descendants.
                    break
                await asyncio.sleep(0.01)
        if ending == "cancel":
            controller.stop_planning()
        if ending == "quit":
            store_directory = controller.directory
            await controller.shutdown()
            from karusu.storage import WorkspaceStore

            with WorkspaceStore.open(store_directory / "workspace.db") as store:
                run = store.list_runs()[-1]
                return run.status, store.run_facts()[run.id]
        await task
        run = controller.store.list_runs()[-1]
        facts = controller.store.run_facts()[run.id]
        await controller.shutdown()
        return run.status, facts

    status, facts = bounded(scenario())
    assert status is ENDINGS[ending], facts
    assert at_record == [set()], "processes of the run remained when it was recorded"
    assert processes_mounting(marker) == set()
    assert facts["cleanup"] == "confirmed" and facts["cleanup_ms"] <= 3000
    if hang and ending != "continuation":
        assert seen_running >= 7, "the independent check saw the running sandbox"
    if REPORT:
        line = {"ending": ending, "repeat": repeat, "status": status.value} | {
            key: facts.get(key) for key in ("reason", "cleanup", "cleanup_ms", "duration_ms")
        }
        with open(REPORT, "a", encoding="utf-8") as report:
            report.write(json.dumps(line | {"seen_running": seen_running}) + "\n")


def test_the_independent_check_is_not_vacuous(tmp_path: Path) -> None:
    """A process that does mount the marker is found while it lives."""
    base = Path(os.path.realpath(tmp_path))
    (base / "signin").mkdir()
    marker = f"/{tmp_path.name}/signin"

    async def scenario() -> tuple[int, int]:
        from karusu.providers.process import ProcessTree

        tree = await ProcessTree.spawn(
            [
                *("/usr/bin/bwrap", "--unshare-all", "--die-with-parent"),
                *("--ro-bind", "/usr", "/usr", "--symlink", "usr/lib64", "/lib64"),
                *("--symlink", "usr/bin", "/bin", "--symlink", "usr/lib", "/lib"),
                *("--ro-bind", str(base / "signin"), "/kept", "--", "/usr/bin/sleep", "30"),
            ],
            cwd="/",
            env={},
        )
        for _ in range(200):
            alive = len(processes_mounting(marker))
            if alive >= 2:
                break
            await asyncio.sleep(0.01)
        await tree.terminate()
        await asyncio.sleep(0.2)
        return alive, len(processes_mounting(marker))

    assert PLAN and (found := bounded(scenario()))[0] >= 1 and found[1] == 0
