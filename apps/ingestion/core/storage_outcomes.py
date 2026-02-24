"""Typed storage outcomes for consistent backend error semantics."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum


class StorageDeleteStatus(str, Enum):
    """Outcome categories for storage delete operations."""

    DELETED = "deleted"
    MISSING = "missing"
    INVALID_PATH = "invalid_path"
    PERMISSION_DENIED = "permission_denied"
    UNAVAILABLE = "unavailable"
    IO_ERROR = "io_error"


@dataclass(frozen=True)
class StorageDeleteOutcome:
    """Structured delete outcome that preserves diagnosable failure semantics."""

    status: StorageDeleteStatus
    detail: str | None = None

    @property
    def ok(self) -> bool:
        return self.status in {StorageDeleteStatus.DELETED, StorageDeleteStatus.MISSING}


class StorageExistsStatus(str, Enum):
    """Outcome categories for storage file-exists checks."""

    EXISTS = "exists"
    MISSING = "missing"
    UNAVAILABLE = "unavailable"
    PERMISSION_DENIED = "permission_denied"
    IO_ERROR = "io_error"


@dataclass(frozen=True)
class StorageExistsOutcome:
    """Structured file-exists outcome for consistent backend checks."""

    status: StorageExistsStatus
    detail: str | None = None

    @property
    def exists(self) -> bool:
        return self.status == StorageExistsStatus.EXISTS
