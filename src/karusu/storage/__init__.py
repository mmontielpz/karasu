"""Local persistence: SQLite for structured state, Markdown files referenced by digest."""

from karusu.storage.documents import describe_document, document_is_current
from karusu.storage.errors import (
    ConflictError,
    InvalidStoreError,
    NotFoundError,
    SchemaVersionError,
    StorageError,
    WorkspaceMismatchError,
)
from karusu.storage.runs import CleanupBlock
from karusu.storage.store import WorkspaceStore

__all__ = [
    "CleanupBlock",
    "ConflictError",
    "InvalidStoreError",
    "NotFoundError",
    "SchemaVersionError",
    "StorageError",
    "WorkspaceMismatchError",
    "WorkspaceStore",
    "describe_document",
    "document_is_current",
]
