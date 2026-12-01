"""Command-line entry point. The workspace and its toolkit load only when it opens."""

import argparse
import asyncio
import sqlite3
import sys
from collections.abc import Sequence

from karusu import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="karusu",
        description="KARUSU: your agentic development workspace. Opens the workspace of a Git "
        "repository. Execution is simulated. Planning is simulated unless you enable and choose "
        "the live planner and confirm each request.",
        epilog="Pre-alpha. State is kept outside the repository, under "
        "$XDG_STATE_HOME/karusu or ~/.local/state/karusu.",
        allow_abbrev=False,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    parser.add_argument(
        "--workspace",
        metavar="DIR",
        default=".",
        help="a directory in the Git repository to open (default: the current directory)",
    )
    parser.add_argument(
        "--state-dir", metavar="DIR", help="where KARUSU keeps its state, outside the repository"
    )
    parser.add_argument(
        "--live-planning",
        action="store_true",
        help="offer the live planner, which is not yet validated in the product (off by default)",
    )
    return parser


def _fail(message: str, code: int) -> int:
    print(f"karusu: {message}", file=sys.stderr)
    return code


def _interactive() -> bool:
    return sys.stdin.isatty() and sys.stdout.isatty()


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI. `--help`, `--version` and usage errors exit through argparse."""
    arguments = build_parser().parse_args(argv)
    if not _interactive():
        return _fail("the workspace needs an interactive terminal (see --help)", 2)

    from karusu.app import RepositoryError, WorkspaceController, WorkspaceError
    from karusu.storage import StorageError

    try:
        controller = asyncio.run(
            WorkspaceController.open(
                arguments.workspace, arguments.state_dir, offer_live=arguments.live_planning
            )
        )
    except RepositoryError as error:
        return _fail(f"{error}\nRun karusu inside a Git repository, or pass --workspace DIR.", 2)
    except (WorkspaceError, StorageError, sqlite3.Error, OSError, ValueError) as error:
        return _fail(f"the workspace could not be opened: {error}", 1)

    from karusu.ui.workspace_app import WorkspaceApp

    app = WorkspaceApp(controller)
    try:
        app.run()
    finally:
        controller.close()
    return app.return_code or 0
