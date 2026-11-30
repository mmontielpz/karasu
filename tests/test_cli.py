import shutil
import subprocess
import sys
import sysconfig
import tomllib
from pathlib import Path

import pytest

from karusu import __version__
from karusu.cli import main

PYPROJECT = Path(__file__).resolve().parents[1] / "pyproject.toml"
TIMEOUT_SECONDS = 30


def run(*command: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(command, capture_output=True, text=True, timeout=TIMEOUT_SECONDS)


def test_version_matches_project_metadata() -> None:
    project = tomllib.loads(PYPROJECT.read_text(encoding="utf-8"))["project"]
    assert __version__ == project["version"]


def test_version_flag(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--version"])
    assert exit_info.value.code == 0
    assert capsys.readouterr().out == f"karusu {__version__}\n"


def test_help_flag(capsys: pytest.CaptureFixture[str]) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main(["--help"])
    assert exit_info.value.code == 0
    out = capsys.readouterr().out
    assert out.startswith("usage: karusu")
    assert "--version" in out


def test_no_arguments_prints_help(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 0
    assert capsys.readouterr().out.startswith("usage: karusu")


@pytest.mark.parametrize("argument", ["--unknown", "--vers", "run"])
def test_unsupported_argument_is_a_usage_error(
    argument: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main([argument])
    assert exit_info.value.code == 2
    assert "unrecognized arguments" in capsys.readouterr().err


def test_installed_console_script() -> None:
    script = shutil.which("karusu", path=sysconfig.get_path("scripts"))
    assert script, "console script missing: run `uv sync`"
    result = run(script, "--version")
    assert (result.returncode, result.stdout) == (0, f"karusu {__version__}\n")


def test_module_execution() -> None:
    result = run(sys.executable, "-m", "karusu", "--help")
    assert result.returncode == 0
    assert result.stdout.startswith("usage: karusu")


def test_cli_does_not_load_the_ui_toolkit() -> None:
    result = run(sys.executable, "-c", "import sys, karusu.cli; print('textual' in sys.modules)")
    assert (result.returncode, result.stdout) == (0, "False\n")
