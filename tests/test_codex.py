"""The Codex CLI adapter against a synthetic local double. No vendor CLI is ever executed."""

import asyncio
import hashlib
import json
import os
import sys
from collections.abc import Coroutine, Mapping
from pathlib import Path
from typing import Any

import pytest
from conftest import HUMAN, planning_session

from karusu.dispatch import Confirmation, Dispatcher
from karusu.domain import (
    ErrorCode,
    Permission,
    RunStatus,
    SessionKind,
    Usage,
)
from karusu.providers import (
    AuthState,
    Availability,
    Capability,
    CleanupLedger,
    ProviderError,
    RunRequest,
    sandbox,
)
from karusu.providers.codex import CodexProvider, build_arguments, child_environment
from karusu.providers.codex import adapter as adapter_module
from karusu.providers.codex.stream import MODEL, VERSION, StreamParser, StreamStop
from karusu.providers.contract import ProviderOutcome
from karusu.storage import WorkspaceStore

PLAN = json.dumps({"summary": "Small plan", "steps": ["Inspect scope"], "risks": ["None noted"]})
HOSTILE_ENVIRONMENT = {
    "PATH": "/usr/bin:/bin",
    "HOME": "/home/synthetic",
    "LANG": "C.UTF-8",
    "OPENAI_API_KEY": "synthetic",
    "CODEX_API_KEY": "synthetic",
    "OPENAI_BASE_URL": "http://synthetic.invalid",
    "HTTPS_PROXY": "http://synthetic.invalid",
    "GH_TOKEN": "synthetic",
    "LD_PRELOAD_SYNTHETIC": "1",
}


@pytest.fixture(autouse=True)
def only_doubles_may_be_executed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Fail any test that would start a program from outside its temporary directory."""
    original = asyncio.create_subprocess_exec

    async def guarded(program: str, *args: str, **kwargs: Any) -> Any:
        assert Path(program).is_relative_to(tmp_path), f"refusing to execute {program}"
        return await original(program, *args, **kwargs)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", guarded)


def _run(coro: Coroutine[Any, Any, Any]) -> Any:
    return asyncio.run(coro)


def _dedicated(directory: Path) -> Path:
    path = directory / "codex-home"
    path.mkdir(mode=0o700, exist_ok=True)
    return path


def _write_double(
    directory: Path,
    *,
    version: str = f"codex-cli {VERSION}",
    help_text: str | None = None,
    login_text: str = "Logged in using ChatGPT",
    events: list[dict[str, Any]] | None = None,
    sleep_seconds: float = 0.0,
    exit_code: int = 0,
) -> Path:
    if help_text is None:
        help_text = " ".join(adapter_module.REQUIRED_FLAGS) + " [possible values: read-only]"
    if events is None:
        events = [
            {"type": "thread.started", "thread_id": "thr_001", "model": "gpt-5-codex"},
            {"type": "turn.started"},
            {"type": "item.completed", "item": {"type": "agent_message", "text": PLAN}},
            {
                "type": "turn.completed",
                "usage": {
                    "input_tokens": 120,
                    "cached_input_tokens": 40,
                    "cache_creation_input_tokens": 10,
                    "output_tokens": 35,
                    "reasoning_tokens": 12,
                },
            },
        ]
    script = directory / "codex"
    payload = json.dumps(
        {
            "version": version,
            "help": help_text,
            "login": login_text,
            "events": events,
            "sleep": sleep_seconds,
            "exit_code": exit_code,
        }
    )
    script.write_text(
        f"#!{sys.executable}\n"
        "import json, sys, time\n"
        f"CFG = json.loads({payload!r})\n"
        "args = sys.argv[1:]\n"
        "if args == ['--version']:\n"
        "    print(CFG['version'])\n"
        "elif args == ['exec', '--help']:\n"
        "    print(CFG['help'])\n"
        "elif args == ['login', 'status']:\n"
        "    print(CFG['login'])\n"
        "elif args and args[0] == 'exec':\n"
        "    sys.stdin.read()\n"
        "    if CFG['sleep']:\n"
        "        time.sleep(CFG['sleep'])\n"
        "    for ev in CFG['events']:\n"
        "        print(json.dumps(ev), flush=True)\n"
        "    sys.exit(CFG['exit_code'])\n",
        encoding="utf-8",
    )
    script.chmod(0o755)
    return script


class DoubleCodexProvider(CodexProvider):
    """Bypasses only bwrap invocation so the synthetic local script runs directly in unit tests."""

    def _command(
        self,
        executable: Path,
        arguments: list[str],
        environment: Mapping[str, str],
        *,
        config: Path,
        work: Path,
        relay: Path | None,
    ) -> list[str]:
        return [str(executable), *arguments]


def _qualified(monkeypatch: pytest.MonkeyPatch, executable: Path) -> str:
    digest = hashlib.sha256(executable.read_bytes()).hexdigest()
    monkeypatch.setattr(adapter_module, "QUALIFIED_BINARIES", frozenset({digest}))
    return digest


# Admission, default-disabled gate, hygiene, and sandbox construction


def test_disabled_by_default_and_unqualified_binary_refused(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    exe = _write_double(tmp_path / "bin" if (tmp_path / "bin").mkdir() or True else tmp_path)
    config = _dedicated(tmp_path)

    disabled = CodexProvider(
        str(exe), repository=repo, environ=HOSTILE_ENVIRONMENT, config_directory=config
    )
    status = _run(disabled.status())
    assert status.availability is Availability.UNAVAILABLE
    assert "disabled" in status.detail

    # Even when enabled, production QUALIFIED_BINARIES is empty and fails closed.
    assert not adapter_module.QUALIFIED_BINARIES
    unqualified = CodexProvider(
        str(exe),
        enabled=True,
        repository=repo,
        environ=HOSTILE_ENVIRONMENT,
        config_directory=config,
    )
    status = _run(unqualified.status())
    assert status.availability is Availability.UNAVAILABLE
    assert "qualified" in status.detail


def test_production_sandbox_command_and_environment_isolation(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    work = tmp_path / "work"
    work.mkdir()
    config = _dedicated(tmp_path)
    exe = tmp_path / "codex"
    exe.write_text("#!/bin/sh\n")
    exe.chmod(0o755)

    env = child_environment(HOSTILE_ENVIRONMENT)
    assert "OPENAI_API_KEY" not in env
    assert "CODEX_API_KEY" not in env
    assert "OPENAI_BASE_URL" not in env
    assert "HTTPS_PROXY" not in env
    assert "GH_TOKEN" not in env
    assert env["CODEX_DISABLE_TELEMETRY"] == "1"

    adapter = CodexProvider(str(exe), enabled=True, repository=repo, config_directory=config)
    argv = adapter._command(exe, build_arguments(), env, config=config, work=work, relay=tmp_path)
    assert "--unshare-all" in argv and "--clearenv" in argv and "--share-net" not in argv
    assert str(repo) not in argv
    assert "CODEX_HOME" in argv and sandbox.CONFIG in argv
    assert "HTTPS_PROXY" in argv and sandbox.PROXY in argv
    assert "-s" in argv and "read-only" in argv and "--ephemeral" in argv
    assert "--ignore-user-config" in argv and "--ignore-rules" in argv
    for feature in adapter_module.DISABLED_FEATURES:
        assert feature in argv


def test_relay_allows_only_codex_hosts(tmp_path: Path) -> None:
    async def dial(host: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        return asyncio.StreamReader(), None  # type: ignore[return-value]

    async def check() -> tuple[bytes, bytes]:
        server = await sandbox.start_relay(tmp_path, adapter_module.ALLOWED_HOSTS, dial=dial)
        try:
            r1, w1 = await asyncio.open_unix_connection(str(tmp_path / "relay.sock"))
            w1.write(b"CONNECT evil.example:443 HTTP/1.1\r\n\r\n")
            await w1.drain()
            denied = await r1.read(64)
            w1.close()

            r2, w2 = await asyncio.open_unix_connection(str(tmp_path / "relay.sock"))
            w2.write(b"CONNECT api.openai.com:443 HTTP/1.1\r\n\r\n")
            await w2.drain()
            allowed = await r2.read(64)
            w2.close()
            return denied, allowed
        finally:
            server.close()

    denied, allowed = _run(check())
    assert b"403 Forbidden" in denied
    assert b"200 Connection Established" in allowed


def test_refuses_repo_executable_and_bad_config_dir(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    in_repo_exe = _write_double(repo)
    _qualified(monkeypatch, in_repo_exe)
    config = _dedicated(tmp_path)

    bad_exe = DoubleCodexProvider(
        str(in_repo_exe),
        enabled=True,
        repository=repo,
        environ=HOSTILE_ENVIRONMENT,
        config_directory=config,
    )
    assert "repository" in _run(bad_exe.status()).detail

    out_dir = tmp_path / "bin"
    out_dir.mkdir()
    exe = _write_double(out_dir)
    _qualified(monkeypatch, exe)

    world_readable = tmp_path / "bad-mode"
    world_readable.mkdir(mode=0o755)
    os.chmod(world_readable, 0o755)
    bad_cfg = DoubleCodexProvider(
        str(exe),
        enabled=True,
        repository=repo,
        environ=HOSTILE_ENVIRONMENT,
        config_directory=world_readable,
    )
    assert "0700" in _run(bad_cfg.status()).detail

    # Personal ~/.codex is always refused.
    personal = tmp_path / "home" / ".codex"
    personal.mkdir(parents=True)
    os.chmod(personal, 0o700)
    env = dict(HOSTILE_ENVIRONMENT) | {"HOME": str(tmp_path / "home")}
    personal_cfg = DoubleCodexProvider(
        str(exe), enabled=True, repository=repo, environ=env, config_directory=personal
    )
    assert "dedicated" in _run(personal_cfg.status()).detail


def test_missing_sandbox_fails_closed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    exe = _write_double(bin_dir)
    _qualified(monkeypatch, exe)
    monkeypatch.setattr(sandbox, "BUBBLEWRAP", str(tmp_path / "no-bwrap"))

    adapter = DoubleCodexProvider(
        str(exe),
        enabled=True,
        repository=repo,
        environ=HOSTILE_ENVIRONMENT,
        config_directory=_dedicated(tmp_path),
    )
    assert "sandbox" in _run(adapter.status()).detail


# Authentication and CLI verification


@pytest.mark.parametrize(
    ("login_text", "expected_auth", "expected_avail"),
    [
        ("Logged in using ChatGPT", AuthState.AUTHENTICATED, Availability.AVAILABLE),
        ("Not logged in", AuthState.UNAUTHENTICATED, Availability.UNAVAILABLE),
        ("Logged in using an API key", AuthState.UNAUTHENTICATED, Availability.UNAVAILABLE),
        ("unexpected output", AuthState.UNKNOWN, Availability.UNAVAILABLE),
    ],
)
def test_auth_states(
    monkeypatch: pytest.MonkeyPatch,
    tmp_path: Path,
    login_text: str,
    expected_auth: AuthState,
    expected_avail: Availability,
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    exe = _write_double(bin_dir, login_text=login_text)
    digest = _qualified(monkeypatch, exe)
    adapter = DoubleCodexProvider(
        str(exe),
        enabled=True,
        repository=repo,
        environ=HOSTILE_ENVIRONMENT,
        config_directory=_dedicated(tmp_path),
    )
    status = _run(adapter.status())
    assert status.auth is expected_auth
    assert status.availability is expected_avail
    if expected_avail is Availability.AVAILABLE:
        assert Capability.PLANNING in status.capabilities
        assert adapter.identity()["binary_sha256"] == digest
        assert "CODEX_HOME=" in adapter.sign_in_instruction()


# Stream parser & fail-closed security tests


@pytest.mark.parametrize(
    "tool_type",
    ["command_execution", "file_change", "mcp_tool_call", "web_search", "function_call"],
)
def test_stream_parser_refuses_any_tool_item(tool_type: str) -> None:
    parser = StreamParser()
    parser.feed(json.dumps({"type": "thread.started", "thread_id": "thr_1"}).encode())
    parser.feed(json.dumps({"type": "turn.started"}).encode())
    with pytest.raises(ProviderError) as exc:
        parser.feed(json.dumps({"type": "item.started", "item": {"type": tool_type}}).encode())
    assert exc.value.code is ErrorCode.POLICY_VIOLATION


def test_stream_parser_refuses_second_turn_and_unreported_model_stays_unknown() -> None:
    parser = StreamParser()
    parser.feed(json.dumps({"type": "thread.started", "thread_id": "thr_1"}).encode())
    assert parser.identity == {"model": MODEL, "cli_version": VERSION}
    parser.feed(json.dumps({"type": "turn.started"}).encode())
    with pytest.raises(StreamStop) as exc:
        parser.feed(json.dumps({"type": "turn.started"}).encode())
    assert exc.value.code is ErrorCode.PROTOCOL_ERROR and exc.value.reason == "continuation"


def test_stream_parser_classifies_auth_and_rate_limit_errors() -> None:
    for msg, expected in (
        ("401 Unauthorized", ErrorCode.UNAUTHENTICATED),
        ("429 usage limit reached", ErrorCode.RATE_LIMITED),
        ("internal error", ErrorCode.PROVIDER_FAILURE),
    ):
        parser = StreamParser()
        parser.feed(json.dumps({"type": "turn.failed", "error": {"message": msg}}).encode())
        assert parser.outcome is not None and parser.outcome.error is expected


# End-to-end planning run, confirmation, cancellation, timeout, cleanup, and persistence


def test_planning_run_telemetry_and_dispatcher_persistence(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path, store: WorkspaceStore
) -> None:
    repo = Path(store.workspace.repository.root)
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir(exist_ok=True)
    exe = _write_double(bin_dir)
    digest = _qualified(monkeypatch, exe)

    adapter = DoubleCodexProvider(
        str(exe),
        enabled=True,
        repository=repo,
        environ=HOSTILE_ENVIRONMENT,
        config_directory=_dedicated(tmp_path),
    )
    status = _run(adapter.status())
    assert status.availability is Availability.AVAILABLE

    session = planning_session(store)
    dispatcher = Dispatcher(store, [adapter])
    instruction = "Plan the adapter"
    payload = adapter.payload(instruction)
    confirmation = Confirmation(
        provider="codex",
        disclosure_sha256=hashlib.sha256(adapter.disclosure().encode()).hexdigest(),
        payload_sha256=hashlib.sha256(payload.encode()).hexdigest(),
        identity=tuple(sorted(adapter.identity().items())),
    )

    result = _run(
        dispatcher.plan(session.id, "codex", instruction, actor=HUMAN, confirmation=confirmation)
    )
    assert result.run.status is RunStatus.COMPLETED
    assert result.run.usage == Usage(
        input_tokens=120, output_tokens=35, duration_ms=None, cost_usd=None
    )
    assert "Inspect scope" in result.text
    finished_events = [
        e for e in store.list_events(session_id=session.id) if e.kind.value == "run_finished"
    ]
    assert finished_events
    attrs = finished_events[-1].attributes
    assert attrs["model"] == "gpt-5-codex"
    assert attrs["cached_input_units"] == 40
    assert attrs["cache_write_units"] == 10
    assert attrs["reasoning_units"] == 12
    assert attrs["binary_sha256"] == digest


def test_refuses_execution_permissions_continuation_and_confirmation_mismatch(
    monkeypatch: pytest.MonkeyPatch, tmp_path: Path
) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    exe = _write_double(bin_dir)
    _qualified(monkeypatch, exe)
    adapter = DoubleCodexProvider(
        str(exe),
        enabled=True,
        repository=repo,
        environ=HOSTILE_ENVIRONMENT,
        config_directory=_dedicated(tmp_path),
    )

    async def collect(req: RunRequest) -> list[Any]:
        return [item async for item in adapter.run(req)]

    with pytest.raises(ProviderError) as exc:
        _run(
            collect(
                RunRequest(
                    kind=SessionKind.EXECUTION,
                    workspace_root=str(repo),
                    instruction="x",
                    timeout_seconds=10.0,
                )
            )
        )
    assert exc.value.code is ErrorCode.UNSUPPORTED_CAPABILITY

    with pytest.raises(ProviderError) as exc:
        _run(
            collect(
                RunRequest(
                    kind=SessionKind.PLANNING,
                    workspace_root=str(repo),
                    instruction="x",
                    timeout_seconds=10.0,
                    permissions=frozenset({Permission.WRITE_FILES}),
                )
            )
        )
    assert exc.value.code is ErrorCode.UNSUPPORTED_CAPABILITY

    with pytest.raises(ProviderError) as exc:
        _run(
            collect(
                RunRequest(
                    kind=SessionKind.PLANNING,
                    workspace_root=str(repo),
                    instruction="x",
                    timeout_seconds=10.0,
                    continue_from="thr_001",
                )
            )
        )
    assert exc.value.code is ErrorCode.CONTINUATION_UNAVAILABLE

    with pytest.raises(ProviderError) as exc:
        _run(
            collect(
                RunRequest(
                    kind=SessionKind.PLANNING,
                    workspace_root=str(repo),
                    instruction="x",
                    timeout_seconds=10.0,
                    confirmed={"payload_sha256": "wrong"},
                )
            )
        )
    assert exc.value.code is ErrorCode.UNAVAILABLE


def test_cancellation_proves_cleanup(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    bin_dir = tmp_path / "bin"
    bin_dir.mkdir()
    exe = _write_double(bin_dir, sleep_seconds=10.0)
    _qualified(monkeypatch, exe)
    adapter = DoubleCodexProvider(
        str(exe),
        enabled=True,
        repository=repo,
        environ=HOSTILE_ENVIRONMENT,
        config_directory=_dedicated(tmp_path),
        exit_grace=0.2,
        term_grace=0.2,
        kill_grace=0.2,
    )
    ledger = CleanupLedger()
    observed: dict[str, str | int] = {}
    request = RunRequest(
        kind=SessionKind.PLANNING,
        workspace_root=str(repo),
        instruction="slow",
        timeout_seconds=10.0,
        ledger=ledger,
        observed=observed,
    )

    async def cancel_mid_run() -> None:
        stream = adapter.run(request)
        task = asyncio.create_task(anext(stream))
        await asyncio.sleep(0.15)
        task.cancel()
        with pytest.raises(asyncio.CancelledError):
            await task
        await stream.aclose()

    _run(cancel_mid_run())
    assert ledger.clean
    assert "cleanup_ms" in observed
    assert not isinstance(observed.get("outcome"), ProviderOutcome)
