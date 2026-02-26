"""Database repository for poster ingestion."""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from datetime import datetime, timedelta

import asyncpg

from local_pulse.ingestion.core.storage_protocols import StorageBackendProtocol
from local_pulse.ingestion.core.types import IngestionMetadata
from local_pulse.shared.constants import UNKNOWN_REGION
from local_pulse.shared.locale_data import get_country_code
from local_pulse.shared.maps_url_builder import build_google_maps_url

logger = logging.getLogger(__name__)

STATUS_PENDING = "pending"
STATUS_ENRICHED = "enriched"
STATUS_COMPILED = "compiled"
VENUE_ITEM_PAIR_LENGTH = 2
GOOGLE_PLACES_PROVIDER = "google_places_autocomplete"


@dataclass(frozen=True)
class InsertPosterResult:
    """Result metadata for poster insertion/upsert."""

    poster_id: str
    status: str | None
    is_new: bool
    should_skip_enrichment: bool


@dataclass(frozen=True)
class VenueData:
    """Typed helper for venue metadata normalization and merge semantics."""

    values: dict[str, str] | None

    @classmethod
    def from_value(cls, value: object) -> VenueData:
        if not value:
            return cls(values=None)

        if isinstance(value, dict):
            normalized = {str(key): str(val) for key, val in value.items() if val is not None}
            return cls(values=normalized or None)

        if isinstance(value, str):
            try:
                return cls.from_value(json.loads(value))
            except (json.JSONDecodeError, TypeError, ValueError):
                logger.warning("Unable to parse venue_data JSON: %s", value)
                return cls(values=None)

        if isinstance(value, (list, tuple)):
            if not all(
                isinstance(item, (list, tuple)) and len(item) == VENUE_ITEM_PAIR_LENGTH
                for item in value
            ):
                logger.warning("Unexpected venue_data sequence type: %s", type(value))
                return cls(values=None)
            normalized = {
                str(key): str(mapped_value)
                for key, mapped_value in value
                if mapped_value is not None
            }
            return cls(values=normalized or None)

        logger.warning("Unexpected venue_data type: %s", type(value))
        return cls(values=None)

    @classmethod
    def from_metadata(cls, metadata: IngestionMetadata) -> VenueData:
        if not metadata.location_hint and not metadata.venue_place_id:
            return cls(values=None)

        maps_url = build_google_maps_url(
            None,
            metadata.location_hint,
            metadata.venue_place_id,
        )
        return cls(
            values={
                "address": metadata.location_hint or "",
                "place_id": metadata.venue_place_id or "",
                "google_maps_uri": maps_url or "",
                "provider": GOOGLE_PLACES_PROVIDER,
            }
        )

    def merge_missing(self, incoming: VenueData) -> VenueData:
        existing_values = self.values
        incoming_values = incoming.values
        if not incoming_values:
            return self
        if not existing_values:
            return incoming

        merged = dict(existing_values)
        for key, value in incoming_values.items():
            if not value:
                continue
            if not merged.get(key):
                merged[key] = value
        return VenueData(values=merged)

    @property
    def address(self) -> str | None:
        if not self.values:
            return None
        address = self.values.get("address")
        return address or None

    def to_json(self) -> str | None:
        return json.dumps(self.values) if self.values else None


@dataclass(frozen=True)
class PosterInsertContext:
    """Prepared insertion inputs derived from ingestion metadata."""

    text_hash: str
    time_interval: timedelta
    venue_data: VenueData
    region: str


@dataclass(frozen=True)
class PosterMetadataUpdate:
    """Prepared poster metadata update payload."""

    user_provided_urls: list[str] | None
    location_hint: str | None
    venue_data: VenueData
    extra_context: str | None
    ticketing_url: str | None
    uploaded_by: str | None
    region: str


@dataclass(frozen=True)
class PosterRepository:
    """Database operations for poster ingestion."""

    db_pool: asyncpg.Pool
    storage_backend: StorageBackendProtocol

    def _normalize_venue_data(self, value: object) -> dict[str, str] | None:
        return VenueData.from_value(value).values

    def _merge_venue_data(
        self,
        existing: object,
        incoming: object,
    ) -> dict[str, str] | None:
        existing_data = VenueData.from_value(existing)
        incoming_data = VenueData.from_value(incoming)
        return existing_data.merge_missing(incoming_data).values

    def _build_venue_data(self, metadata: IngestionMetadata) -> dict[str, str] | None:
        return VenueData.from_metadata(metadata).values

    def _derive_region(
        self,
        location_hint: str | None,
        venue_data: dict[str, str] | None,
    ) -> str:
        candidates = []
        if location_hint:
            candidates.append(location_hint)
        venue = VenueData.from_value(venue_data)
        if venue.address:
            candidates.append(venue.address)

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
            region=self._derive_region(metadata.location_hint, venue_data.values),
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
        return status in (STATUS_ENRICHED, STATUS_COMPILED)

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
            STATUS_PENDING,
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
            STATUS_ENRICHED,
            STATUS_COMPILED,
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

    @staticmethod
    def _merge_user_provided_urls(
        existing_urls: list[str] | None,
        incoming_urls: list[str] | None,
    ) -> list[str]:
        return list(dict.fromkeys([*(existing_urls or []), *(incoming_urls or [])]))

    def _build_metadata_update(
        self,
        *,
        row: asyncpg.Record,
        metadata: IngestionMetadata,
    ) -> PosterMetadataUpdate:
        merged_urls = self._merge_user_provided_urls(
            row.get("user_provided_urls"),
            metadata.user_provided_urls,
        )
        location_hint = row.get("location_hint") or metadata.location_hint
        venue_data = VenueData.from_value(row.get("venue_data")).merge_missing(
            VenueData.from_metadata(
                IngestionMetadata(
                    location_hint=location_hint,
                    venue_place_id=metadata.venue_place_id,
                )
            )
        )
        existing_region = row.get("region")
        region = (
            existing_region
            if existing_region and existing_region != UNKNOWN_REGION
            else self._derive_region(location_hint, venue_data.values)
        )
        return PosterMetadataUpdate(
            user_provided_urls=merged_urls or None,
            location_hint=location_hint,
            venue_data=venue_data,
            extra_context=row.get("extra_context") or metadata.extra_context,
            ticketing_url=row.get("ticketing_url") or metadata.ticketing_url,
            uploaded_by=row.get("uploaded_by") or metadata.uploaded_by,
            region=region,
        )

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

            update_payload = self._build_metadata_update(row=row, metadata=metadata)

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
                update_payload.user_provided_urls,
                update_payload.location_hint,
                update_payload.venue_data.to_json(),
                update_payload.extra_context,
                update_payload.ticketing_url,
                update_payload.uploaded_by,
                update_payload.region,
            )
