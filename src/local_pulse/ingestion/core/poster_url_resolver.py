"""Public URL resolution for stored posters."""

import logging
from dataclasses import dataclass

import asyncpg

from local_pulse.ingestion.core.local_storage import LocalStorageBackend
from local_pulse.ingestion.core.storage_protocols import StorageBackendProtocol
from local_pulse.shared.published_storage import (
    build_published_poster_url,
    iter_allowed_public_storage_base_urls,
)
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)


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

        allowed_public_base_urls = iter_allowed_public_storage_base_urls(
            settings.r2_public_url,
            settings.poster_cdn_public_url,
        )

        if str(file_path).startswith(("http://", "https://")):
            resolved_url = build_published_poster_url(
                str(file_path),
                storage_dir=settings.poster_storage_dir,
                allowed_public_base_urls=allowed_public_base_urls,
                logger=logger,
            )
            return resolved_url or None

        if isinstance(self.storage_backend, LocalStorageBackend):
            resolved_url = build_published_poster_url(
                str(file_path),
                storage_dir=str(self.storage_backend.base_dir),
                allowed_public_base_urls=allowed_public_base_urls,
                logger=logger,
            )
            return resolved_url or None

        return self.storage_backend.get_public_url(str(file_path))
