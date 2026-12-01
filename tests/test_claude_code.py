"""The Claude Code adapter against a synthetic local double. No vendor CLI is ever executed."""

import asyncio
import hashlib
import json
import os
from collections.abc import Coroutine, Iterator
from pathlib import Path
from typing import Any

import pytest
from cli_double import (
    OTHER_SESSION,
    PLAN,
    RENDERED,
    SESSION,
    SUBSCRIPTION,
    SUCCESS,
    SYNTHETIC_FLAGS,
    CliDouble,
    DoubleProvider,
    alive,
    assistant,
    init,
    result,
    synthetic_help,
    text,
    tool,
)
from conftest import AGENT, HUMAN, authorized_mission, planning_session

from karusu.dispatch import Confirmation, Dispatcher, RunResult, StreamEvent, StreamEventKind
from karusu.domain import (
    AgentSession,
    AuthorizationError,
    ErrorCode,
    EventKind,
    Permission,
    RunStatus,
    SessionKind,
    Usage,
)
from karusu.providers import (
    AuthState,
    Availability,
    Capability,
    ProviderError,
    ProviderStatus,
    RunRequest,
    StopUnconfirmed,
)
from karusu.providers.claude_code import ClaudeCodeProvider, build_arguments, sandbox
from karusu.providers.claude_code import adapter as adapter_module
from karusu.providers.claude_code.stream import StreamParser
from karusu.providers.contract import ProviderOutcome
from karusu.providers.planning import FORMAT_INSTRUCTION
from karusu.providers.process import ProcessTree
from karusu.storage import WorkspaceStore

pytestmark = pytest.mark.slow


@pytest.fixture(autouse=True)
def only_doubles_may_be_executed(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Fail any test that would start a program from outside its temporary directory."""
    original = asyncio.create_subprocess_exec

    async def guarded(program: str, *args: str, **kwargs: Any) -> Any:
        assert Path(program).is_relative_to(tmp_path), f"refusing to execute {program}"
        return await original(program, *args, **kwargs)

    monkeypatch.setattr(asyncio, "create_subprocess_exec", guarded)


@pytest.fixture
def cli(tmp_path: Path) -> Iterator[CliDouble]:
    double = CliDouble(tmp_path / "bin")
    yield double
    double.kill_leftovers()


@pytest.fixture
def workdir(tmp_path: Path) -> Path:
    """A workspace that does not contain the double."""
    path = tmp_path / "repo"
    path.mkdir(exist_ok=True)
    return path


HOSTILE_ENVIRONMENT = {
    "PATH": "/usr/bin:/bin",
    "HOME": "/home/synthetic",
    "LANG": "C.UTF-8",
    "ANTHROPIC_API_KEY": "synthetic",
    "ANTHROPIC_AUTH_TOKEN": "synthetic",
    "ANTHROPIC_BASE_URL": "http://synthetic.invalid",
    "CLAUDE_CODE_OAUTH_TOKEN": "synthetic",
    "CLAUDE_CODE_USE_BEDROCK": "1",
    "CLAUDECODE": "1",
    "AWS_SECRET_ACCESS_KEY": "synthetic",
    "GH_TOKEN": "synthetic",
    "HTTPS_PROXY": "http://synthetic.invalid",
    "NODE_OPTIONS": "--require=/synthetic.js",
    "LD_PRELOAD_SYNTHETIC": "1",
}


def dedicated(directory: Path) -> Path:
    path = directory / "signin"
    path.mkdir(mode=0o700, exist_ok=True)
    return path


def provider(cli: CliDouble, **options: Any) -> ClaudeCodeProvider:
    values: dict = {
        "environ": HOSTILE_ENVIRONMENT,
        "repository": cli.path.parent.parent / "repo",  # As the `store` fixture.
        "config_directory": dedicated(cli.path.parent),
        "managed_paths": (),
        "exit_grace": 0.3,
        "term_grace": 0.2,
        "kill_grace": 1.0,
    }
    values |= options
    Path(values["repository"]).mkdir(parents=True, exist_ok=True)
    return DoubleProvider(cli, str(cli.path), **values)


def bounded(coroutine: Coroutine) -> Any:
    return asyncio.run(asyncio.wait_for(coroutine, 20))


def status_of(adapter: ClaudeCodeProvider) -> ProviderStatus:
    return bounded(adapter.status())


def plan(
    store: WorkspaceStore,
    adapter: ClaudeCodeProvider,
    session: AgentSession | None = None,
    instruction: str = "Plan a parser",
    **options: Any,
) -> RunResult:
    session = session or planning_session(store)
    limit = options.pop("cleanup_limit", 3.0)
    runner = Dispatcher(store, [adapter], poll_seconds=0.01, cleanup_limit_seconds=limit)
    return bounded(confirmed_plan(runner, session.id, instruction, **options))


async def confirmed_plan(
    runner: Dispatcher, session_id: str, instruction: str = "Plan", **options: Any
) -> RunResult:
    """Check readiness, confirm what the provider would send, then ask."""
    if "confirmation" not in options:
        await runner.discover()
        options["confirmation"] = runner.confirmation("claude-code", instruction)
    return await runner.plan(session_id, "claude-code", instruction, actor=HUMAN, **options)


def request(workspace_root: Path, **changes: Any) -> RunRequest:
    values: dict = {
        "kind": SessionKind.PLANNING,
        "workspace_root": str(workspace_root),
        "instruction": "Plan",
        "timeout_seconds": 5,
    }
    return RunRequest(**values | changes)


async def drain(adapter: ClaudeCodeProvider, run_request: RunRequest) -> list:
    return [item async for item in adapter.run(run_request)]


# Discovery, versions and authentication


def test_status_reports_tool_free_planning_without_identity(cli: CliDouble) -> None:
    status = status_of(provider(cli))
    assert status.availability is Availability.AVAILABLE
    assert status.auth is AuthState.AUTHENTICATED
    assert status.capabilities == {
        Capability.PLANNING,
        Capability.PERMISSION_CONTROL,
        Capability.USAGE_REPORTING,
    }
    assert status.permissions == frozenset()
    assert "person@example.invalid" not in repr(status)
    assert [call["call"] for call in cli.calls] == ["version", "help", "auth"]


@pytest.mark.parametrize(
    ("report", "expected"),
    [
        ('{"loggedIn": false}', AuthState.UNAUTHENTICATED),
        (json.dumps(SUBSCRIPTION | {"authMethod": "api_key"}), AuthState.UNAUTHENTICATED),
        (json.dumps(SUBSCRIPTION | {"authMethod": "oauth_token"}), AuthState.UNAUTHENTICATED),
        (json.dumps(SUBSCRIPTION | {"apiProvider": "bedrock"}), AuthState.UNAUTHENTICATED),
        ('{"loggedIn": "yes"}', AuthState.UNKNOWN),
        ("{}", AuthState.UNKNOWN),
        ("[1]", AuthState.UNKNOWN),
        ("not json", AuthState.UNKNOWN),
    ],
)
def test_authentication_is_only_what_the_cli_states(
    cli: CliDouble, report: str, expected: AuthState
) -> None:
    cli.configure(auth=report)
    assert status_of(provider(cli)).auth is expected


@pytest.mark.parametrize(
    ("changes", "detail"),
    [
        ({"version": "2.1.332 (Claude Code)"}, "not verified"),
        ({"version": "2.0.0 (Claude Code)"}, "not verified"),
        ({"version": "2.1.333 (Something Else)"}, "unrecognised"),
        ({"version": ""}, "unrecognised"),
        ({"help": synthetic_help().replace('"manual"', "")}, "lacks required options"),
        ({"help": synthetic_help().replace('"none"', "")}, "lacks required options"),
        ({"help": synthetic_help().replace("--tools ", "--tools-extra ")}, "--tools"),
    ],
)
def test_unsupported_cli_is_unavailable(cli: CliDouble, changes: dict, detail: str) -> None:
    cli.configure(**changes)
    status = status_of(provider(cli))
    assert status.availability is Availability.UNAVAILABLE
    assert detail in status.detail and not status.capabilities


@pytest.mark.parametrize("flag", SYNTHETIC_FLAGS)
def test_every_flag_used_must_be_supported(cli: CliDouble, flag: str, workdir: Path) -> None:
    cli.configure(help=synthetic_help(without=flag))
    with pytest.raises(ProviderError, match="lacks required options") as error:
        bounded(drain(provider(cli), request(workdir)))
    assert error.value.code is ErrorCode.UNSUPPORTED_CAPABILITY
    assert cli.runs == []


def test_version_is_checked_again_at_launch(store: WorkspaceStore, cli: CliDouble) -> None:
    class Upgraded(DoubleProvider):
        armed = False

        async def status(self) -> ProviderStatus:
            status = await super().status()
            if self.armed:  # The CLI changes between the readiness check and the start.
                cli.configure(version="9.9.9 (Claude Code)")
            return status

    changed = Upgraded(
        cli,
        str(cli.path),
        repository=store.workspace.repository.root,
        environ=HOSTILE_ENVIRONMENT,
        managed_paths=(),
        config_directory=dedicated(cli.path.parent),
    )
    runner = Dispatcher(store, [changed], poll_seconds=0.01)
    session = planning_session(store)

    async def scenario() -> RunResult:
        await runner.discover()
        confirmation = runner.confirmation("claude-code", "Plan")
        changed.armed = True
        return await confirmed_plan(runner, session.id, confirmation=confirmation)

    outcome = bounded(scenario())
    assert outcome.error is ErrorCode.UNSUPPORTED_CAPABILITY and cli.runs == []


def test_managed_policy_is_refused(cli: CliDouble, tmp_path: Path, workdir: Path) -> None:
    managed = tmp_path / "managed-settings.json"
    managed.write_text("{}", encoding="utf-8")
    adapter = provider(cli, managed_paths=(str(managed),))
    assert "managed policy" in status_of(adapter).detail
    with pytest.raises(ProviderError, match="managed policy"):
        bounded(drain(adapter, request(workdir)))
    assert cli.runs == []


@pytest.mark.parametrize("executable", ["/nonexistent/claude", "claude", "bin/claude"])
def test_missing_or_relative_executables_are_unavailable(executable: str, workdir: Path) -> None:
    status = status_of(ClaudeCodeProvider(executable, enabled=True, repository=workdir, environ={}))
    assert status.availability is Availability.UNAVAILABLE
    assert "not found" in status.detail or "not executable" in status.detail


def test_discovery_uses_the_given_path_only(cli: CliDouble, workdir: Path) -> None:
    found = DoubleProvider(
        cli,
        None,
        repository=workdir,
        environ={"PATH": str(cli.path.parent)},
        managed_paths=(),
        config_directory=dedicated(cli.path.parent),
    )
    assert status_of(found).availability is Availability.AVAILABLE
    absent = ClaudeCodeProvider(enabled=True, repository=workdir, environ={"PATH": ""})
    assert "not found" in status_of(absent).detail


def test_a_silent_cli_is_unavailable(cli: CliDouble) -> None:
    cli.configure(probe_hang=True)
    status = status_of(provider(cli, probe_timeout=0.3))
    assert status.availability is Availability.UNAVAILABLE
    assert "did not answer" in status.detail


# No unauthorized live invocation


def production(cli: CliDouble, repository: Path, **options: Any) -> ClaudeCodeProvider:
    """The adapter as the product builds it, with synthetic locations."""
    values: dict = {
        "enabled": True,
        "repository": repository,
        "environ": HOSTILE_ENVIRONMENT,
        "config_directory": dedicated(cli.path.parent),
        "managed_paths": (),
    }
    return ClaudeCodeProvider(str(cli.path), **values | options)


def refused(adapter: ClaudeCodeProvider, workdir: Path, detail: str) -> None:
    """Readiness and execution agree, and no sign-in command is offered."""
    status = status_of(adapter)
    assert status.availability is Availability.UNAVAILABLE and not status.capabilities
    assert detail in status.detail
    with pytest.raises(ProviderError, match=detail):
        bounded(drain(adapter, request(workdir)))


@pytest.mark.parametrize(
    "content",
    [None, "\n# karusu-offline-double\n"],
    ids=["script", "script-with-the-former-marker"],
)
def test_production_never_executes_an_unqualified_file(
    cli: CliDouble, workdir: Path, content: str | None
) -> None:
    if content:
        first, rest = cli.path.read_text().split("\n", 1)
        cli.path.write_text(f"{first}{content}{rest}")
    adapter = production(cli, workdir)
    refused(adapter, workdir, "not the qualified")
    assert adapter.sign_in_instruction() == "" and cli.calls == []


def test_live_use_is_off_unless_enabled(cli: CliDouble, workdir: Path) -> None:
    adapter = ClaudeCodeProvider(str(cli.path), repository=workdir, environ=HOSTILE_ENVIRONMENT)
    refused(adapter, workdir, "disabled")
    assert adapter.sign_in_instruction() == "" and cli.calls == []


@pytest.mark.parametrize("name", ["confine", "dial", "qualified_binaries"])
def test_no_argument_replaces_confinement_or_identity(name: str) -> None:
    with pytest.raises(TypeError):
        ClaudeCodeProvider(**{name: None})


def test_production_confines_with_the_sandbox(cli: CliDouble, workdir: Path) -> None:
    adapter = production(cli, workdir)
    line = adapter._command(cli.path, ["--version"], {}, config=workdir, work=workdir, relay=None)
    assert line == sandbox.command(
        cli.path, ["--version"], {}, config=workdir, work=workdir, relay=None
    )


def test_a_missing_sandbox_fails_closed(
    cli: CliDouble, workdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(sandbox, "BUBBLEWRAP", str(workdir / "no-bwrap"))
    refused(production(cli, workdir), workdir, "sandbox is not available")
    assert cli.calls == []


def test_an_unreadable_executable_fails_closed(cli: CliDouble, workdir: Path) -> None:
    cli.path.chmod(0o111)
    try:
        refused(production(cli, workdir), workdir, "could not be identified")
    finally:
        cli.path.chmod(0o755)
    assert cli.calls == []


def test_identity_is_checked_every_time(
    cli: CliDouble, workdir: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    digest = hashlib.sha256(cli.path.read_bytes()).hexdigest()
    monkeypatch.setattr(adapter_module, "QUALIFIED_BINARIES", frozenset({digest}))
    adapter = production(cli, workdir)
    assert adapter.sign_in_instruction().endswith("auth login --claudeai")
    before = cli.path.stat()
    changed = cli.path.read_bytes().replace(b"time.sleep(60)", b"time.sleep(61)", 1)
    assert len(changed) == before.st_size
    cli.path.write_bytes(changed)
    os.utime(cli.path, ns=(before.st_atime_ns, before.st_mtime_ns))
    refused(adapter, workdir, "not the qualified")
    assert cli.calls == []


@pytest.mark.parametrize("repository", [None, "missing"])
def test_an_unknown_repository_fails_closed(
    cli: CliDouble, tmp_path: Path, workdir: Path, repository: str | None
) -> None:
    location = None if repository is None else tmp_path / repository
    refused(production(cli, location), workdir, "repository location")
    assert cli.calls == []


def test_a_request_for_another_repository_is_refused(
    cli: CliDouble, tmp_path: Path, workdir: Path
) -> None:
    with pytest.raises(ProviderError, match="another repository"):
        bounded(drain(provider(cli), request(tmp_path)))
    assert cli.calls == []


@pytest.mark.parametrize("place", ["inside", "around"])
def test_the_sign_in_directory_and_repository_stay_apart(
    cli: CliDouble, workdir: Path, tmp_path: Path, place: str
) -> None:
    if place == "inside":
        config, repository = workdir / "signin", workdir
        config.mkdir(mode=0o700)
    else:
        config = tmp_path / "around"
        repository = config / "repository"
        config.mkdir(mode=0o700)
        repository.mkdir()
    adapter = provider(cli, config_directory=config, repository=repository)
    refused_for = request(repository)
    assert "must be separate" in status_of(adapter).detail
    with pytest.raises(ProviderError, match="must be separate"):
        bounded(drain(adapter, refused_for))
    assert cli.calls == []


@pytest.mark.parametrize("problem", ["missing", "open", "link", "personal"])
def test_the_sign_in_directory_must_be_dedicated(
    cli: CliDouble, tmp_path: Path, workdir: Path, problem: str
) -> None:
    path = tmp_path / "signin-dir"
    environment = HOSTILE_ENVIRONMENT
    if problem != "missing":
        path.mkdir(mode=0o700)
    if problem == "open":
        path.chmod(0o755)
    if problem == "link":
        (tmp_path / "alias").symlink_to(path)
        path = tmp_path / "alias"
    if problem == "personal":
        environment = environment | {"HOME": str(tmp_path)}
        path = tmp_path / ".claude"
        path.mkdir(mode=0o700)
    adapter = provider(cli, config_directory=path, environ=environment)
    assert status_of(adapter).auth is AuthState.UNKNOWN
    with pytest.raises(ProviderError) as error:
        bounded(drain(adapter, request(workdir)))
    assert error.value.code is ErrorCode.UNAUTHENTICATED and cli.calls == []


@pytest.mark.parametrize("report", ['{"loggedIn": false}', "not json"])
def test_no_run_without_a_subscription_sign_in(cli: CliDouble, workdir: Path, report: str) -> None:
    cli.configure(auth=report)
    with pytest.raises(ProviderError) as error:
        bounded(drain(provider(cli), request(workdir)))
    assert error.value.code is ErrorCode.UNAUTHENTICATED and cli.runs == []


@pytest.mark.parametrize("link", [False, True])
def test_executables_inside_the_repository_are_never_run(tmp_path: Path, link: bool) -> None:
    repository = tmp_path / "workdir"
    planted = CliDouble(repository / "bin" if not link else tmp_path / "outside")
    path = planted.path
    if link:  # A link in the repository that points outside it is refused too.
        repository.mkdir()
        path = repository / "claude"
        path.symlink_to(planted.path)
    adapter = DoubleProvider(
        planted,
        str(path),
        repository=repository,
        environ=HOSTILE_ENVIRONMENT,
        config_directory=dedicated(tmp_path),
        managed_paths=(),
    )
    refused(adapter, repository, "from the repository")
    assert adapter.sign_in_instruction() == "" and planted.calls == []


@pytest.mark.parametrize(
    "changes",
    [
        {"kind": SessionKind.EXECUTION},
        {"permissions": frozenset({Permission.WRITE_FILES})},
        {"permissions": frozenset({Permission.RUN_COMMANDS})},
    ],
)
def test_nothing_but_read_only_planning_is_launched(
    cli: CliDouble, tmp_path: Path, changes: dict, workdir: Path
) -> None:
    with pytest.raises(ProviderError) as error:
        bounded(drain(provider(cli), request(workdir, **changes)))
    assert error.value.code is ErrorCode.UNSUPPORTED_CAPABILITY
    assert cli.calls == []


def test_execution_missions_are_refused_by_dispatch(store: WorkspaceStore, cli: CliDouble) -> None:
    mission = authorized_mission(store)
    session = AgentSession(
        workspace_id=store.workspace.id, kind=SessionKind.EXECUTION, mission_id=mission.id
    )
    store.add_session(session)
    with pytest.raises(ProviderError) as error:
        bounded(Dispatcher(store, [provider(cli)]).execute(session.id, "claude-code", actor=AGENT))
    assert error.value.code is ErrorCode.UNSUPPORTED_CAPABILITY
    assert cli.runs == []


# Invocation


def test_exact_tool_free_invocation(store: WorkspaceStore, cli: CliDouble) -> None:
    hostile = '--dangerously-skip-permissions; $(touch pwned) `id` "quoted"'
    plan(store, provider(cli), instruction=hostile)
    (run,) = cli.runs
    settings = {
        "disableAllHooks": True,
        "permissions": {
            "blockReadsOutsideWorkingDirectories": True,
            "deny": ["Read(**/.env)", "Read(**/.env.*)", "Read(**/*.pem)", "Read(**/*.key)"],
        },
        "enabledPlugins": {
            "cc-plugin-agents-md@builtin": False,
            "cc-plugin-plugin-authoring@builtin": False,
            "cc-plugin-verbs@builtin": False,
        },
    }
    assert run["argv"] == [
        "--print",
        "--verbose",
        "--restricted",
        "--safe-mode",
        "--strict-mcp-config",
        "--disable-slash-commands",
        "--no-chrome",
        "--no-session-persistence",
        "--output-format",
        "stream-json",
        "--permission-mode",
        "default",
        "--permission-prompts",
        "none",
        "--tools",
        "",
        "--disallowedTools",
        "Bash,Edit,Write,NotebookEdit,Agent,WebFetch,WebSearch,mcp__*",
        "--settings",
        json.dumps(settings, separators=(",", ":")),
        "--model",
        "claude-sonnet-5-5",
        "--max-budget-usd",
        "0.50",
    ]
    # Data on stdin, never an argument or a shell string; the repository is not the cwd.
    assert run["stdin"] == f"{hostile}\n\n{FORMAT_INSTRUCTION}"
    assert run["cwd"] != store.workspace.repository.root
    assert not Path(run["cwd"]).exists()  # The run's own empty directory is gone.


def test_no_argument_widens_permissions() -> None:
    joined = " ".join(build_arguments())
    for forbidden in ("dangerously", "bypass", "acceptEdits", "--allowedTools", "--add-dir"):
        assert forbidden not in joined


def test_environment_is_an_allowlist(store: WorkspaceStore, cli: CliDouble) -> None:
    plan(store, provider(cli))
    environment = cli.runs[0]["env"]
    for name in HOSTILE_ENVIRONMENT.keys() - {"PATH", "LANG"}:
        assert name not in environment
    assert environment["CLAUDE_CODE_SUBPROCESS_ENV_SCRUB"] == "1"
    assert environment["ENABLE_TOOL_SEARCH"] == "false"
    assert environment["DISABLE_UPDATES"] == "1"
    allowed = set(adapter_module.ENVIRONMENT_ALLOWLIST) | set(adapter_module.FORCED_ENVIRONMENT)
    # The shell of a double may add its own locale variable.
    assert set(environment) <= allowed | {"LC_CTYPE"}


# Streaming and results


def test_a_fenced_plan_is_accepted(store: WorkspaceStore, cli: CliDouble) -> None:
    cli.configure(stream=(init(), result(result=f"```json\n{PLAN}\n```")))
    assert plan(store, provider(cli)).text == RENDERED


def test_successful_stream_yields_only_a_validated_plan(
    store: WorkspaceStore, cli: CliDouble
) -> None:
    session = planning_session(store)
    seen: list[StreamEvent] = []
    outcome = plan(store, provider(cli), session, on_event=seen.append)
    assert [event.kind for event in seen] == [StreamEventKind.STARTED, StreamEventKind.FINISHED]
    assert (outcome.status, outcome.text) == (RunStatus.COMPLETED, RENDERED)
    assert outcome.run.external_session_id is None  # Nothing can be resumed.
    assert outcome.run.usage == Usage(
        input_tokens=100, output_tokens=20, cost_usd=0.25, duration_ms=1200
    )


def plan_reply(**changes: object) -> str:
    return json.dumps({"steps": ["s"], "risks": ["r"]} | changes)


@pytest.mark.parametrize(
    ("reply", "reason"),
    [
        ("Here is a plan.", "not_json"),
        (f"Sure! {PLAN}", "not_json"),
        (f"{PLAN} trailing", "not_json"),
        ("[]", "not_object"),
        ('{"steps": ["s"]}', "missing_key"),
        ('{"risks": ["r"]}', "missing_key"),
        (plan_reply(steps=[]), "empty"),
        (plan_reply(steps=[" "]), "empty"),
        (plan_reply(steps="s"), "wrong_type"),
        (plan_reply(steps=[1]), "wrong_type"),
        (plan_reply(summary=3), "wrong_type"),
        (plan_reply(constraints="c"), "wrong_type"),
        (plan_reply(steps=["s"] * 11), "too_many_items"),
        (plan_reply(risks=["r"] * 6), "too_many_items"),
        (plan_reply(constraints=["c"] * 6), "too_many_items"),
        (plan_reply(acceptance_criteria=["a"] * 6), "too_many_items"),
        (plan_reply(steps=["x" * 241]), "item_too_long"),
        (plan_reply(summary="x" * 401), "item_too_long"),
        (plan_reply(steps=["one\nRisks"]), "multiline_item"),
    ],
)
def test_a_reply_outside_the_bounds_is_rejected_with_its_reason(
    store: WorkspaceStore, cli: CliDouble, reply: str, reason: str
) -> None:
    cli.configure(stream=(init(), result(result=reply)))
    outcome = plan(store, provider(cli))
    assert (outcome.status, outcome.error) == (RunStatus.FAILED, ErrorCode.PROTOCOL_ERROR)
    assert outcome.text == ""
    facts = store.run_facts()[outcome.run.id]
    assert (facts["reason"], facts["cleanup"]) == (reason, "confirmed")
    assert facts["reply_bytes"] == len(reply.encode())
    assert facts["output_units"] == 20  # Reported with this reply, so recorded.
    assert (facts["reply_shape"] == "unknown") is (reason in ("not_json", "not_object"))


def test_a_plan_at_every_bound_is_accepted(store: WorkspaceStore, cli: CliDouble) -> None:
    reply = plan_reply(
        summary="x" * 400,
        steps=["s" * 240] * 10,
        risks=["r"] * 5,
        constraints=["c"] * 5,
        acceptance_criteria=["a"] * 5,
    )
    cli.configure(stream=(init(), result(result=reply)))
    outcome = plan(store, provider(cli))
    assert outcome.status is RunStatus.COMPLETED
    assert "\nConstraints\n" in outcome.text and "\nAcceptance criteria\n" in outcome.text
    shape = store.run_facts()[outcome.run.id]["reply_shape"]
    assert shape == "steps=10 risks=5 constraints=5 acceptance_criteria=5"


def synthetic(value: str) -> dict:
    """The continuation shape seen offline in KARUSU-009-R3: a turn the CLI adds itself."""
    return {
        "type": "user",
        "isSynthetic": True,
        "parent_tool_use_id": None,
        "message": {"content": [{"type": "text", "text": value}]},
    }


@pytest.mark.parametrize(
    ("stream", "reason"),
    [
        (
            (
                init(),
                assistant(text("PRIVATE partial")),
                synthetic("Output token limit hit. Resume directly."),
                assistant(text("rest")),
                result(),
            ),
            "output_limit",
        ),
        ((init(), synthetic("Please continue."), result()), "continuation"),
        ((init(), {"type": "user"}, result()), "continuation"),
        ((init(), result(num_turns=2)), "continuation"),
        ((init(), assistant(text(), error="max_output_tokens"), result()), "output_limit"),
        (
            (init(), {"type": "assistant", "message": {"stop_reason": "max_tokens"}}, result()),
            "output_limit",
        ),
    ],
)
def test_any_continuation_ends_the_run_at_once(
    store: WorkspaceStore, cli: CliDouble, stream: tuple, reason: str
) -> None:
    cli.configure(stream=stream, hang=True)  # The CLI would go on; it is stopped.
    outcome = plan(store, provider(cli))
    assert (outcome.status, outcome.text) == (RunStatus.FAILED, "")
    facts = store.run_facts()[outcome.run.id]
    assert (facts["reason"], facts["cleanup"]) == (reason, "confirmed")


def test_rejected_content_is_nowhere_in_the_state(
    store: WorkspaceStore, store_path: Path, cli: CliDouble
) -> None:
    secret = "ZZ-REJECTED-CONTENT-ZZ"
    cli.configure(stream=(init(), assistant(text(secret)), result(result=secret)))
    plan(store, provider(cli))
    stored = b"".join(p.read_bytes() for p in store_path.parent.iterdir() if p.is_file())
    assert secret.encode() not in stored and b"run_finished" in stored


def test_every_run_records_who_what_and_how_it_ended(store: WorkspaceStore, cli: CliDouble) -> None:
    outcome = plan(store, provider(cli), instruction="Plan it")
    facts = store.run_facts()[outcome.run.id]
    assert facts["confirmation"] == "per_request" and facts["confirmed_at"]
    sent = f"Plan it\n\n{FORMAT_INSTRUCTION}".encode()
    assert facts["payload_sha256"] == hashlib.sha256(sent).hexdigest()
    assert cli.runs[0]["stdin"].encode() == sent
    shown = adapter_module.disclosure().encode()
    assert facts["disclosure_sha256"] == hashlib.sha256(shown).hexdigest()
    assert (facts["admitted_cli"], facts["bound_model"]) == ("2.1.333", "claude-sonnet-5-5")
    assert (facts["provider_name"], facts["model"]) == ("Claude Code", "claude-sonnet-5-5")
    assert (facts["cli_version"], facts["binary_sha256"]) == ("2.1.333", "test-double")
    assert facts["config_sha256"] == adapter_module.configuration_digest()
    assert (facts["reason"], facts["cleanup"]) == ("completed", "confirmed")
    assert 0 <= facts["cleanup_ms"] <= 3000 and facts["duration_ms"] >= facts["cleanup_ms"]
    started = next(e for e in store.list_events() if e.kind is EventKind.RUN_STARTED)
    assert started.attributes["confirmation"] == "per_request"  # Stored with the start.


def test_identity_not_reported_stays_absent(store: WorkspaceStore, cli: CliDouble) -> None:
    cli.configure(stream=(result(is_error=True),))
    outcome = plan(store, provider(cli))
    facts = store.run_facts()[outcome.run.id]
    assert "model" not in facts and "cli_version" not in facts


def unrelated_confirmation() -> Confirmation:
    return Confirmation(
        provider="claude-code", payload_sha256="0" * 64, disclosure_sha256="0" * 64, identity=()
    )


@pytest.mark.parametrize("given", [None, "of something else"])
def test_no_live_run_starts_without_its_confirmation(
    store: WorkspaceStore, cli: CliDouble, given: str | None
) -> None:
    confirmation = None if given is None else unrelated_confirmation()
    with pytest.raises(AuthorizationError, match="confirmed"):
        plan(store, provider(cli), confirmation=confirmation)
    assert store.list_runs() == () and cli.calls == []


def test_cleanup_confirmed_too_late_is_unconfirmed(store: WorkspaceStore, cli: CliDouble) -> None:
    outcome = plan(store, provider(cli), cleanup_limit=-1.0)
    assert (outcome.status, outcome.provider_stopped) == (RunStatus.FAILED, False)
    assert store.get_run(outcome.run.id).status is RunStatus.RUNNING
    assert store.unconfirmed_cleanups() == (outcome.run.id,)


@pytest.mark.parametrize("killable", [True, False])
def test_the_independent_check_finds_what_tracking_missed(
    store: WorkspaceStore, cli: CliDouble, monkeypatch: pytest.MonkeyPatch, killable: bool
) -> None:
    """Negative control: tracking is switched off, so a child really survives it."""
    cli.configure(children=["own-session"])

    async def blind(tree: ProcessTree) -> None:
        await tree.exit_code(2.0)
        tree.process.stdin.close()
        tree.process._transport.close()  # Tidy the pipes; the processes are left alone.

    monkeypatch.setattr(ProcessTree, "terminate", blind)
    if not killable:
        monkeypatch.setattr(adapter_module.os, "kill", lambda pid, signum: None)
    outcome = plan(store, provider(cli))
    if killable:  # Found, killed and verified gone.
        assert outcome.status is RunStatus.COMPLETED and not any(map(alive, cli.children))
    else:
        assert (outcome.status, outcome.provider_stopped) == (RunStatus.FAILED, False)
        assert store.unconfirmed_cleanups() and any(map(alive, cli.children))


def test_sanitized_live_evidence_replays(store: WorkspaceStore, cli: CliDouble) -> None:
    recorded = (Path(__file__).parent / "fixtures/claude_code_2.1.333_planning.jsonl").read_text()
    parser = StreamParser()
    for line in recorded.splitlines():
        parser.feed(line.encode())
    assert parser.outcome.error is None
    assert parser.outcome.usage.output_tokens == 369
    cli.configure(stream=tuple(recorded.splitlines()))
    # The qualification asked for other keys; steps and risks are what the product requires.
    outcome = plan(store, provider(cli))
    assert outcome.status is RunStatus.COMPLETED and outcome.text.startswith("Steps\n  1. ")


@pytest.mark.parametrize(
    ("changes", "expected"),
    [
        ({"usage": None, "total_cost_usd": None, "duration_ms": None}, None),
        ({"usage": {}, "total_cost_usd": -1, "duration_ms": 5}, Usage(duration_ms=5)),
        (
            {"usage": {"input_tokens": "9", "output_tokens": 2}, "total_cost_usd": True},
            Usage(output_tokens=2, duration_ms=1200),
        ),
    ],
)
def test_usage_is_only_what_was_supplied(
    store: WorkspaceStore, cli: CliDouble, changes: dict, expected: Usage | None
) -> None:
    cli.configure(stream=(init(), result(**changes)))
    assert plan(store, provider(cli)).run.usage == expected


def test_continuation_is_refused(cli: CliDouble, workdir: Path) -> None:
    with pytest.raises(ProviderError) as error:
        bounded(drain(provider(cli), request(workdir, continue_from=SESSION)))
    assert error.value.code is ErrorCode.CONTINUATION_UNAVAILABLE
    assert cli.calls == []


def test_unknown_message_types_are_ignored(store: WorkspaceStore, cli: CliDouble) -> None:
    extras = (
        "",
        {"type": "rate_limit_event"},
        {"type": "stream_event", "event": {}},
        {"type": "something_new", "payload": 1},
        {"type": "system", "subtype": "api_retry"},
        assistant({"type": "thinking", "thinking": "hidden"}),
    )
    cli.configure(stream=(init(), *extras, result()))
    seen: list[StreamEvent] = []
    outcome = plan(store, provider(cli), on_event=seen.append)
    assert outcome.status is RunStatus.COMPLETED and len(seen) == 2


@pytest.mark.parametrize(
    "line",
    [
        "not json",
        '{"type": "assistant"',
        "[1, 2]",
        '{"no": "type"}',
        '{"type": 7}',
        "[" * 100_000,
        init(),  # A second initialization.
        init(session_id=""),
        {"type": "assistant", "message": "text"},
        assistant({"text": "untyped"}),
        assistant({"type": "text"}),
        {"type": "result", "subtype": "success"},
        result(result=None),
        result(OTHER_SESSION),
    ],
)
def test_malformed_output_fails_closed(
    store: WorkspaceStore, cli: CliDouble, line: str | dict
) -> None:
    cli.configure(stream=(init(), line, result()))
    outcome = plan(store, provider(cli))
    assert (outcome.status, outcome.error) == (RunStatus.FAILED, ErrorCode.PROTOCOL_ERROR)
    assert outcome.text == "" and outcome.provider_stopped


def test_overlong_lines_are_rejected(
    store: WorkspaceStore, cli: CliDouble, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(adapter_module, "MAX_LINE_BYTES", 2000)
    cli.configure(stream=(init(), assistant(text("x" * 20_000)), result()))
    assert plan(store, provider(cli)).error is ErrorCode.PROTOCOL_ERROR


def test_oversized_streams_are_rejected(
    store: WorkspaceStore, cli: CliDouble, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(adapter_module, "MAX_STREAM_BYTES", 1000)
    cli.configure(stream=(init(), *[assistant(text("x" * 100))] * 20, result()))
    assert plan(store, provider(cli)).error is ErrorCode.PROTOCOL_ERROR


@pytest.mark.parametrize(
    ("stream", "exit_code", "error"),
    [
        ((), 0, ErrorCode.PROTOCOL_ERROR),
        ((init(), assistant(text())), 0, ErrorCode.PROTOCOL_ERROR),
        ((init(), assistant(text())), 3, ErrorCode.PROVIDER_FAILURE),
        ((), 1, ErrorCode.PROVIDER_FAILURE),
        (SUCCESS, 2, ErrorCode.PROVIDER_FAILURE),  # A result, then a bad exit.
    ],
)
def test_incomplete_runs_never_succeed(
    store: WorkspaceStore, cli: CliDouble, stream: tuple, exit_code: int, error: ErrorCode
) -> None:
    cli.configure(stream=stream, exit=exit_code)
    outcome = plan(store, provider(cli))
    assert (outcome.status, outcome.error, outcome.text) == (RunStatus.FAILED, error, "")


FAILED = {"subtype": "error_during_execution", "is_error": True}


@pytest.mark.parametrize(
    ("stream", "error"),
    [
        ((init(), result(**FAILED)), ErrorCode.PROVIDER_FAILURE),
        ((init(), result(is_error=True)), ErrorCode.PROVIDER_FAILURE),
        ((init(), result(subtype="error_max_turns")), ErrorCode.PROVIDER_FAILURE),
        ((init(), result(is_error=True, api_error_status=401)), ErrorCode.UNAUTHENTICATED),
        ((init(), result(is_error=True, api_error_status=429)), ErrorCode.RATE_LIMITED),
        (
            (init(), assistant(error="authentication_failed"), result(**FAILED)),
            ErrorCode.UNAUTHENTICATED,
        ),
        ((init(), assistant(error="overloaded"), result(**FAILED)), ErrorCode.RATE_LIMITED),
        ((result(**FAILED),), ErrorCode.PROVIDER_FAILURE),  # Failed before initializing.
    ],
)
def test_provider_errors_are_normalized(
    store: WorkspaceStore, cli: CliDouble, stream: tuple, error: ErrorCode
) -> None:
    cli.configure(stream=stream, exit=1)
    outcome = plan(store, provider(cli))
    assert (outcome.status, outcome.error) == (RunStatus.FAILED, error)


# Policy attestation: no silent fallback to broader permissions


@pytest.mark.parametrize(
    "stream",
    [
        (init(tools=["Read"]),),
        (init(tools=["EndConversation"]),),
        (init(tools=None),),
        (init(mcp_servers=[{"name": "x", "status": "connected"}]),),
        (init(mcp_servers=None),),
        (init(plugins=[]),),
        (init(plugins=[{"source": "cc-plugin-agents-md@builtin"}]),),
        (
            init(
                plugins=[
                    {"source": "cc-plugin-privacy@builtin"},
                    {"source": "cc-plugin-verbs@builtin"},
                ]
            ),
        ),
        (init(skills=["x"]),),
        (init(permissionMode="dontAsk"),),
        (init(permissionMode="bypassPermissions"),),
        (init(apiKeySource="ANTHROPIC_API_KEY"),),
        (init(apiKeySource="/login managed key"),),
        (init(model="claude-other"),),
        (init(claude_code_version="2.1.334"),),
        (assistant(text()),),
        (result(),),
        (init(), assistant(tool("Read"))),
        (init(), assistant(tool("Bash", kind="server_tool_use"))),
        (init(), assistant(tool("Read", kind="mcp_tool_use"))),
        (init(), assistant(text(), parent_tool_use_id="t9")),
        (init(), {"type": "system", "subtype": "permission_denied", "tool_name": "Read"}),
        (init(), result(permission_denials=[{"tool_name": "Read"}])),
        (init(), result(modelUsage={"claude-other": {}})),
    ],
)
def test_anything_beyond_tool_free_planning_stops_the_run(
    store: WorkspaceStore, cli: CliDouble, stream: tuple
) -> None:
    cli.configure(stream=stream, hang=True, children=["group"])
    outcome = plan(store, provider(cli), timeout_seconds=10)
    assert (outcome.status, outcome.error) == (RunStatus.FAILED, ErrorCode.POLICY_VIOLATION)
    assert outcome.provider_stopped and not any(map(alive, cli.children))


# Timeout, cancellation and process-tree cleanup

FAMILY = ["group", "own-session", "orphan", "stubborn"]


def assert_all_dead(cli: CliDouble, count: int) -> None:
    assert len(cli.children) == count
    assert [pid for pid in cli.children if alive(pid)] == []


def test_timeout_removes_the_whole_process_tree(store: WorkspaceStore, cli: CliDouble) -> None:
    cli.configure(stream=(init(),), hang=True, children=FAMILY)
    outcome = plan(store, provider(cli), timeout_seconds=2)
    assert (outcome.status, outcome.provider_stopped) == (RunStatus.TIMED_OUT, True)
    assert_all_dead(cli, len(FAMILY))


def test_cancellation_removes_the_whole_process_tree(store: WorkspaceStore, cli: CliDouble) -> None:
    cli.configure(
        stream=(init(), assistant(text())), hang=True, children=FAMILY, ignore_sigterm=True
    )

    async def scenario() -> RunResult:
        cancel = asyncio.Event()

        async def once_running() -> None:
            while len(cli.children) < len(FAMILY):
                await asyncio.sleep(0.01)
            cancel.set()

        watcher = asyncio.create_task(once_running())
        session = planning_session(store)
        runner = Dispatcher(store, [provider(cli)], poll_seconds=0.01)
        outcome = await confirmed_plan(runner, session.id, cancel=cancel)
        await watcher
        return outcome

    outcome = bounded(scenario())
    assert (outcome.status, outcome.provider_stopped) == (RunStatus.CANCELLED, True)
    assert_all_dead(cli, len(FAMILY))


def test_cancelling_the_task_also_cleans_up(store: WorkspaceStore, cli: CliDouble) -> None:
    cli.configure(stream=(init(),), hang=True, children=["group", "own-session"])

    async def scenario() -> None:
        session = planning_session(store)
        task = asyncio.create_task(confirmed_plan(Dispatcher(store, [provider(cli)]), session.id))
        while len(cli.children) < 2:
            await asyncio.sleep(0.01)
        task.cancel()
        await task

    with pytest.raises(asyncio.CancelledError):
        bounded(scenario())
    assert_all_dead(cli, 2)
    assert [run.status for run in store.list_runs()] == [RunStatus.CANCELLED]


def test_leftover_children_are_removed_after_success(store: WorkspaceStore, cli: CliDouble) -> None:
    cli.configure(children=["group", "orphan"])
    outcome = plan(store, provider(cli))
    assert outcome.status is RunStatus.COMPLETED and outcome.provider_stopped
    assert_all_dead(cli, 2)


def test_a_lingering_cli_is_terminated_after_its_result(
    store: WorkspaceStore, cli: CliDouble
) -> None:
    cli.configure(hang=True)
    outcome = plan(store, provider(cli), timeout_seconds=10)
    assert (outcome.status, outcome.text) == (RunStatus.COMPLETED, RENDERED)


def test_outcome_is_delivered_only_after_cleanup(
    cli: CliDouble, tmp_path: Path, workdir: Path
) -> None:
    cli.configure(children=["group"])

    async def scenario() -> None:
        async for item in provider(cli).run(request(workdir)):
            if isinstance(item, ProviderOutcome):
                assert_all_dead(cli, 1)

    bounded(scenario())


@pytest.mark.parametrize("hang", [True, False])
def test_surviving_processes_leave_the_run_unfinished(
    store: WorkspaceStore, cli: CliDouble, monkeypatch: pytest.MonkeyPatch, hang: bool
) -> None:
    cli.configure(children=["group"], hang=hang, stream=(init(),) if hang else SUCCESS)
    adapter = provider(cli, term_grace=0.05, kill_grace=0.1)
    real_kill = os.kill
    session = planning_session(store)

    def unkillable_child(pid: int, signum: int) -> None:
        if pid not in cli.children:
            real_kill(pid, signum)

    monkeypatch.setattr("karusu.providers.process.os.kill", unkillable_child)
    outcome = plan(store, adapter, session, timeout_seconds=2)
    assert outcome.provider_stopped is False
    assert outcome.run.status is RunStatus.RUNNING
    assert (outcome.status, outcome.text) == (RunStatus.FAILED, "")
    assert store.unconfirmed_cleanups() == (outcome.run.id,)
    assert store.run_facts()[outcome.run.id]["cleanup"] == "unconfirmed"
    with pytest.raises(ProviderError, match="blocked"):  # A new dispatcher knows it too.
        plan(store, adapter, session)
    assert any(map(alive, cli.children))
    assert EventKind.RUN_FINISHED not in [event.kind for event in store.list_events()]


def test_unconfirmed_probe_cleanup_is_not_disguised(
    store: WorkspaceStore, cli: CliDouble, monkeypatch: pytest.MonkeyPatch
) -> None:
    adapter = provider(cli)
    ready = status_of(adapter)
    real_terminate = ProcessTree.terminate

    async def status() -> ProviderStatus:
        return ready

    async def survive(self: ProcessTree) -> None:
        await real_terminate(self)
        raise StopUnconfirmed("still running")

    monkeypatch.setattr(adapter, "status", status)
    monkeypatch.setattr(ProcessTree, "terminate", survive)
    outcome = plan(store, adapter)
    assert (outcome.provider_stopped, outcome.run.status) == (False, RunStatus.RUNNING)
    assert cli.runs == []
