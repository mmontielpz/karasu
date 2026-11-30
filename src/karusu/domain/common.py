"""Errors, identifiers, timestamps, actors and field validation shared by all contracts."""

import re
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from pathlib import PurePosixPath

# Best-effort detection of well-known credential shapes. It cannot find every secret.
_CREDENTIAL_PATTERNS = tuple(
    re.compile(pattern)
    for pattern in (
        r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
        r"\bgh[pousr]_[A-Za-z0-9]{30,}",
        r"\bgithub_pat_[A-Za-z0-9_]{30,}",
        r"\bsk-[A-Za-z0-9_-]{20,}",
        r"\bAKIA[0-9A-Z]{16}\b",
        r"\bxox[abprs]-[A-Za-z0-9-]{10,}",
        r"\beyJ[A-Za-z0-9_-]{8,}\.eyJ[A-Za-z0-9_-]{8,}\.[A-Za-z0-9_-]+",
        r"\b[Bb]earer\s+[A-Za-z0-9._~+/-]{20,}",
        r"\bhttps?://[^/\s?#]*@",
        r"\b[a-z][a-z0-9+.-]{0,31}://[^/\s:@]*:[^/\s@]+@",
    )
)


class DomainError(Exception):
    """Base class for rejected domain operations."""


class ValidationError(DomainError, ValueError):
    """A value does not satisfy its contract."""


class TransitionError(DomainError):
    """A state change is not allowed from the current state."""


class AuthorizationError(DomainError):
    """The actor, approval or session does not permit the operation."""


class ActorKind(StrEnum):
    HUMAN = "human"
    AGENT = "agent"


def new_id(prefix: str) -> str:
    return f"{prefix}_{uuid.uuid4().hex}"


def utc_now() -> datetime:
    return datetime.now(UTC)


def require_id(value: object, prefix: str, name: str) -> None:
    if not isinstance(value, str) or not re.fullmatch(rf"{prefix}_[0-9a-f]{{32}}", value):
        raise ValidationError(f"{name} must be a '{prefix}_' identifier")


def require_utc(value: object, name: str) -> None:
    if not isinstance(value, datetime) or value.utcoffset() != timedelta(0):
        raise ValidationError(f"{name} must be a timezone-aware UTC datetime")


def require_type(value: object, expected: type, name: str) -> None:
    if not isinstance(value, expected):
        raise ValidationError(f"{name} must be {expected.__name__}")


def require_text(value: object, name: str, limit: int, *, empty: bool = False) -> None:
    if not isinstance(value, str):
        raise ValidationError(f"{name} must be a string")
    if not empty and not value.strip():
        raise ValidationError(f"{name} must not be empty")
    if len(value) > limit:
        raise ValidationError(f"{name} exceeds {limit} characters")
    if any(pattern.search(value) for pattern in _CREDENTIAL_PATTERNS):
        # The value is deliberately left out of the message.
        raise ValidationError(f"{name} looks like it contains a credential")


def require_relative_path(value: object, name: str) -> None:
    """Accept only normalized POSIX paths that stay inside the repository."""
    require_text(value, name, 500)
    path = PurePosixPath(str(value))
    if path.is_absolute() or ".." in path.parts or "\\" in str(value) or str(path) != value:
        raise ValidationError(f"{name} must be a normalized repository-relative path")


def text_tuple(values: Iterable[str], name: str, *, items: int = 50) -> tuple[str, ...]:
    if isinstance(values, str):
        raise ValidationError(f"{name} must be a sequence of strings")
    result = tuple(values)
    if len(result) > items:
        raise ValidationError(f"{name} exceeds {items} items")
    for value in result:
        require_text(value, name, 500)
    return result


@dataclass(frozen=True)
class Actor:
    """Who performed an operation. The kind is declared by the caller, not authenticated."""

    kind: ActorKind
    name: str

    def __post_init__(self) -> None:
        require_type(self.kind, ActorKind, "actor.kind")
        require_text(self.name, "actor.name", 100)
