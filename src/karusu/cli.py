"""Command-line entry point."""

import argparse
from collections.abc import Sequence

from karusu import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="karusu",
        description="KARUSU: your agentic development workspace.",
        epilog="Pre-alpha: only the options above are available.",
        allow_abbrev=False,
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    """Run the CLI. `--help`, `--version` and usage errors exit through argparse."""
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0
