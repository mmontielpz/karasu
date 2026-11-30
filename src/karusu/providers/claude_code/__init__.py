"""The Claude Code adapter. All vendor-specific knowledge stays inside this package."""

from karusu.providers.claude_code.adapter import (
    LIVE_DISPATCH_QUALIFIED,
    PROVIDER_ID,
    VERIFIED_VERSIONS,
    ClaudeCodeProvider,
    build_arguments,
    child_environment,
    find_installation,
)

__all__ = [
    "LIVE_DISPATCH_QUALIFIED",
    "PROVIDER_ID",
    "VERIFIED_VERSIONS",
    "ClaudeCodeProvider",
    "build_arguments",
    "child_environment",
    "find_installation",
]
