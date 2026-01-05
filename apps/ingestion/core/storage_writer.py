"""Storage writer for ingestion pipeline."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path

from apps.ingestion.core.storage_protocols import StorageBackendProtocol

ACCEPTED_POSTERS_PREFIX = "accepted"
CONTENT_HASH_LENGTH = 12


@dataclass(frozen=True)
class StorageWriter:
    """Handle storing poster images in the configured backend."""

    backend: StorageBackendProtocol

    async def store(self, image_path: str, content_hash: str) -> str:
        """Store the poster file and return its public URL/path."""
        timestamp = datetime.now().strftime("%Y%m%d_%H%M%S")
        file_extension = Path(image_path).suffix
        hash_suffix = content_hash[:CONTENT_HASH_LENGTH]
        filename = f"{timestamp}_{hash_suffix}{file_extension}"
        destination_key = f"{ACCEPTED_POSTERS_PREFIX}/{filename}"

        return await asyncio.to_thread(
            self.backend.store_file,
            str(image_path),
            destination_key,
        )
