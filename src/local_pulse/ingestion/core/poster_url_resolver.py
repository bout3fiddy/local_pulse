"""Public URL resolution for stored posters."""

from __future__ import annotations

from dataclasses import dataclass

import asyncpg

from local_pulse.ingestion.core.storage_protocols import StorageBackendProtocol


@dataclass(frozen=True)
class PosterUrlResolver:
    """Resolves a poster's public URL from its stored file path."""

    db_pool: asyncpg.Pool
    storage_backend: StorageBackendProtocol

    async def get_public_url(self, poster_id: str) -> str | None:
        """Return the public URL for *poster_id*, or ``None`` if not found."""
        async with self.db_pool.acquire() as conn:
            file_path = await conn.fetchval(
                "SELECT file_path FROM posters WHERE poster_id = $1 LIMIT 1",
                poster_id,
            )

        if not file_path:
            return None

        if str(file_path).startswith("http"):
            return str(file_path)

        return self.storage_backend.get_public_url(str(file_path))
