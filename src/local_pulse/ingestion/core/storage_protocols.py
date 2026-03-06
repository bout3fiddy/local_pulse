"""
Storage Backend Protocols

Purpose:
    Protocol definitions for storage backends.
    Separated to avoid circular imports.
"""

from typing import Protocol


class StorageBackendProtocol(Protocol):
    """Protocol for storage backends with URL retrieval."""

    def store_file(self, source_path: str, destination_key: str) -> str:
        """Store file and return accessible path/URL."""
        ...

    def get_public_url(self, file_path: str) -> str:
        """Get public URL for a stored file."""
        ...

    def delete_file(self, file_path: str) -> bool:
        """Delete a stored file if present."""
        ...


class StorageBackend(Protocol):
    """Protocol for storage backends (alias for backward compatibility)."""

    def store_file(self, source_path: str, destination_key: str) -> str:
        """
        Store file and return accessible path/URL.

        @param source_path: Local file path to upload
        @param destination_key: Destination key/path
        @return: Stored file path or storage URL
        """
        ...

    def delete_file(self, file_path: str) -> bool:
        """
        Delete a stored file if present.

        @param file_path: Stored file path/URL
        @return: True if deleted or missing, False otherwise
        """
        ...
