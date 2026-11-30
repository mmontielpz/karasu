"""Workspace identity and repository context."""

from dataclasses import dataclass, field
from datetime import datetime
from pathlib import Path

from karusu.domain.common import (
    ValidationError,
    new_id,
    require_id,
    require_text,
    require_type,
    require_utc,
    utc_now,
)


@dataclass(frozen=True, kw_only=True)
class RepositoryContext:
    """Where a workspace's repository is. Branch and revision stay owned by Git."""

    root: str
    remote_url: str | None = None

    def __post_init__(self) -> None:
        require_text(self.root, "repository.root", 4096)
        if not Path(self.root).is_absolute():
            raise ValidationError("repository.root must be an absolute path")
        if self.remote_url is not None:
            require_text(self.remote_url, "repository.remote_url", 2048)


@dataclass(frozen=True, kw_only=True)
class Workspace:
    name: str
    repository: RepositoryContext
    id: str = field(default_factory=lambda: new_id("ws"))
    created_at: datetime = field(default_factory=utc_now)

    def __post_init__(self) -> None:
        require_id(self.id, "ws", "workspace.id")
        require_text(self.name, "workspace.name", 200)
        require_type(self.repository, RepositoryContext, "workspace.repository")
        require_utc(self.created_at, "workspace.created_at")
