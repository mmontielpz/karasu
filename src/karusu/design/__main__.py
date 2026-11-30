"""`python -m karusu.design`: build or check the assets, or show the mascot in this terminal."""

import argparse
import os
import sys
from collections.abc import Sequence
from pathlib import Path

from karusu.design import assets
from karusu.design.terminal import ColorDepth, detect


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m karusu.design", description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    for name, summary in (("build", "write the assets"), ("check", "compare without writing")):
        command = commands.add_parser(name, help=summary)
        command.add_argument("directory", nargs="?", type=Path, default=Path("assets"))
    commands.add_parser("show", help="draw every mascot state in this terminal")
    arguments = parser.parse_args(argv)

    if arguments.command == "show":
        depth, unicode = detect(os.environ, sys.stdout.encoding or "ascii")
        if not sys.stdout.isatty():  # No escape codes into pipes and files.
            depth = ColorDepth.NONE
        print(f"color: {depth}, unicode: {'yes' if unicode else 'no'}\n")
        print(assets.terminal_preview(depth, unicode=unicode))
        return 0
    if arguments.command == "build":
        print(f"wrote {len(assets.write(arguments.directory))} files to {arguments.directory}")
        return 0
    problems = assets.differences(arguments.directory)
    for problem in problems:
        print(problem, file=sys.stderr)
    if not problems:
        print("assets match their definitions")
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
