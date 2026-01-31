"""Database repository for poster ingestion."""

from __future__ import annotations

import hashlib
import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

import asyncpg
import numpy as np

from apps.ingestion.core.storage_protocols import StorageBackendProtocol
from apps.ingestion.core.types import IngestionMetadata
from apps.shared.constants import UNKNOWN_REGION
from apps.shared.database import register_pgvector
from apps.shared.locale_data import get_country_code
from apps.shared.maps_url_builder import build_google_maps_url
from apps.shared.settings import settings

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ENRICHED = "enriched"
STATUS_COMPILED = "compiled"
VENUE_ITEM_PAIR_LENGTH = 2


@dataclass(frozen=True)
class InsertPosterResult:
    """Result metadata for poster insertion/upsert."""

    poster_id: str
    status: str | None
    is_new: bool
    should_skip_enrichment: bool


@dataclass(frozen=True)
class PosterRepository:
    """Database operations for poster ingestion."""

    db_pool: asyncpg.Pool
    storage_backend: StorageBackendProtocol

    def _normalize_venue_data(self, value: object) -> dict[str, str] | None:
        if not value:
            return None
        if isinstance(value, dict):
            return {str(key): str(val) for key, val in value.items() if val is not None}
        if isinstance(value, str):
            try:
                return self._normalize_venue_data(json.loads(value))
            except Exception:
                logger.warning("Unable to parse venue_data JSON: %s", value)
                return None
        if isinstance(value, (list, tuple)):
            if all(
                isinstance(item, (list, tuple)) and len(item) == VENUE_ITEM_PAIR_LENGTH
                for item in value
            ):
                return {str(key): str(val) for key, val in value if val is not None}
            logger.warning("Unexpected venue_data sequence type: %s", type(value))
            return None
        logger.warning("Unexpected venue_data type: %s", type(value))
        return None

    def _merge_venue_data(
        self,
        existing: object,
        incoming: object,
    ) -> dict[str, str] | None:
        existing_data = self._normalize_venue_data(existing)
        incoming_data = self._normalize_venue_data(incoming)

        if not incoming_data:
            return existing_data
        if not existing_data:
            return incoming_data

        merged = dict(existing_data)
        for key, value in incoming_data.items():
            if not value:
                continue
            if not merged.get(key):
                merged[key] = value
        return merged

    def _build_venue_data(self, metadata: IngestionMetadata) -> dict[str, str] | None:
        if not metadata.location_hint and not metadata.venue_place_id:
            return None

        maps_url = build_google_maps_url(
            None,
            metadata.location_hint,
            metadata.venue_place_id,
        )

        venue_data = {
            "address": metadata.location_hint or "",
            "place_id": metadata.venue_place_id or "",
            "google_maps_uri": maps_url or "",
            "provider": "google_places_autocomplete",
        }
        return venue_data

    def _derive_region(
        self,
        location_hint: str | None,
        venue_data: dict[str, str] | None,
    ) -> str:
        candidates = []
        if location_hint:
            candidates.append(location_hint)
        if venue_data and venue_data.get("address"):
            candidates.append(venue_data["address"])

        for candidate in candidates:
            region = self._extract_region_from_hint(candidate)
            if region:
                return region

        return UNKNOWN_REGION

    def _extract_region_from_hint(self, location_hint: str | None) -> str | None:
        if not location_hint:
            return None

        parts = [part.strip() for part in location_hint.split(",") if part.strip()]
        for part in reversed(parts):
            region = get_country_code(part)
            if region:
                return region

        return get_country_code(location_hint)

    async def get_public_url(self, poster_id: str) -> str | None:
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

    async def insert_poster(
        self,
        *,
        stored_path: str,
        embedding: np.ndarray,
        qr_url: str | None,
        metadata: IngestionMetadata,
        processing_time: float,
        vision_model: str | None = None,
        embedding_model: str | None = None,
        published: bool = True,
        conn: asyncpg.Connection | None = None,
    ) -> InsertPosterResult:
        if conn is None:
            async with self.db_pool.acquire() as db_conn:
                return await self._insert_poster_with_conn(
                    db_conn,
                    stored_path=stored_path,
                    embedding=embedding,
                    qr_url=qr_url,
                    metadata=metadata,
                    processing_time=processing_time,
                    vision_model=vision_model,
                    embedding_model=embedding_model,
                    published=published,
                )

        return await self._insert_poster_with_conn(
            conn,
            stored_path=stored_path,
            embedding=embedding,
            qr_url=qr_url,
            metadata=metadata,
            processing_time=processing_time,
            vision_model=vision_model,
            embedding_model=embedding_model,
            published=published,
        )

    async def _insert_poster_with_conn(
        self,
        conn: asyncpg.Connection,
        *,
        stored_path: str,
        embedding: np.ndarray,
        qr_url: str | None,
        metadata: IngestionMetadata,
        processing_time: float,
        vision_model: str | None = None,
        embedding_model: str | None = None,
        published: bool = True,
    ) -> InsertPosterResult:
        time_interval = timedelta(seconds=processing_time)
        embedding_list = embedding.tolist()
        embedding_bytes = embedding.tobytes()
        text_hash = hashlib.md5(embedding_bytes, usedforsecurity=False).hexdigest()
        venue_data = self._build_venue_data(metadata)
        region = self._derive_region(metadata.location_hint, venue_data)
        venue_data_json = json.dumps(venue_data) if venue_data else None

        await register_pgvector(conn)

        existing = await conn.fetchrow(
            """
            SELECT poster_id, status
            FROM posters
            WHERE text_hash = $1
            LIMIT 1
            """,
            text_hash,
        )

        if existing:
            existing_status = existing.get("status")
            if existing_status in (STATUS_ENRICHED, STATUS_COMPILED):
                poster_id = str(existing["poster_id"])
                logger.info(
                    "Hash match for poster_id=%s with status=%s - skipping upsert",
                    poster_id,
                    existing_status,
                )
                return InsertPosterResult(
                    poster_id=poster_id,
                    status=existing_status,
                    is_new=False,
                    should_skip_enrichment=True,
                )

        row = await conn.fetchrow(
            """
            INSERT INTO posters (
                text_hash, file_path, processing_date, total_processing_time,
                vision_model, enrichment_providers, status,
                embedding_mobilenet, embedding_model, embedding_extracted_at,
                user_provided_urls, location_hint, venue_data, extra_context, ticketing_url,
                website_url, uploaded_by, region, published
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15, $16, $17, $18, $19)
            ON CONFLICT (text_hash) DO UPDATE SET
                file_path = EXCLUDED.file_path,
                embedding_mobilenet = EXCLUDED.embedding_mobilenet,
                embedding_model = EXCLUDED.embedding_model,
                embedding_extracted_at = EXCLUDED.embedding_extracted_at,
                user_provided_urls = EXCLUDED.user_provided_urls,
                location_hint = EXCLUDED.location_hint,
                venue_data = COALESCE(EXCLUDED.venue_data, posters.venue_data),
                extra_context = EXCLUDED.extra_context,
                ticketing_url = EXCLUDED.ticketing_url,
                status = EXCLUDED.status,
                uploaded_by = COALESCE(EXCLUDED.uploaded_by, posters.uploaded_by),
                region = COALESCE(
                    NULLIF(posters.region, $20),
                    EXCLUDED.region,
                    posters.region
                ),
                published = COALESCE(posters.published, EXCLUDED.published),
                updated_at = NOW()
            WHERE posters.status NOT IN ($21, $22)
            RETURNING poster_id, status, (xmax = 0) AS inserted
            """,
            text_hash,
            stored_path,
            datetime.now(),
            time_interval,
            vision_model,
            [],
            STATUS_PENDING,
            embedding_list,
            embedding_model or settings.default_embedding_model,
            datetime.now(),
            metadata.user_provided_urls,
            metadata.location_hint,
            venue_data_json,
            metadata.extra_context,
            metadata.ticketing_url,
            qr_url,
            metadata.uploaded_by,
            region,
            published,
            UNKNOWN_REGION,
            STATUS_ENRICHED,
            STATUS_COMPILED,
        )

        if not row:
            fallback = await conn.fetchrow(
                """
                SELECT poster_id, status
                FROM posters
                WHERE text_hash = $1
                LIMIT 1
                """,
                text_hash,
            )
            poster_id = str(fallback["poster_id"]) if fallback else ""
            status = fallback.get("status") if fallback else None
            return InsertPosterResult(
                poster_id=poster_id,
                status=status,
                is_new=False,
                should_skip_enrichment=status in (STATUS_ENRICHED, STATUS_COMPILED),
            )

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

    async def delete_poster(self, poster_id: str) -> None:
        async with self.db_pool.acquire() as conn:
            await conn.execute("DELETE FROM posters WHERE poster_id = $1", poster_id)
        logger.info("Deleted stuck poster: %s", poster_id)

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

    async def merge_metadata_if_missing(
        self,
        poster_id: str,
        metadata: IngestionMetadata,
    ) -> None:
        if not metadata:
            return

        async with self.db_pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT user_provided_urls, location_hint, venue_data, extra_context, ticketing_url, uploaded_by, region
                FROM posters
                WHERE poster_id = $1
                LIMIT 1
                """,
                poster_id,
            )

            if not row:
                return

            existing_urls = row.get("user_provided_urls") or []
            incoming_urls = metadata.user_provided_urls or []
            merged_urls = list(dict.fromkeys([*existing_urls, *incoming_urls]))

            location_hint = row.get("location_hint") or metadata.location_hint
            existing_venue_data = row.get("venue_data")
            venue_metadata = IngestionMetadata(
                location_hint=location_hint,
                venue_place_id=metadata.venue_place_id,
            )
            incoming_venue_data = self._build_venue_data(venue_metadata)
            venue_data = self._merge_venue_data(existing_venue_data, incoming_venue_data)
            extra_context = row.get("extra_context") or metadata.extra_context
            ticketing_url = row.get("ticketing_url") or metadata.ticketing_url
            uploaded_by = row.get("uploaded_by") or metadata.uploaded_by
            existing_region = row.get("region")
            derived_region = self._derive_region(location_hint, venue_data)
            region = (
                existing_region
                if existing_region and existing_region != UNKNOWN_REGION
                else derived_region
            )

            await conn.execute(
                """
                UPDATE posters
                SET user_provided_urls = $2,
                    location_hint = $3,
                    venue_data = $4,
                    extra_context = $5,
                    ticketing_url = $6,
                    uploaded_by = $7,
                    region = $8,
                    updated_at = NOW()
                WHERE poster_id = $1
                """,
                poster_id,
                merged_urls or None,
                location_hint,
                json.dumps(venue_data) if venue_data else None,
                extra_context,
                ticketing_url,
                uploaded_by,
                region,
            )
