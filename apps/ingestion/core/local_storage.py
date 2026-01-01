"""
Local Filesystem Storage Backend

Purpose:
    Provides local filesystem storage for poster files during development
    and Railway deployments.
"""

import logging
import shutil
from pathlib import Path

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

    def delete_file(self, file_path: str) -> bool:
        """Delete a file from local storage if it exists."""
        try:
            path = Path(file_path)
            if not path.is_absolute():
                safe_key = validate_destination_key(file_path)
                path = (self.base_dir / safe_key).resolve()

            base_resolved = self.base_dir.resolve()
            if not str(path).startswith(str(base_resolved)):
                raise ValueError("Invalid file path: path escapes base directory")

            if not path.exists():
                return True

            path.unlink()
            logger.info(f"Deleted local file: {path}")
            return True
        except Exception as e:
            logger.error(f"Local storage removal failed: {e}")
            return False
