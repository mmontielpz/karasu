"""Claude Code behind the provider contract: tool-free planning, confined and native.

The configuration is the one qualified live for one binary (ADR-004): the vendor's own
subscription sign-in in a dedicated directory, no tools, one built-in security plugin, a
sandbox without network and a relay to three vendor hosts. KARUSU never reads a credential
and takes no API key. It is a policy plus a sandbox, not proof of what the vendor does.

Live use is off unless the caller enables it. Nothing is executed before the repository
location, the sandbox, the binary's identity and the sign-in directory have been checked.
No file content or constructor argument exempts an executable or replaces the sandbox.
"""

import asyncio
import hashlib
import json
import os
import re
import shlex
import shutil
import signal
import stat
import sys
import tempfile
import time
from collections.abc import AsyncGenerator, Mapping, Sequence
from contextlib import suppress
from dataclasses import replace
from pathlib import Path

from karusu.domain import ErrorCode, SessionKind
from karusu.providers.claude_code import sandbox
from karusu.providers.claude_code.stream import MODEL, VERSION, StreamParser, StreamStop
from karusu.providers.contract import (
    AuthState,
    Availability,
    Capability,
    CleanupLedger,
    ProviderError,
    ProviderEvent,
    ProviderOutcome,
    ProviderStatus,
    RunRequest,
    StopUnconfirmed,
)
from karusu.providers.planning import FORMAT_INSTRUCTION, check_plan
from karusu.providers.process import ProcessTree
from karusu.providers.residents import PROBE_PREFIX, RUN_PREFIX, residents

PROVIDER_ID = "claude-code"
DISPLAY_NAME = "Claude Code"
VERIFIED_VERSIONS = frozenset({VERSION})
# The exact Linux x86-64 binary qualified live. Another build is another compatibility claim.
QUALIFIED_BINARIES = frozenset({"d8b4eb85b7df544a72d690779048ec5eff60c1475f00cdd4f73d0c473634967b"})

EXECUTABLE_VARIABLE = "KARUSU_CLAUDE_EXECUTABLE"
CONFIG_VARIABLE = "KARUSU_CLAUDE_CONFIG_DIR"
PLANNING_TIMEOUT_SECONDS = 120.0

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
    # Built-in plugins that safe mode does not stop. The security plugin stays enabled.
    "enabledPlugins": {
        f"cc-plugin-{name}@builtin": False for name in ("agents-md", "plugin-authoring", "verbs")
    },
}
_SWITCHES = (
    "--verbose",
    "--restricted",
    "--safe-mode",
    "--strict-mcp-config",
    "--disable-slash-commands",
    "--no-chrome",
    "--no-session-persistence",
)
_OPTIONS = {
    "--output-format": "stream-json",
    "--permission-mode": "default",  # Forced by credential scrubbing, which stays on.
    "--permission-prompts": "none",
    "--tools": "",
    "--disallowedTools": ",".join(DENIED_TOOLS),
    "--settings": json.dumps(SETTINGS, separators=(",", ":")),
    "--model": MODEL,
    "--max-budget-usd": "0.50",  # The CLI's own estimate; not a billing guarantee.
}
REQUIRED_FLAGS = ("--print", *_SWITCHES, *_OPTIONS)

# Nothing else is inherited: no API keys, tokens, endpoint overrides or proxies.
ENVIRONMENT_ALLOWLIST = ("PATH", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE")
FORCED_ENVIRONMENT = {
    "CLAUDE_CODE_RESTRICTED": "1",
    "CLAUDE_CODE_SAFE_MODE": "1",
    "CLAUDE_CODE_DISABLE_AUTO_MEMORY": "1",
    "CLAUDE_CODE_DISABLE_NONESSENTIAL_TRAFFIC": "1",
    "CLAUDE_CODE_SUBPROCESS_ENV_SCRUB": "1",
    "CLAUDE_CODE_MAX_OUTPUT_TOKENS": "4096",
    "CLAUDE_CODE_MAX_RETRIES": "1",
    "ENABLE_TOOL_SEARCH": "false",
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
_CONFIRM_SECONDS = 0.5  # For the independent check, after the process tree is down.


def find_installation(search_path: str | None = None) -> str | None:
    """Where the vendor CLI is on PATH. Nothing is executed and no readiness is implied."""
    return shutil.which("claude", path=search_path)


def default_config_directory(environ: Mapping[str, str]) -> Path:
    """The dedicated directory for the vendor's own sign-in. Never the personal one."""
    if chosen := environ.get(CONFIG_VARIABLE):
        return Path(chosen)
    data = environ.get("XDG_DATA_HOME") or str(Path(environ.get("HOME", "/")) / ".local/share")
    return Path(data) / "karusu" / "claude-config"


def sign_in_command(executable: str, config: Path) -> str:
    return (
        f"mkdir -p -m 700 {shlex.quote(str(config))} && env CLAUDE_CONFIG_DIR="
        f"{shlex.quote(str(config))} {shlex.quote(executable)} auth login --claudeai"
    )


def child_environment(source: Mapping[str, str]) -> dict[str, str]:
    inherited = {name: source[name] for name in ENVIRONMENT_ALLOWLIST if name in source}
    return inherited | FORCED_ENVIRONMENT


def build_arguments() -> list[str]:
    """Arguments after the executable. The prompt travels on stdin, never in the arguments."""
    arguments = ["--print", *_SWITCHES]
    for flag, value in _OPTIONS.items():
        arguments += [flag, value]
    return arguments


def confirm_gone(marker: str, seconds: float = _CONFIRM_SECONDS) -> None:
    """Look again, independently of the process tree. Anything found is killed; unless a look
    finds nothing before the deadline, the stop is unconfirmed.

    Synchronous on purpose: it holds the event loop for as long as it takes, so no
    cancellation, timeout or shutdown can land inside it. Returning is the only proof.
    """
    deadline = time.monotonic() + seconds
    while True:
        try:
            found = residents(marker)
        except OSError as error:
            raise StopUnconfirmed("provider processes could not be examined", marker) from error
        if not found:
            return
        if time.monotonic() >= deadline:
            raise StopUnconfirmed("provider processes are still present", marker)
        for pid in found:
            with suppress(ProcessLookupError, PermissionError):
                os.kill(pid, signal.SIGKILL)
        time.sleep(0.01)


async def _end(tree: ProcessTree | None, marker: str, ledger: CleanupLedger) -> None:
    """Take a sandbox down and prove it empty, or leave it unproved."""
    sound = True
    try:
        if tree is not None:
            await tree.terminate()
    except StopUnconfirmed as error:
        sound = False
        raise StopUnconfirmed(str(error), marker) from error
    finally:
        confirm_gone(marker)  # Runs however `terminate` ended, including cancellation.
        if sound:
            ledger.proved(marker)


def disclosure_summary() -> str:
    """What must be in view before any send: destination, boundaries and restrictions."""
    return (
        "Your subscription and account. The program may retry; no usage or cost cap.\n"
        f"Added: KARUSU's format rules, and {DISPLAY_NAME}'s own context, which KARUSU "
        "does not fully see.\n"
        "KARUSU attaches no repository, file, record or earlier message. No tools."
    )


def disclosure() -> str:
    """The summary and the exact wording. Accurate for the planning path only."""
    return f"{disclosure_summary()}\n\n{disclosure_details()}"


def disclosure_details() -> str:
    return (
        f"Sent through {DISPLAY_NAME}'s own subscription sign-in, which identifies your "
        "account:\n"
        "1. your text, below;\n"
        f'2. added by KARUSU: "{FORMAT_INSTRUCTION}"\n'
        f"3. added by {DISPLAY_NAME} itself: its own instructions and context, such as details "
        "of the environment it runs in. KARUSU does not see or control all of it.\n"
        "Your repository is not mounted in the sandbox, and KARUSU attaches no file, record or "
        "earlier message. Whatever you type or paste is sent.\n"
        "Uses your subscription. The program may retry. No usage or cost cap is guaranteed."
    )


def configuration_digest() -> str:
    """Identifies the arguments and forced environment of this configuration."""
    value = json.dumps([build_arguments(), FORCED_ENVIRONMENT], sort_keys=True)
    return hashlib.sha256(value.encode()).hexdigest()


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
    return "\n\n".join([*parts, FORMAT_INSTRUCTION])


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
    requires_confirmation = True  # No live run is recorded or started without one.

    def __init__(
        self,
        executable: str | None = None,
        *,
        enabled: bool = False,
        repository: Path | str | None = None,
        environ: Mapping[str, str] | None = None,
        config_directory: Path | None = None,
        managed_paths: Sequence[str] = MANAGED_PATHS,
        probe_timeout: float = 5.0,
        exit_grace: float = 0.75,
        term_grace: float = 0.5,
        kill_grace: float = 0.75,
    ) -> None:
        self._enabled = enabled
        self._repository = None if repository is None else Path(repository).resolve()
        self._environ = dict(os.environ if environ is None else environ)
        self._executable = executable or self._environ.get(EXECUTABLE_VARIABLE)
        self.config_directory = config_directory or default_config_directory(self._environ)
        self._managed_paths = tuple(managed_paths)
        self._probe_timeout = probe_timeout
        self._exit_grace = exit_grace
        self._graces = {"term_grace": term_grace, "kill_grace": kill_grace}
        self._identity: dict[str, str] = {}  # As established by the latest readiness check.

    def disclosure(self) -> str:
        return disclosure()

    def disclosure_parts(self) -> tuple[str, str]:
        """The part always in view, and the exact wording behind it."""
        return disclosure_summary(), disclosure_details()

    def payload(self, instruction: str) -> str:
        """Exactly what is written to the CLI for a request that carries only this text."""
        return "\n\n".join([instruction, FORMAT_INSTRUCTION])

    def identity(self) -> dict[str, str]:
        return dict(self._identity)

    def sign_in_instruction(self) -> str:
        """The vendor's sign-in command, only for an executable that passes every check."""
        try:
            executable = self._locate()
            self._identify(executable)
        except ProviderError:
            return ""
        return sign_in_command(str(executable), self.config_directory)

    async def status(self) -> ProviderStatus:
        """Runs only `--version`, `--help` and `auth status`, without network."""
        self._identity = {}
        try:
            executable, digest = await self._admit()
            version = await self._check_cli(executable)
            auth = await self._auth_state(executable)
        except StopUnconfirmed:
            raise  # A cleanup failure is never reported as mere unavailability.
        except ProviderError as error:
            return ProviderStatus(
                provider=PROVIDER_ID, availability=Availability.UNAVAILABLE, detail=str(error)
            )
        ready = auth is AuthState.AUTHENTICATED
        if ready:
            self._identity = {
                "model": MODEL,
                "cli_version": version,
                "binary_sha256": digest,
                "config_sha256": configuration_digest(),
            }
        return ProviderStatus(
            provider=PROVIDER_ID,
            availability=Availability.AVAILABLE if ready else Availability.UNAVAILABLE,
            auth=auth,
            capabilities=frozenset(
                {Capability.PLANNING, Capability.PERMISSION_CONTROL, Capability.USAGE_REPORTING}
                if ready
                else ()
            ),
            detail=f"{version}: subscription sign-in, planning without tools"
            if ready
            else f"{version}: sign in with the vendor CLI (subscription)",
        )

    async def run(
        self, request: RunRequest
    ) -> AsyncGenerator[ProviderEvent | ProviderOutcome, None]:
        if request.kind is not SessionKind.PLANNING or request.permissions:
            raise ProviderError(
                ErrorCode.UNSUPPORTED_CAPABILITY, "only tool-free planning is supported"
            )
        if request.continue_from is not None:
            raise ProviderError(ErrorCode.CONTINUATION_UNAVAILABLE, "sessions are not kept")
        observed = request.observed
        observed["provider_name"] = DISPLAY_NAME
        observed["config_sha256"] = configuration_digest()
        executable, observed["binary_sha256"] = await self._admit()
        if Path(request.workspace_root).resolve() != self._repository:
            raise ProviderError(ErrorCode.UNAVAILABLE, "the request is for another repository")
        ledger = request.ledger
        # Again: it may have changed since `status`.
        version = await self._check_cli(executable, ledger)
        if await self._auth_state(executable, ledger) is not AuthState.AUTHENTICATED:
            raise ProviderError(ErrorCode.UNAUTHENTICATED, "no subscription sign-in")
        prompt = build_prompt(request)
        if request.confirmed:
            current = {
                "model": MODEL,
                "cli_version": version,
                "binary_sha256": observed["binary_sha256"],
                "config_sha256": observed["config_sha256"],
                "payload_sha256": hashlib.sha256(prompt.encode()).hexdigest(),
            }
            if current != dict(request.confirmed):
                raise ProviderError(
                    ErrorCode.UNAVAILABLE, "this differs from what was confirmed; not sent"
                )
        parser = StreamParser()
        # Only this run's own temporary directory is created and removed here.
        with tempfile.TemporaryDirectory(prefix=RUN_PREFIX) as base:
            work, relay_directory = Path(base) / "work", Path(base) / "relay"
            work.mkdir()
            relay_directory.mkdir()
            relay = await sandbox.start_relay(relay_directory, self._dial)
            tree = None
            decided: float | None = None  # When this adapter chose to stop the processes.
            tasks: list[asyncio.Task] = []
            try:
                argv = self._command(
                    executable,
                    build_arguments(),
                    child_environment(self._environ),
                    config=self.config_directory,
                    work=work,
                    relay=relay_directory,
                )
                ledger.opening(Path(base).name)  # Before anything can start in it.
                try:
                    tree = await ProcessTree.spawn(
                        argv,
                        cwd=str(work),
                        env=child_environment(self._environ),
                        line_limit=MAX_LINE_BYTES,
                        **self._graces,
                    )
                except OSError as error:
                    raise ProviderError(
                        ErrorCode.UNAVAILABLE, "the CLI could not be started"
                    ) from error
                tasks = [
                    asyncio.create_task(_feed(tree.process.stdin, prompt.encode())),
                    asyncio.create_task(_discard(tree.process.stderr)),  # Never stored.
                ]
                loop = asyncio.get_running_loop()
                deadline = loop.time() + request.timeout_seconds + _DEADLINE_SLACK
                received = 0
                while parser.outcome is None:
                    try:
                        async with asyncio.timeout_at(deadline):
                            line = await tree.process.stdout.readline()
                    except TimeoutError as error:
                        raise ProviderError(
                            ErrorCode.PROVIDER_FAILURE, "CLI gave no result"
                        ) from error
                    except ValueError as error:  # A single line over the limit.
                        raise ProviderError(ErrorCode.PROTOCOL_ERROR, "line too long") from error
                    if not line:
                        break
                    received += len(line)
                    if received > MAX_STREAM_BYTES:
                        raise ProviderError(ErrorCode.PROTOCOL_ERROR, "stream too large")
                    try:
                        parser.feed(line)  # Text is withheld until the reply is validated.
                    finally:
                        observed.update(parser.identity)
                        observed["reply_bytes"] = parser.reply_bytes
                decided = loop.time()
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
                if outcome.error is None:
                    observed["reply_bytes"] = len(outcome.text.encode("utf-8", errors="replace"))
                    check = check_plan(outcome.text)
                    if check.text is None:
                        observed["reason"] = check.reason
                        if check.shape:
                            observed["reply_shape"] = check.shape
                        outcome = replace(outcome, text="", error=ErrorCode.PROTOCOL_ERROR)
                    else:
                        observed["reply_shape"] = check.shape
                        outcome = replace(outcome, text=check.text)
            except StreamStop as stop:
                observed["reason"] = stop.reason
                raise
            finally:
                loop = asyncio.get_running_loop()
                decided = loop.time() if decided is None else decided
                for task in tasks:
                    task.cancel()
                try:
                    await _end(tree, Path(base).name, ledger)  # First: nothing may skip it.
                    await asyncio.gather(*tasks, return_exceptions=True)
                finally:
                    relay.close()  # Even when processes could not be confirmed stopped.
                    observed["cleanup_ms"] = int((loop.time() - decided) * 1000)
        yield outcome  # Only once no process remains.

    async def _admit(self) -> tuple[Path, str]:
        """The one gate for readiness and execution. Nothing runs until all of it holds."""
        executable = self._locate()
        digest = await asyncio.to_thread(self._identify, executable)  # Never remembered.
        self._require_config()
        return executable, digest

    def _locate(self) -> Path:
        """Find the executable, and keep it and the sign-in apart from the repository."""
        if not self._enabled:
            raise ProviderError(ErrorCode.UNAVAILABLE, "live planning is disabled")
        if sys.platform != "linux":
            raise ProviderError(ErrorCode.UNAVAILABLE, "only Linux is supported")
        repository = self._repository
        if repository is None or not repository.is_dir():
            raise ProviderError(ErrorCode.UNAVAILABLE, "the repository location is not known")
        found = self._executable or shutil.which("claude", path=self._environ.get("PATH", ""))
        if not found or not os.path.isabs(found):
            raise ProviderError(ErrorCode.UNAVAILABLE, "Claude Code CLI not found")
        path = Path(found).resolve()
        if not path.is_file() or not os.access(path, os.X_OK):
            raise ProviderError(ErrorCode.UNAVAILABLE, "Claude Code CLI is not executable")
        if path.is_relative_to(repository) or Path(found).is_relative_to(repository):
            raise ProviderError(ErrorCode.UNAVAILABLE, "refusing an executable from the repository")
        config = self.config_directory.resolve()
        if config.is_relative_to(repository) or repository.is_relative_to(config):
            raise ProviderError(
                ErrorCode.UNAUTHENTICATED,
                "the sign-in directory and the repository must be separate",
            )
        return path

    def _identify(self, executable: Path) -> str:
        """Require the sandbox and the qualified binary. Unreadable means unidentified."""
        if not os.access(sandbox.BUBBLEWRAP, os.X_OK):
            raise ProviderError(ErrorCode.UNAVAILABLE, "the required sandbox is not available")
        try:
            with executable.open("rb") as stream:
                digest = hashlib.file_digest(stream, "sha256").hexdigest()
        except OSError as error:
            raise ProviderError(ErrorCode.UNAVAILABLE, "the CLI could not be identified") from error
        if digest not in QUALIFIED_BINARIES:
            raise ProviderError(
                ErrorCode.UNSUPPORTED_CAPABILITY,
                f"this CLI binary is not the qualified {VERSION} build",
            )
        return digest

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
        return sandbox.command(
            executable, arguments, environment, config=config, work=work, relay=relay
        )

    async def _dial(self, host: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        return await sandbox.dial_public(host)

    def _require_config(self) -> None:
        """Hygiene of the directory itself. Nothing inside it is ever examined."""
        path = self.config_directory
        refuse = ErrorCode.UNAUTHENTICATED
        try:
            info = os.lstat(path)
        except OSError as error:
            raise ProviderError(refuse, "no dedicated sign-in directory yet") from error
        home = Path(self._environ.get("HOME", "/"))
        if (
            not path.is_absolute()
            or os.path.realpath(path) != str(path)
            or not stat.S_ISDIR(info.st_mode)
            or info.st_uid != os.getuid()
            or info.st_mode & 0o777 != 0o700
            or path == home
            or path.is_relative_to(home / ".claude")
        ):
            raise ProviderError(
                refuse, "the sign-in directory must be yours, mode 0700, and dedicated"
            )

    async def _check_cli(self, executable: Path, ledger: CleanupLedger | None = None) -> str:
        """The version must be a verified one and its help must list every flag used."""
        output = await self._probe(executable, "--version", ledger=ledger)
        match = re.match(r"(\d+\.\d+\.\d+) \(Claude Code\)", output)
        if match is None:
            raise ProviderError(ErrorCode.UNSUPPORTED_CAPABILITY, "unrecognised CLI version")
        version = match.group(1)
        if version not in VERIFIED_VERSIONS:
            raise ProviderError(
                ErrorCode.UNSUPPORTED_CAPABILITY, f"version {version} is not verified"
            )
        usage = await self._probe(executable, "--help", ledger=ledger)
        missing = [
            flag for flag in REQUIRED_FLAGS if not re.search(rf"(?<![\w-]){flag}(?![\w-])", usage)
        ]
        if missing or '"manual"' not in usage or '"none"' not in usage:
            raise ProviderError(
                ErrorCode.UNSUPPORTED_CAPABILITY,
                f"CLI lacks required options: {' '.join(missing)}"[:200],
            )
        if any(os.path.lexists(path) for path in self._managed_paths):
            raise ProviderError(
                ErrorCode.UNSUPPORTED_CAPABILITY, "managed policy settings are present"
            )
        return version

    async def _auth_state(self, executable: Path, ledger: CleanupLedger | None = None) -> AuthState:
        """Three fields of the CLI's own report; identity fields are dropped immediately."""
        try:
            report = json.loads(
                await self._probe(executable, "auth", "status", "--json", ledger=ledger)
            )
            logged_in = report.get("loggedIn")
            native = (report.get("authMethod"), report.get("apiProvider")) == (
                "claude.ai",
                "firstParty",
            )
        except StopUnconfirmed:
            raise
        except (ProviderError, ValueError, AttributeError, RecursionError):
            return AuthState.UNKNOWN
        if logged_in is True and native:
            return AuthState.AUTHENTICATED
        return AuthState.UNAUTHENTICATED if logged_in in (True, False) else AuthState.UNKNOWN

    async def _probe(
        self, executable: Path, *arguments: str, ledger: CleanupLedger | None = None
    ) -> str:
        """Run an informational command in an empty directory and return its output."""
        ledger = ledger or CleanupLedger()  # A failure is raised either way.
        with tempfile.TemporaryDirectory(prefix=PROBE_PREFIX) as directory:
            marker = Path(directory).name
            ledger.opening(marker)
            tree = errors = None
            try:
                try:
                    tree = await ProcessTree.spawn(
                        self._command(
                            executable,
                            list(arguments),
                            child_environment(self._environ),
                            config=self.config_directory,
                            work=Path(directory),
                            relay=None,
                        ),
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
                                raise ProviderError(
                                    ErrorCode.PROTOCOL_ERROR, "CLI output too large"
                                )
                        await tree.exit_code(self._probe_timeout)
                except TimeoutError as error:
                    raise ProviderError(ErrorCode.UNAVAILABLE, "the CLI did not answer") from error
            finally:  # However starting or reading ended, including cancellation.
                if errors is not None:
                    errors.cancel()
                try:
                    await _end(tree, marker, ledger)  # `StopUnconfirmed` reaches the caller.
                finally:
                    if errors is not None:
                        await asyncio.gather(errors, return_exceptions=True)
        return output.decode("utf-8", errors="replace")
