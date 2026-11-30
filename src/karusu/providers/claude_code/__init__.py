"""The Claude Code adapter. All vendor-specific knowledge stays inside this package."""

from karusu.providers.claude_code.adapter import (
    PROVIDER_ID,
    VERIFIED_VERSIONS,
    ClaudeCodeProvider,
    build_arguments,
    child_environment,
)

__all__ = [
    "PROVIDER_ID",
    "VERIFIED_VERSIONS",
    "ClaudeCodeProvider",
    "build_arguments",
    "child_environment",
]
