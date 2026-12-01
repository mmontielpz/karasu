"""Normalize `--output-format stream-json` lines, failing closed on anything unexpected.

The accepted start-up report is the one observed live (ADR-004). Planning has no tools, so
any tool activity ends the run.
"""

import json
import math

from karusu.domain import ErrorCode, Usage
from karusu.providers.contract import ProviderError, ProviderOutcome

VERSION = "2.1.333"
MODEL = "claude-sonnet-5-5"
KEPT_PLUGIN = "cc-plugin-privacy@builtin"  # A security plugin; it must be present, alone.

_AUTH_ERRORS = frozenset({"authentication_failed", "oauth_org_not_allowed", "account_on_hold"})
_LIMIT_ERRORS = frozenset({"rate_limit", "overloaded"})


def _malformed(what: str) -> ProviderError:
    return ProviderError(ErrorCode.PROTOCOL_ERROR, f"malformed provider stream: {what}")


def _violation(what: str) -> ProviderError:
    return ProviderError(ErrorCode.POLICY_VIOLATION, f"planning policy not upheld: {what}")


def _count(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


class StreamStop(ProviderError):
    """The run must end now. `reason` is from a closed list and holds no provider content."""

    def __init__(self, code: ErrorCode, message: str, reason: str) -> None:
        super().__init__(code, message)
        self.reason = reason


def _continued(reason: str) -> StreamStop:
    return StreamStop(
        ErrorCode.PROTOCOL_ERROR, "the CLI went on past one reply, which is not allowed", reason
    )


def _continuation_reason(message: dict) -> str:
    body = message.get("message")
    content = body.get("content") if isinstance(body, dict) else None
    texts = [b.get("text") for b in content if isinstance(b, dict)] if type(content) is list else []
    limit = any(isinstance(t, str) and "output token limit" in t.lower() for t in texts)
    return "output_limit" if limit else "continuation"


class StreamParser:
    """Feed it one line at a time; `outcome` is set once the terminal message arrives."""

    def __init__(self) -> None:
        self.outcome: ProviderOutcome | None = None
        self.ignored = 0
        self.identity: dict[str, str] = {}
        self.reply_bytes = 0
        self._session_id: str | None = None
        self._api_error: str | None = None

    def feed(self, line: bytes) -> None:
        if not line.strip():
            return
        try:
            message = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError) as error:
            raise _malformed("a line is not JSON") from error
        if not isinstance(message, dict) or not isinstance(message.get("type"), str):
            raise _malformed("a line is not a typed object")
        kind = message["type"]
        if kind == "system" and message.get("subtype") == "init":
            self._attest(message)
        elif kind == "system" and message.get("subtype") == "permission_denied":
            raise _violation("a tool was requested")
        elif kind == "assistant":
            self._assistant(message)
        elif kind == "result":
            self._result(message)
        elif kind == "user":  # With no tools, only the CLI itself adds a turn: to go on.
            raise _continued(_continuation_reason(message))
        else:
            self.ignored += 1  # Progress, rate limit notices, future types.

    def _attest(self, message: dict) -> None:
        """Check what the CLI says it enabled before trusting anything it does."""
        if self._session_id is not None:
            raise _malformed("repeated initialization")
        if message.get("tools") != []:
            raise _violation("tools are enabled or not reported")
        if message.get("mcp_servers") != []:
            raise _violation("external servers are enabled or not reported")
        plugins = message.get("plugins")
        if not isinstance(plugins, list) or [
            p.get("source") if isinstance(p, dict) else None for p in plugins
        ] != [KEPT_PLUGIN]:
            raise _violation("the loaded plugins are not exactly the security plugin")
        if message.get("skills", []) != []:
            raise _violation("skills are loaded")
        if message.get("permissionMode") != "default":
            raise _violation("unexpected permission mode")
        if message.get("apiKeySource") != "none":
            raise _violation("an API key is in use")
        if message.get("model") != MODEL:
            raise _violation("unexpected model")
        if message.get("claude_code_version") != VERSION:
            raise _violation("unexpected CLI version")
        session_id = message.get("session_id")
        if not isinstance(session_id, str) or not session_id:
            raise _malformed("no session identifier")
        self._session_id = session_id
        self.identity = {"model": MODEL, "cli_version": VERSION}  # As reported and checked.

    def _assistant(self, message: dict) -> None:
        if self._session_id is None:
            raise _violation("activity before the configuration was reported")
        if message.get("parent_tool_use_id") is not None:
            raise _violation("a delegated agent is active")
        if isinstance(message.get("error"), str):
            self._api_error = message["error"]
        body = message.get("message")
        if message.get("error") == "max_output_tokens" or (
            isinstance(body, dict) and body.get("stop_reason") == "max_tokens"
        ):
            raise _continued("output_limit")
        content = body.get("content") if isinstance(body, dict) else None
        if not isinstance(content, list):
            raise _malformed("assistant message without content")
        for block in content:
            if not isinstance(block, dict) or not isinstance(block.get("type"), str):
                raise _malformed("untyped content block")
            if block["type"].endswith("tool_use"):
                raise _violation("a tool was requested")
            if block["type"] == "text":
                if not isinstance(block.get("text"), str):
                    raise _malformed("text block without text")
                self.reply_bytes += len(block["text"].encode("utf-8", errors="replace"))

    def _result(self, message: dict) -> None:
        subtype, failed = message.get("subtype"), message.get("is_error")
        if not isinstance(subtype, str) or not isinstance(failed, bool):
            raise _malformed("incomplete result")
        failed = failed or subtype != "success"
        if self._session_id is None:
            # A startup failure may report a result without ever initializing.
            if not failed:
                raise _violation("success without a reported configuration")
        elif message.get("session_id") != self._session_id:
            raise _malformed("result belongs to another session")
        if message.get("permission_denials"):
            raise _violation("a tool was requested")
        if not failed and message.get("num_turns", 1) != 1:
            raise _continued("continuation")
        models = message.get("modelUsage")
        if models is not None and (not isinstance(models, dict) or set(models) - {MODEL}):
            raise _violation("another model was used")
        text = ""
        if not failed:
            text = message.get("result")
            if not isinstance(text, str):
                raise _malformed("successful result without text")
        self.outcome = ProviderOutcome(
            text=text,
            error=self._error_code(message) if failed else None,
            usage=self._usage(message),
        )

    def _error_code(self, message: dict) -> ErrorCode:
        status = message.get("api_error_status")
        if self._api_error in _AUTH_ERRORS or status in (401, 403):
            return ErrorCode.UNAUTHENTICATED
        if self._api_error in _LIMIT_ERRORS or status in (429, 529):
            return ErrorCode.RATE_LIMITED
        return ErrorCode.PROVIDER_FAILURE

    def _usage(self, message: dict) -> Usage | None:
        usage = message.get("usage")
        usage = usage if isinstance(usage, dict) else {}
        cost = message.get("total_cost_usd")
        if type(cost) not in (int, float) or not math.isfinite(cost) or cost < 0:
            cost = None
        figures = {
            "input_tokens": _count(usage.get("input_tokens")),
            "output_tokens": _count(usage.get("output_tokens")),
            "duration_ms": _count(message.get("duration_ms")),
            "cost_usd": cost,
        }
        if all(value is None for value in figures.values()):
            return None
        return Usage(**figures)
