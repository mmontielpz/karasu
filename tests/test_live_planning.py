"""Live planning through the workspace, with an offline double. No vendor CLI is executed."""

import asyncio
import os
import re
import shutil
import sys
from collections.abc import Coroutine
from pathlib import Path
from typing import Any

import pytest
from cli_double import RENDERED, CliDouble, DoubleProvider, init, result
from gitrepo import make_repo
from textual.widgets import Collapsible, Static, TextArea

from karusu.app import WorkspaceController
from karusu.app.providers import describe_live
from karusu.cli import build_parser
from karusu.domain import ActorKind, RunStatus, ValidationError
from karusu.providers import relay as relay_module
from karusu.providers.claude_code import sandbox
from karusu.providers.planning import FORMAT_INSTRUCTION
from karusu.providers.process import ProcessTree
from karusu.ui.dialogs import ReviewDialog
from karusu.ui.timeline import RequestCard
from karusu.ui.workspace_app import WorkspaceApp

pytestmark = pytest.mark.slow


def bounded(coroutine: Coroutine) -> Any:
    return asyncio.run(asyncio.wait_for(coroutine, 30))


class Bench:
    def __init__(self, root: Path) -> None:
        self.repository = make_repo(root / "repository")
        self.state = root / "state"
        self.cli = CliDouble(root / "bin")
        self.signin = root / "signin"
        self.signin.mkdir(mode=0o700)

    async def open(self) -> WorkspaceController:
        adapter = DoubleProvider(
            self.cli,
            str(self.cli.path),
            repository=self.repository,
            environ={"PATH": "/usr/bin:/bin", "HOME": str(self.state.parent / "home")},
            config_directory=self.signin,
            managed_paths=(),
            term_grace=0.2,
        )
        return await WorkspaceController.open(
            self.repository, self.state, live=(adapter, describe_live(adapter))
        )


@pytest.fixture
def bench(tmp_path: Path) -> Bench:
    return Bench(tmp_path)


async def choose_live(controller: WorkspaceController) -> None:
    controller.next_planner()
    await controller._checking


def send(controller: WorkspaceController, text: str) -> asyncio.Task:
    return controller.send(text, controller.confirm(text))


def contents(controller: WorkspaceController) -> list[tuple[ActorKind, str]]:
    return [(message.author, message.content) for message in controller.messages()]


def test_the_simulation_stays_the_default_and_choosing_live_sends_nothing(bench: Bench) -> None:
    async def scenario() -> None:
        controller = await bench.open()
        try:
            await controller.refresh_environment()
            assert not controller.planner.live and bench.cli.calls == []
            claude_report = next(p for p in controller.providers if p.provider == "claude-code")
            codex_report = next(p for p in controller.providers if p.provider == "codex")
            assert "Ctrl+O" in claude_report.readiness
            assert "disabled" in codex_report.readiness
            await choose_live(controller)
            assert controller.planner.live and controller.planner_ready
            assert "subscription sign-in" in controller.planner_readiness
            assert bench.cli.runs == []
        finally:
            await controller.shutdown()

    bounded(scenario())


def test_a_live_plan_is_saved_with_its_metadata_and_recovered(bench: Bench) -> None:
    async def scenario() -> None:
        controller = await bench.open()
        await choose_live(controller)
        await send(controller, "Plan a parser")
        run = controller.store.list_runs()[-1]
        assert run.status is RunStatus.COMPLETED and run.provider == "claude-code"
        assert run.usage.output_tokens == 20
        author, saved = contents(controller)[-1]
        assert author is ActorKind.AGENT and saved.startswith(f"{RENDERED}\n\n[Claude Code")
        assert "claude-sonnet-5-5" in saved and run.id in saved
        assert controller.speaker(controller.messages()[-1]) == "Claude Code"
        assert controller.planning_outcome == "Plan received and saved."
        await controller.shutdown()

        again = await bench.open()
        try:
            assert contents(again)[-1] == (ActorKind.AGENT, saved)
            assert again.store.list_runs()[-1].usage.output_tokens == 20
            assert again.speaker(again.messages()[-1]) == "Claude Code"
            assert not again.planner.live  # Live use is chosen again, every time.
        finally:
            await again.shutdown()

        # Reading the saved plan needs neither the live planner nor another request.
        calls = len(bench.cli.calls)
        offline = await WorkspaceController.open(bench.repository, bench.state)
        try:
            await offline.refresh_environment()
            assert [planner.live for planner in offline.planners] == [False]
            assert contents(offline)[-1] == (ActorKind.AGENT, saved)
            assert len(offline.store.list_runs()) == 1 and len(bench.cli.calls) == calls
        finally:
            await offline.shutdown()

    bounded(scenario())


def test_live_planning_is_not_offered_unless_asked_for(bench: Bench) -> None:
    async def scenario() -> None:
        controller = await WorkspaceController.open(bench.repository, bench.state)
        try:
            assert [planner.live for planner in controller.planners] == [False]
            await controller.refresh_environment()
            assert "Live dispatch is disabled" in controller.providers[-1].readiness
        finally:
            await controller.shutdown()

    bounded(scenario())
    assert build_parser().parse_args([]).live_planning is False
    assert build_parser().parse_args(["--live-planning"]).live_planning is True


def test_discovery_covers_every_provider_unless_narrowed(bench: Bench) -> None:
    async def scenario() -> None:
        controller = await bench.open()
        try:
            every = await controller._dispatcher.discover()
            assert [status.provider for status in every] == ["simulated", "claude-code"]
            one = await controller._dispatcher.discover(only=("simulated",))
            assert [status.provider for status in one] == ["simulated"]
        finally:
            await controller.shutdown()

    bounded(scenario())


def test_enabling_live_planning_runs_nothing_unqualified(
    bench: Bench, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The product's own wiring, with the double standing for an unqualified CLI."""
    monkeypatch.setenv("KARUSU_CLAUDE_EXECUTABLE", str(bench.cli.path))
    monkeypatch.setenv("KARUSU_CLAUDE_CONFIG_DIR", str(bench.signin))

    async def scenario() -> None:
        controller = await WorkspaceController.open(bench.repository, bench.state, offer_live=True)
        try:
            await choose_live(controller)
            assert not controller.planner_ready and controller.planner.sign_in == ""
            assert "not the qualified" in controller.planner_readiness
        finally:
            await controller.shutdown()

    bounded(scenario())
    assert bench.cli.calls == []


@pytest.mark.parametrize(
    ("stream", "advice"),
    [
        ((init(), result(result="not a plan")), "not a JSON object"),
        ((init(tools=["Read"]),), "policy was not upheld"),
        ((init(), result(is_error=True, api_error_status=429)), "usage limit"),
    ],
)
def test_a_failed_attempt_saves_no_reply_and_says_what_to_do(
    bench: Bench, stream: tuple, advice: str
) -> None:
    bench.cli.configure(stream=stream)

    async def scenario() -> None:
        controller = await bench.open()
        try:
            await choose_live(controller)
            await send(controller, "Plan a parser")
            assert [author for author, _ in contents(controller)] == [ActorKind.HUMAN]
            assert advice in controller.planning_outcome
            assert controller.store.list_runs()[-1].status is RunStatus.FAILED
        finally:
            await controller.shutdown()

    bounded(scenario())


@pytest.mark.parametrize(("how", "status"), [("stop", RunStatus.CANCELLED), ("time", None)])
def test_cancel_and_timeout_end_the_run_and_its_processes(
    bench: Bench, how: str, status: RunStatus | None, monkeypatch: pytest.MonkeyPatch
) -> None:
    bench.cli.configure(stream=(init(),), hang=True, children=["group", "own-session"])

    async def scenario() -> None:
        controller = await bench.open()
        try:
            await choose_live(controller)
            if how == "time":
                from dataclasses import replace

                controller.planner = replace(controller.planner, timeout_seconds=1.0)
            task = send(controller, "Plan a parser")
            while len(bench.cli.children) < 2:
                await asyncio.sleep(0.01)
            assert controller.planning_busy
            if how == "stop":
                controller.stop_planning()
            await task
            expected = status or RunStatus.TIMED_OUT
            assert controller.store.list_runs()[-1].status is expected
            assert "No reply" in controller.planning_outcome
        finally:
            await controller.shutdown()

    bounded(scenario())
    bench.cli.kill_leftovers()


def test_a_planner_that_is_not_signed_in_cannot_be_used(bench: Bench) -> None:
    bench.cli.configure(auth='{"loggedIn": false}')

    async def scenario() -> None:
        controller = await bench.open()
        try:
            await choose_live(controller)
            assert not controller.planner_ready and "sign in" in controller.planner_readiness
            (status,) = await controller._dispatcher.discover(only=("claude-code",))
            assert not status.capabilities
            assert "auth login --claudeai" in controller.planner.sign_in
            with pytest.raises(ValidationError, match="not ready"):
                controller.send("Plan")
            assert controller.store.list_runs() == () and contents(controller) == []
        finally:
            await controller.shutdown()

    bounded(scenario())


# The sandbox and its relay


def test_the_sandbox_shares_no_network_and_mounts_no_repository(tmp_path: Path) -> None:
    line = sandbox.command(
        Path("/opt/x"), ["--print"], {"LANG": "C"}, config=tmp_path, work=tmp_path, relay=None
    )
    assert line[0] == "/usr/bin/bwrap" and "--unshare-all" in line and "--clearenv" in line
    assert "--share-net" not in line and "HTTPS_PROXY" not in line
    assert line[line.index("--") + 1 :] == [sandbox.BINARY, "--print"]
    relayed = sandbox.command(
        Path("/opt/x"), [], {}, config=tmp_path, work=tmp_path, relay=tmp_path
    )
    assert "HTTPS_PROXY" in relayed and "--share-net" not in relayed


@pytest.mark.parametrize(
    ("request_line", "status"),
    [
        *[(f"CONNECT {host}:443", "200") for host in sandbox.ALLOWED_HOSTS],
        ("CONNECT claude.ai:80", "403"),
        ("CONNECT example.com:443", "403"),
        ("CONNECT api.anthropic.com.example.com:443", "403"),
        ("CONNECT 127.0.0.1:22", "403"),
        ("GET http://claude.ai/", "403"),
    ],
)
def test_the_relay_reaches_only_the_three_hosts(
    tmp_path: Path, request_line: str, status: str
) -> None:
    async def scenario() -> str:
        async def echo(reader, writer) -> None:
            writer.close()

        upstream = await asyncio.start_server(echo, "127.0.0.1", 0)
        port = upstream.sockets[0].getsockname()[1]

        async def dial(host: str):
            return await asyncio.open_connection("127.0.0.1", port)

        directory = Path(os.path.realpath(tmp_path))
        relay = await sandbox.start_relay(directory, dial)
        reader, writer = await asyncio.open_unix_connection(str(directory / "relay.sock"))
        writer.write(f"{request_line} HTTP/1.1\r\n\r\n".encode())
        answer = (await reader.readline()).split()[1].decode()
        writer.close()
        relay.close()
        upstream.close()
        return answer

    assert bounded(scenario()) == status


@pytest.mark.parametrize("address", ["127.0.0.1", "10.0.0.1", "169.254.169.254", "::1"])
def test_the_relay_refuses_non_public_addresses(address: str) -> None:
    async def scenario() -> None:
        loop = asyncio.get_running_loop()

        async def resolve(*args: Any, **kwargs: Any) -> list:
            return [(None, None, None, "", (address, 443))]

        loop.getaddrinfo = resolve
        with pytest.raises(OSError, match="non-public"):
            await sandbox.dial_public("claude.ai")

    bounded(scenario())


PROBE = """
import json, os, socket, sys
seen = {"home": os.path.exists(sys.argv[1]), "config": os.environ["CLAUDE_CONFIG_DIR"],
        "proxy": os.environ.get("HTTPS_PROXY")}
try:
    open("/work/new", "w"); seen["work_writable"] = True
except OSError:
    seen["work_writable"] = False
try:
    socket.create_connection(("1.1.1.1", 443), 1); seen["network"] = True
except OSError:
    seen["network"] = False
client = socket.create_connection(("127.0.0.1", 3128), 3)
client.sendall(b"CONNECT example.com:443 HTTP/1.1\\r\\n\\r\\n")
seen["relay"] = client.recv(100).split()[1].decode()
allowed = socket.create_connection(("127.0.0.1", 3128), 3)
allowed.sendall(b"CONNECT claude.ai:443 HTTP/1.1\\r\\n\\r\\n")
seen["allowed"] = allowed.recv(100).split()[1].decode()
print(json.dumps(seen))
"""


@pytest.mark.skipif(
    sys.platform != "linux" or shutil.which("bwrap", path="/usr/bin") is None,
    reason="needs bubblewrap",
)
def test_the_real_sandbox_confines_a_probe_and_forwards_to_the_relay(tmp_path: Path) -> None:
    """Runs the system Python, never a vendor binary, as the sandboxed program."""
    base = Path(os.path.realpath(tmp_path))
    for name in ("work", "config", "relay"):
        (base / name).mkdir(mode=0o700)

    async def scenario() -> str:
        upstream = await asyncio.start_server(lambda r, w: w.close(), "127.0.0.1", 0)
        port = upstream.sockets[0].getsockname()[1]

        async def dial(host: str):  # Stands for the vendor host; nothing leaves the machine.
            return await asyncio.open_connection("127.0.0.1", port)

        relay = await sandbox.start_relay(base / "relay", dial)
        line = sandbox.command(
            Path("/usr/bin/python3").resolve(),
            [],
            {},
            config=base / "config",
            work=base / "work",
            relay=base / "relay",
        )
        # The probe replaces the CLI's arguments; the interpreter stands at the binary path.
        tree = await ProcessTree.spawn(
            [*line, "-I", "-c", PROBE, str(base)], cwd=str(base / "work"), env={}
        )
        try:
            output = await asyncio.wait_for(tree.process.stdout.read(), 15)
        finally:
            await tree.terminate()
            relay.close()
            upstream.close()
        return output.decode()

    import json

    seen = json.loads(bounded(scenario()))
    assert seen == {
        "home": False,
        "config": sandbox.CONFIG,
        "proxy": sandbox.PROXY,
        "work_writable": False,
        "network": False,
        "relay": "403",
        "allowed": "200",
    }


def test_the_in_sandbox_relay_does_only_what_it_states() -> None:
    source = Path(relay_module.__file__).read_text(encoding="utf-8")
    imports = set(re.findall(r"^(?:from|import) (\w+)", source, re.MULTILINE))
    assert imports == {"os", "socket", "sys", "threading", "contextlib"}
    assert re.findall(r"os\.(?:fork|exec\w*|spawn\w*|system|popen)", source) == [
        "os.fork",
        "os.execv",
    ]
    assert "os.execv(command[0], command)" in source
    assert 'create_server(("127.0.0.1", PORT))' in source
    assert f"http://127.0.0.1:{relay_module.PORT}" == sandbox.PROXY
    assert relay_module.SOCKET == "/run/karusu/relay.sock"


@pytest.mark.parametrize("size", [(80, 24), (150, 44)])
def test_the_confirmation_can_be_declined_or_accepted_at_any_size(
    bench: Bench, size: tuple[int, int]
) -> None:
    async def scenario() -> None:
        controller = await bench.open()
        app = WorkspaceApp(controller)
        try:
            async with app.run_test(size=size) as pilot:
                await pilot.pause()
                await app.workers.wait_for_complete()
                await pilot.press("f6")
                await pilot.pause()
                pane = app.panes["planning"]
                pane.action_planner()
                await controller._checking
                await pilot.pause()
                pane.query_one("#message", TextArea).text = "Plan a parser. " * 100
                pane.action_send()
                await pilot.pause()
                buttons = [app.screen.query_one(name) for name in ("#cancel", "#confirm")]
                assert app.screen.focused is buttons[0]
                for button in buttons:
                    assert button.region.height > 0
                    assert app.screen.region.contains_region(button.region)
                assert await pilot.click("#cancel")
                await pilot.pause()
                assert bench.cli.runs == []
        finally:
            await controller.shutdown()

    bounded(scenario())


def test_the_pane_confirms_each_live_request_and_shows_the_saved_plan(bench: Bench) -> None:
    async def scenario() -> None:
        controller = await bench.open()
        app = WorkspaceApp(controller)
        try:
            async with app.run_test(size=(150, 44)) as pilot:
                await pilot.pause()
                await app.workers.wait_for_complete()
                pane = app.panes["planning"]
                pane.action_planner()
                await controller._checking
                await pilot.pause()
                status = str(pane.query_one("#planning-status", Static).render())
                assert "Claude Code ready" in status
                assert "LIVE PLANNING" in str(app.screen_stack[0].query_one("#header").render())
                box = pane.query_one("#message", TextArea)
                box.text = "Plan a parser"
                pane.action_send()
                await pilot.pause()
                assert isinstance(app.screen, ReviewDialog) and bench.cli.runs == []
                shown = "\n".join([app.screen.summary, app.screen.text, app.screen.details])
                for stated in (
                    "Plan a parser",
                    FORMAT_INSTRUCTION,
                    "Claude Code's own subscription sign-in",
                    "added by Claude Code itself: its own instructions and context",
                    "repository is not mounted in the sandbox",
                    "no file, record or earlier message",
                    "No usage or cost cap is guaranteed",
                ):
                    assert stated in shown
                assert "Only the text" not in shown
                await pilot.press("escape")
                await pilot.pause()
                assert bench.cli.runs == [] and controller.messages() == ()
                pane.action_send()
                await pilot.pause()
                from test_planning_experience import Screen  # It imports this module.

                await Screen(app, pilot, controller).review_and_send()
                await controller._planning_task
                await pilot.pause()
                assert len(bench.cli.runs) == 1
                # Exactly what the confirmation says KARUSU sends, and nothing more of its own.
                assert bench.cli.runs[0]["stdin"] == f"Plan a parser\n\n{FORMAT_INSTRUCTION}"
                status = str(pane.query_one("#planning-status", Static).render())
                assert controller.planning_outcome == "Plan received and saved."
                assert "saved" not in status  # The card alone reports the outcome.
                (card,) = pane.query(RequestCard)
                head = str(card.query_one(".card-head", Static).render())
                assert "Claude Code · Completed" in head
                titles = [c.title for c in card.query(Collapsible)]
                assert titles == ["Steps (1)", "Risks (1)", "Details"]
        finally:
            await controller.shutdown()

    bounded(scenario())
