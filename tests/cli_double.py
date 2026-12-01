"""A synthetic stand-in for the vendor CLI: a local script that performs a scripted run.

Every message below is hand-written from the documented shapes. Nothing here was recorded
from a real session.
"""

import json
import os
import signal
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from karusu.domain import ErrorCode
from karusu.providers import ProviderError
from karusu.providers.claude_code import ClaudeCodeProvider

_REAL_KILL = os.kill  # Tests may patch `os.kill`; cleanup must not be affected.
SESSION = "11111111-2222-3333-4444-555555555555"
OTHER_SESSION = "99999999-2222-3333-4444-555555555555"

# Written out independently of the adapter, so a dropped flag is noticed.
SYNTHETIC_FLAGS = (
    "--print",
    "--verbose",
    "--restricted",
    "--safe-mode",
    "--strict-mcp-config",
    "--disable-slash-commands",
    "--no-chrome",
    "--output-format",
    "--permission-mode",
    "--permission-prompts",
    "--tools",
    "--disallowedTools",
    "--settings",
    "--no-session-persistence",
    "--model",
    "--max-budget-usd",
)
PLAN = json.dumps({"summary": "A small parser.", "steps": ["Write it"], "risks": ["Ambiguity"]})
RENDERED = "A small parser.\n\nSteps\n  1. Write it\n\nRisks\n  - Ambiguity"
SUBSCRIPTION = {"loggedIn": True, "authMethod": "claude.ai", "apiProvider": "firstParty"}


def synthetic_help(*, without: str = "") -> str:
    lines = [f"  {flag}   synthetic option" for flag in SYNTHETIC_FLAGS if flag != without]
    return "\n".join([*lines, '  choices: "manual", "none"'])


def init(session: str = SESSION, **changes: object) -> dict:
    return {
        "type": "system",
        "subtype": "init",
        "session_id": session,
        "tools": [],
        "mcp_servers": [],
        "plugins": [{"name": "cc-plugin-privacy", "source": "cc-plugin-privacy@builtin"}],
        "skills": [],
        "permissionMode": "default",
        "apiKeySource": "none",
        "model": "claude-sonnet-5-5",
        "claude_code_version": "2.1.333",
    } | changes


def assistant(*blocks: dict, **changes: object) -> dict:
    return {"type": "assistant", "message": {"content": list(blocks)}} | changes


def text(value: str = PLAN) -> dict:
    return {"type": "text", "text": value}


def tool(name: str = "Read", kind: str = "tool_use") -> dict:
    return {"type": kind, "id": "t1", "name": name, "input": {"file_path": "secret-input"}}


def result(session: str = SESSION, **changes: object) -> dict:
    return {
        "type": "result",
        "subtype": "success",
        "is_error": False,
        "session_id": session,
        "result": PLAN,
        "duration_ms": 1200,
        "total_cost_usd": 0.25,
        "usage": {"input_tokens": 100, "output_tokens": 20},
        "permission_denials": [],
    } | changes


SUCCESS = (init(), assistant(text()), result())

_SCRIPT = """
import json, os, signal, subprocess, sys, time

HERE = os.path.abspath(__file__)
with open(HERE + ".json") as handle:
    config = json.load(handle)
args = sys.argv[1:]

def log(**entry):
    with open(HERE + ".log", "a") as handle:
        handle.write(json.dumps(entry) + "\\n")

def answer(call, output, code=0):
    log(call=call)
    if config["probe_hang"]:
        time.sleep(60)
    print(output)
    sys.exit(code)

if args == ["--version"]:
    answer("version", config["version"])
if args == ["--help"]:
    answer("help", config["help"])
if args[:2] == ["auth", "status"]:
    answer("auth", config["auth"], 0 if '"loggedIn": true' in config["auth"] else 1)

log(call="run", argv=args, env=dict(os.environ), cwd=os.getcwd(), stdin=sys.stdin.read())
if config["ignore_sigterm"]:
    signal.signal(signal.SIGTERM, signal.SIG_IGN)

SLEEP = "import time; time.sleep(60)"
STUBBORN = "import signal, time; signal.signal(signal.SIGTERM, signal.SIG_IGN); time.sleep(60)"
ORPHAN = (
    "import subprocess, sys; p = subprocess.Popen([sys.executable, '-c', sys.argv[1]]); "
    "open(sys.argv[2], 'a').write(str(p.pid) + chr(10))"
)
for kind in config["children"]:
    if kind == "orphan":  # Its parent exits at once, so only the process group still links it.
        subprocess.run([sys.executable, "-c", ORPHAN, SLEEP, HERE + ".pids"], check=True)
        continue
    code = STUBBORN if kind == "stubborn" else SLEEP
    child = subprocess.Popen(
        [sys.executable, "-c", code], start_new_session=kind == "own-session"
    )
    with open(HERE + ".pids", "a") as handle:
        handle.write(f"{child.pid}\\n")

for line in config["stream"]:
    sys.stdout.write(line + "\\n")
    sys.stdout.flush()
if config["hang"]:
    time.sleep(60)
os._exit(config["exit"])
"""


def alive(pid: int) -> bool:
    try:
        state = Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0]
    except OSError:
        return False
    return state not in ("Z", "X")


def _temporary(path: Path) -> bool:
    return Path(path).resolve().is_relative_to(Path(tempfile.gettempdir()).resolve())


class DoubleProvider(ClaudeCodeProvider):
    """The adapter around a double: no sandbox and no binary pin, so it exists only here.

    It accepts one script in a temporary directory, a temporary sign-in directory and an
    explicit environment, so it cannot reach a real executable or a real sign-in.
    """

    def __init__(self, double: "CliDouble", executable: str | None, **options: Any) -> None:
        assert _temporary(double.path) and _temporary(options["config_directory"])
        assert options["environ"] is not None
        self._double = double.path.resolve()
        super().__init__(executable, **{"enabled": True} | options)

    def _identify(self, executable: Path) -> str:
        if executable != self._double:
            raise ProviderError(ErrorCode.UNSUPPORTED_CAPABILITY, "not this test's double")
        return "test-double"

    def _command(self, executable: Path, arguments: list[str], environment: Any, **_: Any) -> list:
        return [str(executable), *arguments]


class CliDouble:
    def __init__(self, directory: Path, *, name: str = "claude") -> None:
        directory.mkdir(parents=True, exist_ok=True)
        self.path = directory / name
        self.path.write_text(f"#!{sys.executable}\n{_SCRIPT}", encoding="utf-8")
        self.path.chmod(0o755)
        self.config: dict = {
            "version": "2.1.333 (Claude Code)",
            "help": synthetic_help(),
            "auth": json.dumps(SUBSCRIPTION | {"email": "person@example.invalid"}),
            "probe_hang": False,
            "ignore_sigterm": False,
            "children": [],
            "hang": False,
            "exit": 0,
        }
        self.configure(stream=SUCCESS)

    def configure(self, *, stream: tuple | None = None, **changes: object) -> "CliDouble":
        if stream is not None:
            self.config["stream"] = [m if isinstance(m, str) else json.dumps(m) for m in stream]
        self.config.update(changes)
        Path(f"{self.path}.json").write_text(json.dumps(self.config), encoding="utf-8")
        return self

    @property
    def calls(self) -> list[dict]:
        log = Path(f"{self.path}.log")
        return [json.loads(line) for line in log.read_text().splitlines()] if log.exists() else []

    @property
    def runs(self) -> list[dict]:
        return [call for call in self.calls if call["call"] == "run"]

    @property
    def children(self) -> list[int]:
        pids = Path(f"{self.path}.pids")
        return [int(line) for line in pids.read_text().split()] if pids.exists() else []

    def kill_leftovers(self) -> None:
        """Remove synthetic children a test left on purpose, and confirm they are gone."""
        pending = [pid for pid in self.children if alive(pid)]
        for pid in pending:
            _REAL_KILL(pid, signal.SIGKILL)
        deadline = time.monotonic() + 5
        while any(map(alive, pending)):
            assert time.monotonic() < deadline, "synthetic children could not be removed"
            time.sleep(0.01)
