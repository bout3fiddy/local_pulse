"""
Local Filesystem Storage Backend

Purpose:
    Provides local filesystem storage for poster files during development
    and Railway deployments.
"""

import logging
import shutil
from pathlib import Path

from apps.ingestion.core.storage_outcomes import (
    StorageDeleteOutcome,
    StorageDeleteStatus,
)
from apps.ingestion.core.storage_utils import validate_destination_key

logger = logging.getLogger(__name__)


class LocalStorageBackend:
    """Local filesystem storage."""

    def __init__(self, base_dir: str) -> None:
        self.base_dir = Path(base_dir)
        self.base_dir.mkdir(parents=True, exist_ok=True)

    def store_file(self, source_path: str, destination_key: str) -> str:
        """Copy file to local storage with path traversal protection."""
        safe_key = validate_destination_key(destination_key)
        dest_path = (self.base_dir / safe_key).resolve()

        base_resolved = self.base_dir.resolve()
        if not str(dest_path).startswith(str(base_resolved)):
            raise ValueError("Invalid destination key: path escapes base directory")

        dest_path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copy2(source_path, dest_path)
        return str(dest_path)

    def get_public_url(self, file_path: str) -> str:
        """Get local file path (no public URL for local storage)."""
        return (
            str(self.base_dir / file_path)
            if not file_path.startswith(str(self.base_dir))
            else file_path
        )

    def delete_file_outcome(self, file_path: str) -> StorageDeleteOutcome:
        """Delete a file from local storage and return a typed outcome."""
        try:
            path = Path(file_path)
            if not path.is_absolute():
                safe_key = validate_destination_key(file_path)
                path = (self.base_dir / safe_key).resolve()

            base_resolved = self.base_dir.resolve()
            if not str(path).startswith(str(base_resolved)):
                raise ValueError("Invalid file path: path escapes base directory")

            if not path.exists():
                return StorageDeleteOutcome(status=StorageDeleteStatus.MISSING)

            path.unlink()
            logger.info(f"Deleted local file: {path}")
            return StorageDeleteOutcome(status=StorageDeleteStatus.DELETED)
        except ValueError as e:
            return StorageDeleteOutcome(status=StorageDeleteStatus.INVALID_PATH, detail=str(e))
        except PermissionError as e:
            return StorageDeleteOutcome(status=StorageDeleteStatus.PERMISSION_DENIED, detail=str(e))
        except OSError as e:
            return StorageDeleteOutcome(status=StorageDeleteStatus.IO_ERROR, detail=str(e))
        except Exception as e:
            return StorageDeleteOutcome(status=StorageDeleteStatus.UNAVAILABLE, detail=str(e))

    def delete_file(self, file_path: str) -> bool:
        """Delete a file from local storage if it exists."""
        outcome = self.delete_file_outcome(file_path)
        if not outcome.ok:
            logger.error(
                "Local storage removal failed (status=%s): %s",
                outcome.status.value,
                outcome.detail,
            )
        return outcome.ok
