"""Claude Code behind the provider contract: read-only planning, live dispatch disabled.

The tool policy below is built from the CLI's help and public documentation. It has not been
observed on a live run, so this adapter launches only offline test doubles. It is a policy
enforced by the vendor tool, not operating-system isolation.
"""

import asyncio
import json
import os
import re
import shutil
import sys
import tempfile
from collections.abc import AsyncGenerator, Mapping, Sequence
from contextlib import suppress
from dataclasses import replace
from pathlib import Path

from karusu.domain import ErrorCode, SessionKind
from karusu.providers.claude_code.stream import READ_ONLY_TOOLS, StreamParser, is_session_id
from karusu.providers.contract import (
    AuthState,
    Availability,
    Capability,
    ProviderError,
    ProviderEvent,
    ProviderOutcome,
    ProviderStatus,
    RunRequest,
)
from karusu.providers.process import ProcessTree

PROVIDER_ID = "claude-code"
VERIFIED_VERSIONS = frozenset({"2.1.332"})

# Changing this is a deliberate act for a mission that has qualified the policy on a live CLI.
LIVE_DISPATCH_QUALIFIED = False
OFFLINE_DOUBLE_MARKER = b"\n# karusu-offline-double\n"

DENIED_TOOLS = (
    "Bash",
    "Edit",
    "Write",
    "NotebookEdit",
    "Agent",
    "WebFetch",
    "WebSearch",
    "mcp__*",
)
SETTINGS = {
    "disableAllHooks": True,
    "permissions": {
        "blockReadsOutsideWorkingDirectories": True,
        "deny": ["Read(**/.env)", "Read(**/.env.*)", "Read(**/*.pem)", "Read(**/*.key)"],
    },
}
_SWITCHES = (
    "--verbose",
    "--restricted",
    "--safe-mode",
    "--strict-mcp-config",
    "--disable-slash-commands",
    "--no-chrome",
)
_OPTIONS = {
    "--output-format": "stream-json",
    "--permission-mode": "dontAsk",
    "--permission-prompts": "none",
    "--tools": ",".join(READ_ONLY_TOOLS),
    "--disallowedTools": ",".join(DENIED_TOOLS),
    "--settings": json.dumps(SETTINGS, separators=(",", ":")),
}
REQUIRED_FLAGS = ("--print", "--resume", *_SWITCHES, *_OPTIONS)

# Nothing else is inherited: no API keys, tokens, endpoint overrides or proxies.
ENVIRONMENT_ALLOWLIST = (
    "PATH",
    "HOME",
    "USER",
    "LOGNAME",
    "LANG",
    "LC_ALL",
    "LC_CTYPE",
    "TMPDIR",
    "XDG_CONFIG_HOME",
    "XDG_DATA_HOME",
    "XDG_CACHE_HOME",
    "XDG_RUNTIME_DIR",
    "CLAUDE_CONFIG_DIR",
)
FORCED_ENVIRONMENT = {
    "CLAUDE_CODE_RESTRICTED": "1",
    "CLAUDE_CODE_SAFE_MODE": "1",
    "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    "CLAUDE_CODE_SUBPROCESS_ENV_SCRUB": "1",
    "DISABLE_UPDATES": "1",
    "DISABLE_AUTOUPDATER": "1",
    "DISABLE_TELEMETRY": "1",
    "DISABLE_ERROR_REPORTING": "1",
}
# Administrator policy overrides these flags and may run commands, so its presence is refused.
MANAGED_PATHS = (
    "/etc/claude-code/managed-settings.json",
    "/etc/claude-code/managed-settings.d",
    "/etc/claude-code/managed-mcp.json",
)

MAX_LINE_BYTES = 8 * 1024 * 1024
MAX_STREAM_BYTES = 64 * 1024 * 1024
MAX_PROBE_BYTES = 256 * 1024
_DEADLINE_SLACK = 5.0  # The dispatcher enforces the real timeout; this is a backstop.


def find_installation(search_path: str | None = None) -> str | None:
    """Where the vendor CLI is on PATH. Nothing is executed and no readiness is implied."""
    return shutil.which("claude", path=search_path)


def child_environment(source: Mapping[str, str]) -> dict[str, str]:
    inherited = {name: source[name] for name in ENVIRONMENT_ALLOWLIST if name in source}
    return inherited | FORCED_ENVIRONMENT


def build_arguments(continue_from: str | None = None) -> list[str]:
    """Arguments after the executable. The prompt travels on stdin, never in the arguments."""
    if continue_from is not None and not is_session_id(continue_from):
        raise ProviderError(ErrorCode.CONTINUATION_UNAVAILABLE, "invalid session identifier")
    arguments = ["--print", *_SWITCHES]
    for flag, value in _OPTIONS.items():
        arguments += [flag, value]
    if continue_from is not None:
        arguments += ["--resume", continue_from]
    return arguments


def build_prompt(request: RunRequest) -> str:
    parts = [request.instruction]
    if request.briefs:
        parts.append("Handover notes:\n" + "\n".join(f"- {brief}" for brief in request.briefs))
    if request.context:
        lines = [
            f"- {entry.kind}: {entry.text}" + (f" (file: {entry.path})" if entry.path else "")
            for entry in request.context
        ]
        parts.append("Referenced records:\n" + "\n".join(lines))
    return "\n\n".join(parts)


def _is_offline_double(executable: Path) -> bool:
    """A guard against accidental live launches, not a defence against deliberate ones."""
    try:
        with executable.open("rb") as stream:
            return OFFLINE_DOUBLE_MARKER in stream.read(512)
    except OSError:
        return False


async def _discard(stream: asyncio.StreamReader) -> None:
    while await stream.read(64 * 1024):
        pass


async def _feed(stream: asyncio.StreamWriter, data: bytes) -> None:
    with suppress(BrokenPipeError, ConnectionResetError):
        stream.write(data)
        await stream.drain()
    stream.close()


class ClaudeCodeProvider:
    provider_id = PROVIDER_ID

    def __init__(
        self,
        executable: str | None = None,
        *,
        environ: Mapping[str, str] | None = None,
        managed_paths: Sequence[str] = MANAGED_PATHS,
        probe_timeout: float = 5.0,
        exit_grace: float = 2.0,
        term_grace: float = 1.0,
        kill_grace: float = 1.0,
    ) -> None:
        self._executable = executable
        self._environ = dict(os.environ if environ is None else environ)
        self._managed_paths = tuple(managed_paths)
        self._probe_timeout = probe_timeout
        self._exit_grace = exit_grace
        self._graces = {"term_grace": term_grace, "kill_grace": kill_grace}

    async def status(self) -> ProviderStatus:
        """Runs only `--version`, `--help` and `auth status`: never a model request."""
        try:
            executable = self._resolve()
            version = await self._check_cli(executable)
        except ProviderError as error:
            return ProviderStatus(
                provider=PROVIDER_ID, availability=Availability.UNAVAILABLE, detail=str(error)
            )
        auth = await self._auth_state(executable)
        if not (LIVE_DISPATCH_QUALIFIED or _is_offline_double(executable)):
            return ProviderStatus(
                provider=PROVIDER_ID,
                availability=Availability.UNAVAILABLE,
                auth=auth,
                detail=f"{version} found; live dispatch is disabled",
            )
        return ProviderStatus(
            provider=PROVIDER_ID,
            availability=Availability.AVAILABLE,
            auth=auth,
            capabilities=frozenset(
                {
                    Capability.PLANNING,
                    Capability.PERMISSION_CONTROL,
                    Capability.SESSION_CONTINUATION,
                    Capability.USAGE_REPORTING,
                }
            ),
            detail=f"{version}: read-only planning",
        )

    async def run(
        self, request: RunRequest
    ) -> AsyncGenerator[ProviderEvent | ProviderOutcome, None]:
        if request.kind is not SessionKind.PLANNING or request.permissions:
            raise ProviderError(
                ErrorCode.UNSUPPORTED_CAPABILITY, "only read-only planning is supported"
            )
        arguments = build_arguments(request.continue_from)
        executable = self._resolve()
        workspace = Path(request.workspace_root).resolve()
        if not workspace.is_dir():
            raise ProviderError(ErrorCode.UNAVAILABLE, "workspace directory does not exist")
        if executable.is_relative_to(workspace):
            raise ProviderError(ErrorCode.UNAVAILABLE, "refusing an executable from the workspace")
        if not (LIVE_DISPATCH_QUALIFIED or _is_offline_double(executable)):
            raise ProviderError(ErrorCode.UNAVAILABLE, "live dispatch is disabled")
        await self._check_cli(executable)  # Again: the CLI may have changed since `status`.
        try:
            tree = await ProcessTree.spawn(
                [str(executable), *arguments],
                cwd=str(workspace),
                env=child_environment(self._environ),
                line_limit=MAX_LINE_BYTES,
                **self._graces,
            )
        except OSError as error:
            raise ProviderError(ErrorCode.UNAVAILABLE, "the CLI could not be started") from error

        parser = StreamParser(resumed=request.continue_from)
        tasks = [
            asyncio.create_task(_feed(tree.process.stdin, build_prompt(request).encode())),
            asyncio.create_task(_discard(tree.process.stderr)),  # Never surfaced or stored.
        ]
        try:
            loop = asyncio.get_running_loop()
            deadline = loop.time() + request.timeout_seconds + _DEADLINE_SLACK
            received = 0
            while parser.outcome is None:
                try:
                    async with asyncio.timeout_at(deadline):
                        line = await tree.process.stdout.readline()
                except TimeoutError as error:
                    raise ProviderError(ErrorCode.PROVIDER_FAILURE, "CLI gave no result") from error
                except ValueError as error:  # A single line over the limit.
                    raise ProviderError(ErrorCode.PROTOCOL_ERROR, "line too long") from error
                if not line:
                    break
                received += len(line)
                if received > MAX_STREAM_BYTES:
                    raise ProviderError(ErrorCode.PROTOCOL_ERROR, "stream too large")
                for event in parser.feed(line):
                    yield event
            tree.members()  # Note descendants while their parents may still be alive.
            tasks.append(asyncio.create_task(_discard(tree.process.stdout)))
            code = await tree.exit_code(self._exit_grace)
            outcome = parser.outcome
            if outcome is None:
                raise ProviderError(
                    ErrorCode.PROVIDER_FAILURE if code else ErrorCode.PROTOCOL_ERROR,
                    "stream ended without a result",
                )
            # A CLI that lingers is terminated below; one that exits badly did not succeed.
            if code not in (0, None) and outcome.error is None:
                outcome = replace(outcome, text="", error=ErrorCode.PROVIDER_FAILURE)
        finally:
            for task in tasks:
                task.cancel()
            await tree.terminate()  # First: nothing may delay or skip it.
            await asyncio.gather(*tasks, return_exceptions=True)
        yield outcome  # Only once no process remains.

    def _resolve(self) -> Path:
        if sys.platform != "linux":
            raise ProviderError(ErrorCode.UNAVAILABLE, "only Linux is supported")
        found = self._executable or shutil.which("claude", path=self._environ.get("PATH", ""))
        if not found or not os.path.isabs(found):
            raise ProviderError(ErrorCode.UNAVAILABLE, "Claude Code CLI not found")
        path = Path(found).resolve()
        if not path.is_file() or not os.access(path, os.X_OK):
            raise ProviderError(ErrorCode.UNAVAILABLE, "Claude Code CLI is not executable")
        return path

    async def _check_cli(self, executable: Path) -> str:
        """The version must be a verified one and its help must list every flag used."""
        output = await self._probe(executable, "--version")
        match = re.match(r"(\d+\.\d+\.\d+) \(Claude Code\)", output)
        if match is None:
            raise ProviderError(ErrorCode.UNSUPPORTED_CAPABILITY, "unrecognised CLI version")
        version = match.group(1)
        if version not in VERIFIED_VERSIONS:
            raise ProviderError(
                ErrorCode.UNSUPPORTED_CAPABILITY, f"version {version} is not verified"
            )
        usage = await self._probe(executable, "--help")
        missing = [
            flag for flag in REQUIRED_FLAGS if not re.search(rf"(?<![\w-]){flag}(?![\w-])", usage)
        ]
        if missing or '"dontAsk"' not in usage or '"none"' not in usage:
            raise ProviderError(
                ErrorCode.UNSUPPORTED_CAPABILITY,
                f"CLI lacks required options: {' '.join(missing)}"[:200],
            )
        if any(os.path.lexists(path) for path in self._managed_paths):
            raise ProviderError(
                ErrorCode.UNSUPPORTED_CAPABILITY, "managed policy settings are present"
            )
        return version

    async def _auth_state(self, executable: Path) -> AuthState:
        """Only the `loggedIn` flag is read; identity fields are dropped immediately."""
        try:
            report = json.loads(await self._probe(executable, "auth", "status", "--json"))
            logged_in = report.get("loggedIn")
        except (ProviderError, ValueError, AttributeError, RecursionError):
            return AuthState.UNKNOWN
        if logged_in is True:
            return AuthState.AUTHENTICATED
        return AuthState.UNAUTHENTICATED if logged_in is False else AuthState.UNKNOWN

    async def _probe(self, executable: Path, *arguments: str) -> str:
        """Run an informational command in an empty directory and return its output."""
        with tempfile.TemporaryDirectory(prefix="karusu-probe-") as directory:
            try:
                tree = await ProcessTree.spawn(
                    [str(executable), *arguments],
                    cwd=directory,
                    env=child_environment(self._environ),
                    **self._graces,
                )
            except OSError as error:
                raise ProviderError(ErrorCode.UNAVAILABLE, "the CLI could not run") from error
            errors = asyncio.create_task(_discard(tree.process.stderr))
            try:
                tree.process.stdin.close()
                output = b""
                async with asyncio.timeout(self._probe_timeout):
                    while chunk := await tree.process.stdout.read(64 * 1024):
                        output += chunk
                        if len(output) > MAX_PROBE_BYTES:
                            raise ProviderError(ErrorCode.PROTOCOL_ERROR, "CLI output too large")
                    await tree.exit_code(self._probe_timeout)
            except TimeoutError as error:
                raise ProviderError(ErrorCode.UNAVAILABLE, "the CLI did not answer") from error
            finally:
                errors.cancel()
                await tree.terminate()  # `StopUnconfirmed` must reach the dispatcher as itself.
                await asyncio.gather(errors, return_exceptions=True)
        return output.decode("utf-8", errors="replace")
