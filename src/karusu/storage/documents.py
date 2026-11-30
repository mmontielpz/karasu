"""Read-only fingerprinting of the repository's Markdown documents."""

import hashlib
from pathlib import Path

from karusu.domain import MAX_DOCUMENT_BYTES, DocumentReference, ValidationError, Workspace
from karusu.domain.common import require_relative_path


def _read(workspace: Workspace, path: str) -> bytes:
    require_relative_path(path, "document.path")
    root = Path(workspace.repository.root).resolve(strict=True)
    target = (root / path).resolve(strict=True)
    if not target.is_relative_to(root) or not target.is_file():
        raise ValidationError("document must be a file inside the repository")
    with target.open("rb") as stream:
        data = stream.read(MAX_DOCUMENT_BYTES + 1)
    if len(data) > MAX_DOCUMENT_BYTES:
        raise ValidationError(f"document exceeds {MAX_DOCUMENT_BYTES} bytes")
    return data


def describe_document(workspace: Workspace, path: str, title: str) -> DocumentReference:
    data = _read(workspace, path)
    return DocumentReference(
        workspace_id=workspace.id,
        path=path,
        title=title,
        sha256=hashlib.sha256(data).hexdigest(),
        size_bytes=len(data),
    )


def document_is_current(workspace: Workspace, reference: DocumentReference) -> bool:
    """False when the file is gone, unreadable, out of bounds or changed."""
    if reference.workspace_id != workspace.id:
        raise ValidationError("document belongs to another workspace")
    try:
        data = _read(workspace, reference.path)
    except (OSError, RuntimeError, ValidationError):  # RuntimeError: symlink loop before 3.13
        return False
    return (
        len(data) == reference.size_bytes and hashlib.sha256(data).hexdigest() == reference.sha256
    )
