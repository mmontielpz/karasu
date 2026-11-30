import os
import shutil
import subprocess
import sys
import sysconfig
import tomllib
from pathlib import Path

import pytest
from gitrepo import make_repo

from karusu import __version__, cli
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
    for option in ("--version", "--workspace", "--state-dir"):
        assert option in out
    assert "simulated" in out


def test_the_workspace_needs_an_interactive_terminal(capsys: pytest.CaptureFixture[str]) -> None:
    assert main([]) == 2
    captured = capsys.readouterr()
    assert (captured.out, "interactive terminal" in captured.err) == ("", True)


@pytest.mark.parametrize("argument", ["--unknown", "--vers", "run"])
def test_unsupported_argument_is_a_usage_error(
    argument: str, capsys: pytest.CaptureFixture[str]
) -> None:
    with pytest.raises(SystemExit) as exit_info:
        main([argument])
    assert exit_info.value.code == 2
    assert "unrecognized arguments" in capsys.readouterr().err


@pytest.fixture
def interactive(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(cli, "_interactive", lambda: True)


@pytest.fixture
def launched(monkeypatch: pytest.MonkeyPatch) -> list:
    """Replace the running of the interface, recording what it was given."""
    from karusu.ui.workspace_app import WorkspaceApp

    controllers: list = []
    monkeypatch.setattr(
        WorkspaceApp,
        "run",
        lambda app: controllers.append((app.controller, app.controller.closed)),
    )
    return controllers


@pytest.mark.usefixtures("interactive")
@pytest.mark.parametrize("explicit", [True, False])
def test_the_workspace_of_a_repository_is_opened_and_closed(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch, launched: list, explicit: bool
) -> None:
    repo = make_repo(tmp_path / "repo")
    monkeypatch.chdir(tmp_path if explicit else repo / "src")
    arguments = ["--workspace", str(repo)] if explicit else []
    assert main([*arguments, "--state-dir", str(tmp_path / "state")]) == 0
    ((controller, closed_while_running),) = launched
    assert controller.store.workspace.repository.root == str(repo.resolve())
    assert controller.directory.is_relative_to(tmp_path / "state")
    assert (closed_while_running, controller.closed) == (False, True)


@pytest.mark.usefixtures("interactive")
def test_state_goes_to_the_user_state_directory_by_default(tmp_path: Path, launched: list) -> None:
    repo = make_repo(tmp_path / "repo")
    assert main(["--workspace", str(repo)]) == 0
    assert launched[0][0].directory.is_relative_to(Path(os.environ["XDG_STATE_HOME"]))


@pytest.mark.usefixtures("interactive")
@pytest.mark.parametrize(
    ("workspace", "state", "code", "message"),
    [
        ("plain", "state", 2, "Run karusu inside a Git repository"),
        ("absent", "state", 2, "not a directory"),
        ("repo", "repo/state", 1, "outside the repository"),
    ],
)
def test_problems_are_explained_and_nothing_is_created(
    tmp_path: Path,
    capsys: pytest.CaptureFixture[str],
    launched: list,
    workspace: str,
    state: str,
    code: int,
    message: str,
) -> None:
    make_repo(tmp_path / "repo")
    (tmp_path / "plain").mkdir()
    arguments = ["--workspace", str(tmp_path / workspace), "--state-dir", str(tmp_path / state)]
    assert main(arguments) == code
    error = capsys.readouterr().err
    assert error.startswith("karusu: ") and message in error and "Traceback" not in error
    assert not (tmp_path / state).exists() and launched == []


@pytest.mark.usefixtures("interactive")
def test_a_damaged_store_is_explained(
    tmp_path: Path, capsys: pytest.CaptureFixture[str], launched: list
) -> None:
    repo = make_repo(tmp_path / "repo")
    state = tmp_path / "state"
    arguments = ["--workspace", str(repo), "--state-dir", str(state)]
    assert main(arguments) == 0
    next(state.rglob("workspace.db")).write_bytes(b"not a database")
    assert main(arguments) == 1
    assert "could not be opened" in capsys.readouterr().err
    assert len(launched) == 1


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
