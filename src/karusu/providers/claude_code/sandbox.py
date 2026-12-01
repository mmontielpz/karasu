"""Confinement of Claude Code via the shared bubblewrap sandbox and three-host relay."""

import asyncio
from collections.abc import Mapping
from pathlib import Path

from karusu.providers import sandbox as shared

BUBBLEWRAP = shared.BUBBLEWRAP
BINARY = "/opt/claude/claude"
CONFIG = shared.CONFIG
HOME = shared.HOME
PROXY = shared.PROXY
ALLOWED_HOSTS = ("api.anthropic.com", "platform.claude.com", "claude.ai")

dial_public = shared.dial_public


def command(
    executable: Path,
    arguments: list[str],
    environment: Mapping[str, str],
    *,
    config: Path,
    work: Path,
    relay: Path | None,
) -> list[str]:
    return shared.command(
        executable,
        arguments,
        environment,
        binary_mount=BINARY,
        config_env="CLAUDE_CONFIG_DIR",
        config=config,
        work=work,
        relay=relay,
        bubblewrap=BUBBLEWRAP,
    )


async def start_relay(directory: Path, dial=dial_public) -> asyncio.Server:
    return await shared.start_relay(directory, ALLOWED_HOSTS, dial=dial)
