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
