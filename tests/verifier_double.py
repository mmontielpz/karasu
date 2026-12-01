"""An offline stand-in for the `ai-sdlc` command: real Git state, scripted verdicts.

It imitates only the interface KARUSU uses. Its verdict logic is deliberately minimal and says
nothing about the real verifier, which is exercised separately.
"""

import hashlib
import zipfile
from pathlib import Path

from karusu.app.governed import Verifier

_SCRIPT = r"""
import fnmatch, json, os, subprocess, sys, time

MODE = {mode!r}
command, arguments = sys.argv[1], sys.argv[2:]
option = lambda name: arguments[arguments.index(name) + 1]


def git(*words):
    return subprocess.run(
        ["git", "-C", option("--repo"), *words], capture_output=True, text=True, check=True
    ).stdout


def changed():
    entries = git("status", "--porcelain", "-z", "--untracked-files=all").split("\0")
    return sorted(entry[3:] for entry in entries if entry)


def save(path, data):
    with open(path, "x") as handle:
        handle.write(data if isinstance(data, str) else json.dumps(data))


if MODE == f"hang-{{command}}":
    time.sleep(60)
if MODE == f"fail-{{command}}":
    sys.exit(3)
if command == "baseline":
    record = {{"baseline_sha": git("rev-parse", "HEAD").strip(), "dirty": changed()}}
    save(option("--out"), record)
elif command == "result-template":
    with open(option("--baseline-record")) as handle:
        record = json.load(handle)
    save(
        option("--out"),
        {{
            "schema": "ai-sdlc-lite-result/1",
            "baseline_sha": record["baseline_sha"],
            "baseline_dirty_paths": record["dirty"],
            "modified_paths": changed(),
        }},
    )
else:
    with open(option("--result")) as handle:
        result = json.load(handle)
    allowed = result["allowed_paths"]
    outside = [p for p in changed() if not any(fnmatch.fnmatch(p, a) for a in allowed)]
    recorded = [entry["command"] for entry in result["verification"]]
    failed = [entry for entry in result["verification"] if entry["exit_code"] != 0]
    status, code = "PASS", 0
    if result["baseline_dirty_paths"]:
        status, code = "PARTIAL", 1
    # The real verifier blocks an empty verification list and a failed check.
    if outside or failed or not recorded or set(result["required_verification"]) - set(recorded):
        status, code = "BLOCKED", 2
    if result["claimed_status"] == "BLOCKED" or result["execution_state"] != "complete":
        status, code = "BLOCKED", 2
    elif result["claimed_status"] == "PARTIAL" and code == 0:
        status, code = "PARTIAL", 1
    report = {{
        "schema": "ai-sdlc-lite-verification/1",
        "task_id": result["task_id"],
        "status": status,
        "failure_reasons": [{{"code": "out_of_scope_modification"}}] if outside else [],
    }}
    if MODE == "malformed":
        report = "{{not json"
    elif MODE == "mismatch":
        report["status"], code = "BLOCKED", 0
    elif MODE == "other-task":
        report["task_id"] = "another"
    if MODE != "no-report":
        save(option("--out"), report)
    if MODE == "crash":
        code = 70
    sys.exit(code)
"""


_SHIM = """import sys
from ai_sdlc.cli import main
if __name__ == '__main__':
    sys.argv[0] = sys.argv[0].removesuffix('.exe')
    sys.exit(main())
"""


def make_verifier(directory: Path, mode: str = "ok") -> tuple[Verifier, str]:
    """An installation laid out like the real one, and the digest of its wheel."""
    base = directory.resolve() / mode
    package = base / "lib" / "python3" / "site-packages" / "ai_sdlc"
    package.mkdir(parents=True, exist_ok=True)
    (base / "bin").mkdir(exist_ok=True)
    source = _SCRIPT.replace("{mode!r}", repr(mode)).replace("{{", "{").replace("}}", "}")
    (package / "__main__.py").write_text(source, encoding="utf-8")
    wheel = base / "double.whl"
    with zipfile.ZipFile(wheel, "w") as archive:
        archive.writestr(zipfile.ZipInfo("ai_sdlc/__main__.py"), source)
    executable = base / "bin" / "ai-sdlc"
    executable.write_text(f"#!{executable.parent}/python\n{_SHIM}", encoding="utf-8")
    executable.chmod(0o755)
    digest = hashlib.sha256(wheel.read_bytes()).hexdigest()
    return Verifier(executable=executable, wheel=wheel), digest
