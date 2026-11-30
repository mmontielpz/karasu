"""Normalize `--output-format stream-json` lines, failing closed on anything unsafe.

Message shapes follow the public Agent SDK documentation. They are tested only against
synthetic fixtures.
"""

import json
import math
import re

from karusu.domain import ErrorCode, Usage
from karusu.providers.contract import (
    ProviderError,
    ProviderEvent,
    ProviderEventKind,
    ProviderOutcome,
)

READ_ONLY_TOOLS = ("Read", "Grep", "Glob")
# Documented as present whatever `--tools` says. It can only end the conversation.
_HARMLESS_TOOLS = frozenset({"EndConversation"})
_SESSION_ID = re.compile(r"[0-9a-fA-F]{8}(-[0-9a-fA-F]{4}){3}-[0-9a-fA-F]{12}")

_AUTH_ERRORS = frozenset({"authentication_failed", "oauth_org_not_allowed", "account_on_hold"})
_LIMIT_ERRORS = frozenset({"rate_limit", "overloaded"})


def is_session_id(value: object) -> bool:
    return isinstance(value, str) and _SESSION_ID.fullmatch(value) is not None


def _malformed(what: str) -> ProviderError:
    return ProviderError(ErrorCode.PROTOCOL_ERROR, f"malformed provider stream: {what}")


def _violation(what: str) -> ProviderError:
    return ProviderError(ErrorCode.POLICY_VIOLATION, f"read-only policy not upheld: {what}")


def _count(value: object) -> int | None:
    return value if type(value) is int and value >= 0 else None


def _denial(name: object) -> ProviderEvent:
    safe = isinstance(name, str) and re.fullmatch(r"[A-Za-z0-9_.:-]{1,64}", name)
    return ProviderEvent(ProviderEventKind.PERMISSION_DENIED, name=name if safe else "unknown")


class StreamParser:
    """Feed it one line at a time; `outcome` is set once the terminal message arrives."""

    def __init__(self, *, resumed: str | None = None) -> None:
        self.outcome: ProviderOutcome | None = None
        self.ignored = 0
        self._resumed = resumed
        self._session_id: str | None = None
        self._api_error: str | None = None
        self._denied: set[str] = set()

    def feed(self, line: bytes) -> list[ProviderEvent]:
        if not line.strip():
            return []
        try:
            message = json.loads(line.decode("utf-8"))
        except (UnicodeDecodeError, ValueError, RecursionError) as error:
            raise _malformed("a line is not JSON") from error
        if not isinstance(message, dict) or not isinstance(message.get("type"), str):
            raise _malformed("a line is not a typed object")
        kind = message["type"]
        if kind == "system":
            return self._system(message)
        if kind == "assistant":
            return self._assistant(message)
        if kind == "result":
            return self._result(message)
        self.ignored += 1  # Tool results, partial output, rate limit notices, future types.
        return []

    def _system(self, message: dict) -> list[ProviderEvent]:
        subtype = message.get("subtype")
        if subtype == "init":
            self._attest(message)
            return []
        if subtype == "permission_denied":
            self._require_init()
            if isinstance(message.get("tool_use_id"), str):
                self._denied.add(message["tool_use_id"])
            return [_denial(message.get("tool_name"))]
        self.ignored += 1
        return []

    def _attest(self, message: dict) -> None:
        """Check what the CLI says it enabled before trusting anything it does."""
        if self._session_id is not None:
            raise _malformed("repeated initialization")
        tools, servers = message.get("tools"), message.get("mcp_servers")
        if not isinstance(tools, list) or not all(isinstance(tool, str) for tool in tools):
            raise _violation("tool list not reported")
        if set(tools) - set(READ_ONLY_TOOLS) - _HARMLESS_TOOLS:
            raise _violation("unexpected tools are enabled")
        if servers != []:
            raise _violation("external servers are enabled or not reported")
        if message.get("plugins", []) != []:
            raise _violation("plugins are loaded")
        if message.get("permissionMode") != "dontAsk":
            raise _violation("unexpected permission mode")
        session_id = message.get("session_id")
        if not is_session_id(session_id):
            raise _malformed("no session identifier")
        if self._resumed is not None and session_id != self._resumed:
            raise _malformed("a different session was resumed")
        self._session_id = session_id

    def _require_init(self) -> None:
        if self._session_id is None:
            raise _violation("activity before the tool policy was reported")

    def _assistant(self, message: dict) -> list[ProviderEvent]:
        self._require_init()
        if message.get("parent_tool_use_id") is not None:
            raise _violation("a delegated agent is active")
        if isinstance(message.get("error"), str):
            self._api_error = message["error"]
        body = message.get("message")
        content = body.get("content") if isinstance(body, dict) else None
        if not isinstance(content, list):
            raise _malformed("assistant message without content")
        events = []
        for block in content:
            if not isinstance(block, dict) or not isinstance(block.get("type"), str):
                raise _malformed("untyped content block")
            if block["type"] == "text":
                if not isinstance(block.get("text"), str):
                    raise _malformed("text block without text")
                events.append(ProviderEvent(ProviderEventKind.TEXT, text=block["text"]))
            elif block["type"].endswith("tool_use"):
                name = block.get("name")
                if block["type"] != "tool_use" or name not in READ_ONLY_TOOLS:
                    raise _violation("a tool outside the read-only set was requested")
                events.append(ProviderEvent(ProviderEventKind.TOOL_USE, name=name))
        return events

    def _result(self, message: dict) -> list[ProviderEvent]:
        subtype, failed = message.get("subtype"), message.get("is_error")
        session_id = message.get("session_id")
        if not isinstance(subtype, str) or not isinstance(failed, bool):
            raise _malformed("incomplete result")
        failed = failed or subtype != "success"
        if self._session_id is None:
            # A startup failure may report a result without ever initializing.
            if not failed:
                raise _violation("success without a reported tool policy")
            session_id = None
        elif session_id != self._session_id:
            raise _malformed("result belongs to another session")
        denials = message.get("permission_denials", [])
        if not isinstance(denials, list) or not all(isinstance(d, dict) for d in denials):
            raise _malformed("unreadable permission denials")
        # The result is the authoritative list; report those not already announced.
        events = [
            _denial(d.get("tool_name"))
            for d in denials
            if not (isinstance(d.get("tool_use_id"), str) and d["tool_use_id"] in self._denied)
        ]
        text = ""
        if not failed:
            text = message.get("result")
            if not isinstance(text, str):
                raise _malformed("successful result without text")
        self.outcome = ProviderOutcome(
            text=text,
            error=self._error_code(message) if failed else None,
            external_session_id=session_id,
            usage=self._usage(message),
        )
        return events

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
        # A resumed session reports the cost of the whole conversation, not of this run.
        if (
            self._resumed is not None
            or type(cost) not in (int, float)
            or not math.isfinite(cost)
            or cost < 0
        ):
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
