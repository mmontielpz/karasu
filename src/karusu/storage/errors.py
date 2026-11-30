"""Persistence errors."""


class StorageError(Exception):
    """Base class for persistence failures."""


class NotFoundError(StorageError):
    """The record does not exist in this workspace."""


class ConflictError(StorageError):
    """The write conflicts with stored state, such as a duplicate or dangling identifier."""


class WorkspaceMismatchError(StorageError):
    """The record belongs to a different workspace."""


class InvalidStoreError(StorageError):
    """The file is not a usable KARUSU workspace store."""


class SchemaVersionError(InvalidStoreError):
    """The store was written with a schema this version does not support."""
