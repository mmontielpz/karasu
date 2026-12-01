"""Codex CLI behind the provider contract: tool-free planning, confined and native.

Uses the vendor's own ChatGPT subscription sign-in in a dedicated CODEX_HOME directory,
KARUSU's bubblewrap sandbox with no network and a host-allowlisted HTTPS relay, and
read-only/tool-disabled flags. KARUSU never reads a credential and takes no API key.

Live use is disabled by default and no binary digest is qualified until a separately
authorized live qualification passes.
"""

import asyncio
import hashlib
import json
import os
import re
import shlex
import shutil
import stat
import sys
import tempfile
from collections.abc import AsyncGenerator, Mapping
from contextlib import suppress
from dataclasses import replace
from pathlib import Path

from karusu.domain import ErrorCode, SessionKind
from karusu.providers import sandbox
from karusu.providers.codex.stream import MODEL, VERSION, StreamParser, StreamStop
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
from karusu.providers.residents import PROBE_PREFIX, RUN_PREFIX

PROVIDER_ID = "codex"
DISPLAY_NAME = "Codex"
VERIFIED_VERSIONS = frozenset({VERSION})
# Empty until a separately authorized live qualification pins an exact Linux x86-64 binary.
QUALIFIED_BINARIES: frozenset[str] = frozenset()

BINARY_MOUNT = "/opt/codex/codex"
CONFIG_ENV = "CODEX_HOME"
ALLOWED_HOSTS = ("api.openai.com", "chatgpt.com", "auth.openai.com")

EXECUTABLE_VARIABLE = "KARUSU_CODEX_EXECUTABLE"
CONFIG_VARIABLE = "KARUSU_CODEX_HOME"
PLANNING_TIMEOUT_SECONDS = 120.0

DISABLED_FEATURES = (
    "shell_tool",
    "unified_exec",
    "multi_agent",
    "view_image",
    "sleep_tool",
    "skill_search",
)
REQUIRED_FLAGS = (
    "--json",
    "--ephemeral",
    "--ignore-user-config",
    "--ignore-rules",
    "--skip-git-repo-check",
    "--sandbox",
    "--config",
    "--disable",
)

# Nothing else is inherited: no API keys, tokens, endpoint overrides or proxies.
ENVIRONMENT_ALLOWLIST = ("PATH", "USER", "LOGNAME", "LANG", "LC_ALL", "LC_CTYPE")
FORCED_ENVIRONMENT = {
    "CODEX_DISABLE_TELEMETRY": "1",
    "NO_COLOR": "1",
}

MAX_LINE_BYTES = 8 * 1024 * 1024
MAX_STREAM_BYTES = 64 * 1024 * 1024
MAX_PROBE_BYTES = 256 * 1024
_DEADLINE_SLACK = 5.0


def find_installation(search_path: str | None = None) -> str | None:
    """Where the vendor CLI is on PATH. Nothing is executed and no readiness is implied."""
    return shutil.which("codex", path=search_path)


def default_config_directory(environ: Mapping[str, str]) -> Path:
    """The dedicated directory for the vendor's own sign-in. Never the personal ~/.codex."""
    if chosen := environ.get(CONFIG_VARIABLE):
        return Path(chosen)
    data = environ.get("XDG_DATA_HOME") or str(Path(environ.get("HOME", "/")) / ".local/share")
    return Path(data) / "karusu" / "codex-home"


def sign_in_command(executable: str, config: Path) -> str:
    return (
        f"mkdir -p -m 700 {shlex.quote(str(config))} && env CODEX_HOME="
        f"{shlex.quote(str(config))} {shlex.quote(executable)} login"
    )


def child_environment(source: Mapping[str, str]) -> dict[str, str]:
    inherited = {name: source[name] for name in ENVIRONMENT_ALLOWLIST if name in source}
    return inherited | FORCED_ENVIRONMENT


def build_arguments() -> list[str]:
    """Arguments after the executable. Prompt travels on stdin via `-`, never in argv."""
    arguments = [
        "exec",
        "--json",
        "--ephemeral",
        "--ignore-user-config",
        "--ignore-rules",
        "--skip-git-repo-check",
        "-s",
        "read-only",
        "-c",
        'approval_policy="never"',
    ]
    for feature in DISABLED_FEATURES:
        arguments += ["--disable", feature]
    arguments.append("-")
    return arguments


def disclosure_summary() -> str:
    """What must be in view before any send: destination, boundaries and restrictions."""
    return (
        "Your subscription and account. The program may retry; no usage or cost cap.\n"
        f"Added: KARUSU's format rules, and {DISPLAY_NAME}'s own context, which KARUSU "
        "does not fully see.\n"
        "KARUSU attaches no repository, file, record or earlier message. No tools."
    )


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


def disclosure() -> str:
    return f"{disclosure_summary()}\n\n{disclosure_details()}"


def configuration_digest() -> str:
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


class CodexProvider:
    provider_id = PROVIDER_ID
    requires_confirmation = True

    def __init__(
        self,
        executable: str | None = None,
        *,
        enabled: bool = False,
        repository: Path | str | None = None,
        environ: Mapping[str, str] | None = None,
        config_directory: Path | None = None,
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
        self._probe_timeout = probe_timeout
        self._exit_grace = exit_grace
        self._graces = {"term_grace": term_grace, "kill_grace": kill_grace}
        self._identity: dict[str, str] = {}

    def disclosure(self) -> str:
        return disclosure()

    def disclosure_parts(self) -> tuple[str, str]:
        return disclosure_summary(), disclosure_details()

    def payload(self, instruction: str) -> str:
        return "\n\n".join([instruction, FORMAT_INSTRUCTION])

    def identity(self) -> dict[str, str]:
        return dict(self._identity)

    def sign_in_instruction(self) -> str:
        try:
            executable = self._locate()
            self._identify(executable)
        except ProviderError:
            return ""
        return sign_in_command(str(executable), self.config_directory)

    async def status(self) -> ProviderStatus:
        """Runs only `--version`, `exec --help` and `login status`, without network."""
        self._identity = {}
        try:
            executable, digest = await self._admit()
            version = await self._check_cli(executable)
            auth = await self._auth_state(executable)
        except StopUnconfirmed:
            raise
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
        with tempfile.TemporaryDirectory(prefix=RUN_PREFIX) as base:
            work, relay_directory = Path(base) / "work", Path(base) / "relay"
            work.mkdir()
            relay_directory.mkdir()
            relay = await sandbox.start_relay(relay_directory, ALLOWED_HOSTS, dial=self._dial)
            tree = None
            decided: float | None = None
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
                ledger.opening(Path(base).name)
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
                    asyncio.create_task(_discard(tree.process.stderr)),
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
                    except ValueError as error:
                        raise ProviderError(ErrorCode.PROTOCOL_ERROR, "line too long") from error
                    if not line:
                        break
                    received += len(line)
                    if received > MAX_STREAM_BYTES:
                        raise ProviderError(ErrorCode.PROTOCOL_ERROR, "stream too large")
                    try:
                        parser.feed(line)
                    finally:
                        observed.update(parser.identity)
                        observed.update(parser.extra_usage)
                        observed["reply_bytes"] = parser.reply_bytes
                decided = loop.time()
                tree.members()
                tasks.append(asyncio.create_task(_discard(tree.process.stdout)))
                code = await tree.exit_code(self._exit_grace)
                outcome = parser.outcome
                if outcome is None:
                    raise ProviderError(
                        ErrorCode.PROVIDER_FAILURE if code else ErrorCode.PROTOCOL_ERROR,
                        "stream ended without a result",
                    )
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
                    await sandbox.end_sandbox(tree, Path(base).name, ledger)
                    await asyncio.gather(*tasks, return_exceptions=True)
                finally:
                    relay.close()
                    observed["cleanup_ms"] = int((loop.time() - decided) * 1000)
        yield outcome

    async def _admit(self) -> tuple[Path, str]:
        executable = self._locate()
        digest = await asyncio.to_thread(self._identify, executable)
        self._require_config()
        return executable, digest

    def _locate(self) -> Path:
        if not self._enabled:
            raise ProviderError(ErrorCode.UNAVAILABLE, "live planning is disabled")
        if sys.platform != "linux":
            raise ProviderError(ErrorCode.UNAVAILABLE, "only Linux is supported")
        repository = self._repository
        if repository is None or not repository.is_dir():
            raise ProviderError(ErrorCode.UNAVAILABLE, "the repository location is not known")
        found = self._executable or shutil.which("codex", path=self._environ.get("PATH", ""))
        if not found or not os.path.isabs(found):
            raise ProviderError(ErrorCode.UNAVAILABLE, "Codex CLI not found")
        path = Path(found).resolve()
        if not path.is_file() or not os.access(path, os.X_OK):
            raise ProviderError(ErrorCode.UNAVAILABLE, "Codex CLI is not executable")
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
        if not os.access(sandbox.BUBBLEWRAP, os.X_OK):
            raise ProviderError(ErrorCode.UNAVAILABLE, "the required sandbox is not available")
        if not QUALIFIED_BINARIES:
            raise ProviderError(
                ErrorCode.UNSUPPORTED_CAPABILITY,
                "no Codex CLI build is qualified for live use yet",
            )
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
            executable,
            arguments,
            environment,
            binary_mount=BINARY_MOUNT,
            config_env=CONFIG_ENV,
            config=config,
            work=work,
            relay=relay,
        )

    async def _dial(self, host: str) -> tuple[asyncio.StreamReader, asyncio.StreamWriter]:
        return await sandbox.dial_public(host)

    def _require_config(self) -> None:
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
            or path.is_relative_to(home / ".codex")
        ):
            raise ProviderError(
                refuse, "the sign-in directory must be yours, mode 0700, and dedicated"
            )

    async def _check_cli(self, executable: Path, ledger: CleanupLedger | None = None) -> str:
        output = await self._probe(executable, "--version", ledger=ledger)
        match = re.search(r"codex-cli\s+(\d+\.\d+\.\d+)", output)
        if match is None:
            raise ProviderError(ErrorCode.UNSUPPORTED_CAPABILITY, "unrecognised CLI version")
        version = match.group(1)
        if version not in VERIFIED_VERSIONS:
            raise ProviderError(
                ErrorCode.UNSUPPORTED_CAPABILITY, f"version {version} is not verified"
            )
        usage = await self._probe(executable, "exec", "--help", ledger=ledger)
        missing = [
            flag for flag in REQUIRED_FLAGS if not re.search(rf"(?<![\w-]){flag}(?![\w-])", usage)
        ]
        if missing or "read-only" not in usage:
            raise ProviderError(
                ErrorCode.UNSUPPORTED_CAPABILITY,
                f"CLI lacks required options: {' '.join(missing)}"[:200],
            )
        return version

    async def _auth_state(self, executable: Path, ledger: CleanupLedger | None = None) -> AuthState:
        """Accepts native ChatGPT subscription sign-in only; refuses API keys."""
        try:
            output = await self._probe(executable, "login", "status", ledger=ledger)
        except StopUnconfirmed:
            raise
        except ProviderError:
            return AuthState.UNKNOWN
        lower = output.lower()
        if "logged in using chatgpt" in lower:
            return AuthState.AUTHENTICATED
        if "not logged in" in lower or "api key" in lower:
            return AuthState.UNAUTHENTICATED
        return AuthState.UNKNOWN

    async def _probe(
        self, executable: Path, *arguments: str, ledger: CleanupLedger | None = None
    ) -> str:
        ledger = ledger or CleanupLedger()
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
            finally:
                if errors is not None:
                    errors.cancel()
                try:
                    await sandbox.end_sandbox(tree, marker, ledger)
                finally:
                    if errors is not None:
                        await asyncio.gather(errors, return_exceptions=True)
        return output.decode("utf-8", errors="replace")
