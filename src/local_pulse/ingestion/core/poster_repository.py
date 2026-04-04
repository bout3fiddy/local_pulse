"""Database repository for poster ingestion."""

import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

import asyncpg

from local_pulse.ingestion.core.local_storage import LocalStorageBackend
from local_pulse.ingestion.core.region_resolver import derive_region
from local_pulse.ingestion.core.storage_protocols import StorageBackendProtocol
from local_pulse.ingestion.core.types import IngestionMetadata
from local_pulse.ingestion.core.venue_data import VenueData
from local_pulse.shared.enrichment_constants import UNKNOWN_REGION
from local_pulse.shared.published_storage import (
    build_published_poster_url,
    iter_allowed_public_storage_base_urls,
)
from local_pulse.shared.settings import settings
from local_pulse.shared.status_constants import (
    POSTER_STATUS_COMPILED,
    POSTER_STATUS_ENRICHED,
    POSTER_STATUS_PENDING,
)

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class InsertPosterResult:
    """Result metadata for poster insertion/upsert."""

    poster_id: str
    status: str | None
    is_new: bool
    should_skip_enrichment: bool


@dataclass(frozen=True)
class PosterInsertContext:
    """Prepared insertion inputs derived from ingestion metadata."""

    text_hash: str
    time_interval: timedelta
    venue_data: VenueData
    region: str


@dataclass(frozen=True)
class PosterRepository:
    """Database operations for poster ingestion."""

    db_pool: asyncpg.Pool
    storage_backend: StorageBackendProtocol

    def _build_insert_context(
        self,
        *,
        content_hash: str,
        metadata: IngestionMetadata,
        processing_time: float,
    ) -> PosterInsertContext:
        venue_data = VenueData.from_metadata(metadata)
        return PosterInsertContext(
            text_hash=content_hash,
            time_interval=timedelta(seconds=processing_time),
            venue_data=venue_data,
            region=derive_region(metadata.location_hint, venue_data.values),
        )

    async def _find_existing_hash_row(
        self,
        conn: asyncpg.Connection,
        *,
        text_hash: str,
    ) -> asyncpg.Record | None:
        return await conn.fetchrow(
            """
            SELECT poster_id, status
            FROM posters
            WHERE text_hash = $1
            LIMIT 1
            """,
            text_hash,
        )

    @staticmethod
    def _should_skip_for_status(status: str | None) -> bool:
        return status in (POSTER_STATUS_ENRICHED, POSTER_STATUS_COMPILED)

    def _build_skip_result(self, row: asyncpg.Record) -> InsertPosterResult:
        status = row.get("status")
        poster_id = str(row["poster_id"])
        logger.info(
            "Hash match for poster_id=%s with status=%s - skipping upsert",
            poster_id,
            status,
        )
        return InsertPosterResult(
            poster_id=poster_id,
            status=status,
            is_new=False,
            should_skip_enrichment=True,
        )

    async def _upsert_poster_row(
        self,
        conn: asyncpg.Connection,
        *,
        stored_path: str,
        qr_url: str | None,
        metadata: IngestionMetadata,
        vision_model: str | None,
        published: bool,
        context: PosterInsertContext,
    ) -> asyncpg.Record | None:
        return await conn.fetchrow(
            """
            INSERT INTO posters (
                text_hash, file_path, processing_date, total_processing_time,
                vision_model, enrichment_providers, status,
                user_provided_urls, location_hint, venue_data, extra_context, ticketing_url,
                website_url, uploaded_by, region, published
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16)
            ON CONFLICT (text_hash) DO UPDATE SET
                file_path = EXCLUDED.file_path,
                user_provided_urls = EXCLUDED.user_provided_urls,
                location_hint = EXCLUDED.location_hint,
                venue_data = COALESCE(EXCLUDED.venue_data, posters.venue_data),
                extra_context = EXCLUDED.extra_context,
                ticketing_url = EXCLUDED.ticketing_url,
                status = EXCLUDED.status,
                uploaded_by = COALESCE(EXCLUDED.uploaded_by, posters.uploaded_by),
                region = COALESCE(
                    NULLIF(posters.region, $17),
                    EXCLUDED.region,
                    posters.region
                ),
                published = COALESCE(posters.published, EXCLUDED.published),
                updated_at = NOW()
            WHERE posters.status NOT IN ($18, $19)
            RETURNING poster_id, status, (xmax = 0) AS inserted
            """,
            context.text_hash,
            stored_path,
            datetime.now(),
            context.time_interval,
            vision_model,
            [],
            POSTER_STATUS_PENDING,
            metadata.user_provided_urls,
            metadata.location_hint,
            context.venue_data.to_json(),
            metadata.extra_context,
            metadata.ticketing_url,
            qr_url,
            metadata.uploaded_by,
            context.region,
            published,
            UNKNOWN_REGION,
            POSTER_STATUS_ENRICHED,
            POSTER_STATUS_COMPILED,
        )

    async def _resolve_upsert_result(
        self,
        conn: asyncpg.Connection,
        *,
        text_hash: str,
        row: asyncpg.Record | None,
    ) -> InsertPosterResult:
        if row:
            poster_id = str(row["poster_id"])
            status = row.get("status")
            is_new = bool(row.get("inserted"))
            logger.info("Created/updated poster_id=%s", poster_id)
            return InsertPosterResult(
                poster_id=poster_id,
                status=status,
                is_new=is_new,
                should_skip_enrichment=False,
            )

        fallback = await self._find_existing_hash_row(conn, text_hash=text_hash)
        poster_id = str(fallback["poster_id"]) if fallback else ""
        status = fallback.get("status") if fallback else None
        return InsertPosterResult(
            poster_id=poster_id,
            status=status,
            is_new=False,
            should_skip_enrichment=self._should_skip_for_status(status),
        )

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

    async def insert_poster(
        self,
        *,
        stored_path: str,
        content_hash: str,
        qr_url: str | None,
        metadata: IngestionMetadata,
        processing_time: float,
        vision_model: str | None = None,
        published: bool = True,
        conn: asyncpg.Connection | None = None,
    ) -> InsertPosterResult:
        if conn is None:
            async with self.db_pool.acquire() as db_conn:
                return await self._insert_poster_with_conn(
                    db_conn,
                    stored_path=stored_path,
                    content_hash=content_hash,
                    qr_url=qr_url,
                    metadata=metadata,
                    processing_time=processing_time,
                    vision_model=vision_model,
                    published=published,
                )

        return await self._insert_poster_with_conn(
            conn,
            stored_path=stored_path,
            content_hash=content_hash,
            qr_url=qr_url,
            metadata=metadata,
            processing_time=processing_time,
            vision_model=vision_model,
            published=published,
        )

    async def _insert_poster_with_conn(
        self,
        conn: asyncpg.Connection,
        *,
        stored_path: str,
        content_hash: str,
        qr_url: str | None,
        metadata: IngestionMetadata,
        processing_time: float,
        vision_model: str | None = None,
        published: bool = True,
    ) -> InsertPosterResult:
        context = self._build_insert_context(
            content_hash=content_hash,
            metadata=metadata,
            processing_time=processing_time,
        )
        existing = await self._find_existing_hash_row(conn, text_hash=context.text_hash)
        if existing and self._should_skip_for_status(existing.get("status")):
            return self._build_skip_result(existing)

        row = await self._upsert_poster_row(
            conn,
            stored_path=stored_path,
            qr_url=qr_url,
            metadata=metadata,
            vision_model=vision_model,
            published=published,
            context=context,
        )
        return await self._resolve_upsert_result(
            conn,
            text_hash=context.text_hash,
            row=row,
        )

    async def mark_failed(self, poster_id: str, reason: str) -> None:
        async with self.db_pool.acquire() as conn:
            await conn.execute(
                """
                UPDATE posters
                SET status = $2, failed_reason = $3, updated_at = NOW()
                WHERE poster_id = $1
                """,
                poster_id,
                "failed",
                reason,
            )
        logger.info("Marked poster_id=%s as failed", poster_id)
