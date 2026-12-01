"""Normalize `codex exec --json` JSONL lines, failing closed on anything unexpected.

Planning has no tools, so any tool, command, file-change, web-search or MCP item ends the run
as `policy_violation`. Only single-turn planning replies are accepted.
"""

import json

from karusu.domain import ErrorCode, Usage
from karusu.providers.contract import ProviderError, ProviderOutcome

VERSION = "0.172.0"
MODEL = "UNKNOWN"

_SAFE_ITEMS = frozenset({"agent_message", "reasoning", "error"})
_AUTH_HINTS = (
    "unauthorized",
    "authentication",
    "not logged in",
    "login",
    "invalid_api_key",
    "401",
    "403",
)
_LIMIT_HINTS = (
    "rate_limit",
    "rate limit",
    "too many requests",
    "quota",
    "usage limit",
    "overloaded",
    "429",
)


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


def _classify_error(text: str, status: object = None) -> ErrorCode:
    lower = text.lower()
    if status in (401, 403) or any(hint in lower for hint in _AUTH_HINTS):
        return ErrorCode.UNAUTHENTICATED
    if status in (429, 529) or any(hint in lower for hint in _LIMIT_HINTS):
        return ErrorCode.RATE_LIMITED
    return ErrorCode.PROVIDER_FAILURE


class StreamParser:
    """Feed it one JSONL line at a time; `outcome` is set once the terminal event arrives."""

    def __init__(self) -> None:
        self.outcome: ProviderOutcome | None = None
        self.ignored = 0
        self.identity: dict[str, str] = {}
        self.extra_usage: dict[str, int] = {}
        self.reply_bytes = 0
        self._thread_id: str | None = None
        self._turns = 0
        self._reply_text: str | None = None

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
        if kind == "thread.started":
            self._thread_started(message)
        elif kind == "turn.started":
            self._turn_started()
        elif kind in ("item.started", "item.updated", "item.completed"):
            self._item(kind, message)
        elif kind == "turn.completed":
            self._turn_completed(message)
        elif kind in ("turn.failed", "error"):
            self._failed(message)
        elif any(
            token in kind for token in ("tool", "command", "exec", "patch", "mcp", "approval")
        ):
            raise _violation("a tool was requested")
        else:
            self.ignored += 1

    def _thread_started(self, message: dict) -> None:
        if self._thread_id is not None:
            raise _malformed("repeated initialization")
        thread_id = message.get("thread_id")
        if not isinstance(thread_id, str) or not thread_id.strip():
            raise _malformed("no thread identifier")
        self._thread_id = thread_id
        reported_model = message.get("model")
        model = (
            reported_model.strip()
            if isinstance(reported_model, str) and reported_model.strip()
            else MODEL
        )
        self.identity = {"model": model, "cli_version": VERSION}

    def _turn_started(self) -> None:
        if self._thread_id is None:
            raise _violation("activity before the thread was initialized")
        self._turns += 1
        if self._turns > 1:
            raise StreamStop(
                ErrorCode.PROTOCOL_ERROR,
                "the CLI went on past one reply, which is not allowed",
                "continuation",
            )

    def _item(self, kind: str, message: dict) -> None:
        if self._thread_id is None:
            raise _violation("activity before the thread was initialized")
        item = message.get("item")
        if not isinstance(item, dict) or not isinstance(item.get("type"), str):
            raise _malformed("untyped stream item")
        item_type = item["type"]
        if item_type not in _SAFE_ITEMS:
            raise _violation("a tool was requested")
        if item_type == "agent_message" and kind == "item.completed":
            text = item.get("text")
            if not isinstance(text, str):
                raise _malformed("agent message without text")
            self.reply_bytes += len(text.encode("utf-8", errors="replace"))
            self._reply_text = text

    def _turn_completed(self, message: dict) -> None:
        if self._thread_id is None:
            raise _violation("success without thread initialization")
        if self.outcome is not None or self._turns > 1:
            raise StreamStop(
                ErrorCode.PROTOCOL_ERROR,
                "the CLI went on past one reply, which is not allowed",
                "continuation",
            )
        if self._reply_text is None:
            raise _malformed("successful result without text")
        self.outcome = ProviderOutcome(
            text=self._reply_text,
            error=None,
            usage=self._usage(message),
        )

    def _failed(self, message: dict) -> None:
        err = message.get("error")
        if isinstance(err, dict):
            detail = str(err.get("message", ""))
            status = err.get("status") or err.get("code")
        else:
            detail = str(message.get("message", ""))
            status = message.get("status") or message.get("code")
        self.outcome = ProviderOutcome(
            text="",
            error=_classify_error(detail, status),
            usage=self._usage(message),
        )

    def _usage(self, message: dict) -> Usage | None:
        usage = message.get("usage")
        if not isinstance(usage, dict):
            return None
        for src, dst in (
            ("cached_input_tokens", "cached_input_units"),
            ("cache_creation_input_tokens", "cache_write_units"),
            ("reasoning_tokens", "reasoning_units"),
        ):
            value = _count(usage.get(src))
            if value is not None:
                self.extra_usage[dst] = value
        figures = {
            "input_tokens": _count(usage.get("input_tokens")),
            "output_tokens": _count(usage.get("output_tokens")),
            "duration_ms": _count(message.get("duration_ms")),
            "cost_usd": None,  # Subscription CLI does not report billing cost.
        }
        if all(value is None for value in figures.values()):
            return None
        return Usage(**figures)
