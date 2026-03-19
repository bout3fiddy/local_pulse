"""
Copywriter Repository - Database Operations for Event Copywriting

Purpose:
    Provides data access layer for the copywriter agent, handling all
    database reads and writes related to copywriting.

Design Principles:
    - DIP: Copywriter depends on this abstraction, not direct DB access
    - SRP: Single responsibility - database operations only
    - Composition: Uses db_pool (HAS-A) rather than inheriting BaseRepository
"""

import json
import logging
from dataclasses import dataclass
from datetime import datetime, tzinfo
from functools import lru_cache
from typing import Any
from zoneinfo import ZoneInfo

import asyncpg

from local_pulse.pipeline.enrichment.repositories.base_repository import StatusUpdater
from local_pulse.shared.entity_types import EntityType
from local_pulse.shared.maps_url_builder import build_google_maps_url
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)


@lru_cache(maxsize=1)
def get_default_timezone() -> ZoneInfo:
    return ZoneInfo(settings.default_timezone)


def _normalize_datetime(value: datetime, *, target_tz: tzinfo | None) -> datetime:
    """Normalize datetimes for safe comparison across tz-aware/naive values."""
    if value.tzinfo is None:
        localized = value.replace(tzinfo=get_default_timezone())
        if target_tz is None:
            return localized
        return localized.astimezone(target_tz)
    if target_tz is None:
        return value
    return value.astimezone(target_tz)


@dataclass(frozen=True)
class CopywriterState:
    """State of copywriter output vs. context freshness."""

    compiled_pulse_script: str | None
    compiled_at: datetime | None
    context_updated_at: datetime | None

    def is_current(self) -> bool:
        """Return True when output exists and is at least as fresh as context."""
        if not self.compiled_pulse_script:
            return False
        if self.context_updated_at is None:
            return True
        if self.compiled_at is None:
            return False
        if self.compiled_at.tzinfo is None and self.context_updated_at.tzinfo is None:
            return self.compiled_at >= self.context_updated_at
        target_tz = self.context_updated_at.tzinfo or self.compiled_at.tzinfo
        normalized_compiled = _normalize_datetime(self.compiled_at, target_tz=target_tz)
        normalized_context = _normalize_datetime(
            self.context_updated_at,
            target_tz=target_tz,
        )
        return normalized_compiled >= normalized_context


class CopywriterRepository:
    """
    Repository for copywriter database operations.

    Handles:
    - Loading context documents from vision_analysis
    - Storing copywriter output to posters
    - Managing poster status
    - Storing search blobs for event discovery

    Uses composition (HAS-A db_pool) rather than inheritance for database access.
    """

    def __init__(
        self,
        db_pool: asyncpg.Pool,
        status_updater: StatusUpdater | None = None,
    ) -> None:
        """
        Initialize repository with database pool and status updater.

        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        @param status_updater: Optional status updater service (created if not provided)
        @type status_updater: StatusUpdater | None
        """
        self.db_pool = db_pool
        self._status_updater = status_updater or StatusUpdater(db_pool)

    # --- Private database helper methods (composition over inheritance) ---

    async def _execute(self, query: str, *args: Any) -> str:
        """Execute a query that doesn't return results."""
        async with self.db_pool.acquire() as conn:
            return await conn.execute(query, *args)

    async def _fetch_one(self, query: str, *args: Any) -> asyncpg.Record | None:
        """Execute a query and return a single row."""
        async with self.db_pool.acquire() as conn:
            return await conn.fetchrow(query, *args)

    async def get_existing_output(self, poster_id: str) -> str | None:
        """
        Check if poster already has copywriter output.

        @param poster_id: UUID of poster
        @type poster_id: str
        @return: Existing output or None
        @rtype: Optional[str]
        """
        query = """
            SELECT compiled_pulse_script
            FROM posters
            WHERE poster_id = $1 AND compiled_pulse_script IS NOT NULL
            LIMIT 1
        """

        row = await self._fetch_one(query, poster_id)

        return row["compiled_pulse_script"] if row else None

    async def get_copywriter_state(self, poster_id: str) -> CopywriterState:
        """
        Fetch copywriter metadata for deciding whether to rewrite.

        @param poster_id: UUID of poster
        @type poster_id: str
        @return: CopywriterState with output and timestamps
        @rtype: CopywriterState
        """
        query = """
            SELECT
                p.compiled_pulse_script,
                p.compiled_at,
                v.updated_at AS context_updated_at
            FROM posters p
            LEFT JOIN vision_analysis v ON v.poster_id = p.poster_id
            WHERE p.poster_id = $1
            LIMIT 1
        """

        row = await self._fetch_one(query, poster_id)
        if not row:
            return CopywriterState(None, None, None)

        return CopywriterState(
            compiled_pulse_script=row.get("compiled_pulse_script"),
            compiled_at=row.get("compiled_at"),
            context_updated_at=row.get("context_updated_at"),
        )

    async def load_context_document(self, poster_id: str) -> str | None:
        """
        Load context document from vision_analysis.

        @param poster_id: UUID of poster
        @type poster_id: str
        @return: Context document string or None
        @rtype: Optional[str]
        """
        query = """
            SELECT context_document
            FROM vision_analysis
            WHERE poster_id = $1
            LIMIT 1
        """

        row = await self._fetch_one(query, poster_id)

        if not row or not row["context_document"]:
            return None

        return row["context_document"]

    async def load_poster_region(self, poster_id: str) -> str | None:
        """
        Load stored poster region for date parsing.

        @param poster_id: UUID of poster
        @type poster_id: str
        @return: Region code string or None
        @rtype: Optional[str]
        """
        query = """
            SELECT region
            FROM posters
            WHERE poster_id = $1
            LIMIT 1
        """
        row = await self._fetch_one(query, poster_id)
        if not row:
            return None
        return row.get("region")

    async def load_vision_data(
        self,
        poster_id: str,
    ) -> tuple[dict[str, Any] | None, dict[str, Any] | None, dict[str, Any] | None]:
        """Load structured vision data for search blob assembly.

        Returns the extracted events, entities, and vision context stored
        during pre-enrichment.  These carry all the fields the search blob
        needs without reparsing compiled markdown.

        @param poster_id: UUID of poster
        @return: (extracted_events_list | None,
                  extracted_entities_list | None,
                  vision_context_dict | None)
        """
        query = """
            SELECT
                extracted_events,
                extracted_entities,
                vision_context
            FROM vision_analysis
            WHERE poster_id = $1
            LIMIT 1
        """
        row = await self._fetch_one(query, poster_id)
        if not row:
            return None, None, None

        events_raw = row.get("extracted_events")
        entities_raw = row.get("extracted_entities")
        context_raw = row.get("vision_context")

        events = self._parse_json_field(events_raw)
        entities = self._parse_json_field(entities_raw)
        vision_context = self._parse_json_field(context_raw)

        return events, entities, vision_context

    @staticmethod
    def _parse_json_field(value: Any) -> Any | None:
        """Parse a JSON column value that may arrive as str, dict, or list."""
        if value is None:
            return None
        if isinstance(value, (dict, list)):
            return value
        if isinstance(value, str):
            try:
                return json.loads(value)
            except json.JSONDecodeError:
                return None
        return None

    async def load_venue_data(
        self,
        poster_id: str,
    ) -> dict[str, Any] | None:
        """Load venue_data JSON from the posters table.

        Public facade over the private ``_load_venue_data`` helper.

        @param poster_id: UUID of poster
        @return: Parsed venue data dict or None
        """
        return await self._load_venue_data(poster_id)

    async def store_output(self, poster_id: str, pulse_script: str) -> None:
        """
        Store copywriter output to posters table.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param pulse_script: Generated output markdown
        @type pulse_script: str
        """
        async with self.db_pool.acquire() as conn:
            await self._update_compiled_script(conn, poster_id, pulse_script)

        logger.debug(f"Stored copywriter output for poster_id={poster_id}")

    async def store_structured_output(
        self,
        poster_id: str,
        *,
        event_data: dict[str, Any],
        entities_data: list[dict[str, Any]],
        search_blob: dict[str, Any],
        conn: asyncpg.Connection | None = None,
    ) -> None:
        """Store structured copywriter output to events, entities, and posters.

        All writes happen in a single transaction for atomicity.

        @param poster_id: UUID of poster
        @param event_data: Structured event fields (description_paragraphs, tags, etc.)
        @param entities_data: List of entity dicts with description and urls
        @param search_blob: Extracted search data for discovery
        """
        if conn is not None:
            await self._store_structured_with_conn(
                conn, poster_id, event_data, entities_data, search_blob
            )
            return

        async with self.db_pool.acquire() as conn_ctx, conn_ctx.transaction():
            await self._store_structured_with_conn(
                conn_ctx, poster_id, event_data, entities_data, search_blob
            )

    async def _store_structured_with_conn(
        self,
        conn: asyncpg.Connection,
        poster_id: str,
        event_data: dict[str, Any],
        entities_data: list[dict[str, Any]],
        search_blob: dict[str, Any],
    ) -> None:
        # 1. Update events table with structured fields
        await conn.execute(
            """
            UPDATE events
            SET description = COALESCE($2, description),
                description_paragraphs = $3,
                genre_tags = $4,
                vibe_tags = $5,
                type_tags = $6,
                lineup_text = $7,
                embed_urls = $8::jsonb
            WHERE poster_id = $1
            """,
            poster_id,
            event_data.get("description"),
            event_data.get("description_paragraphs", []),
            event_data.get("genre_tags", []),
            event_data.get("vibe_tags", []),
            event_data.get("type_tags", []),
            event_data.get("lineup_text"),
            json.dumps(event_data.get("embed_urls", [])),
        )

        # 2. Update entities with description and urls (match by name + type, case-insensitive)
        for entity in entities_data:
            entity_name = entity.get("name")
            if not entity_name:
                continue
            entity_urls = entity.get("urls")
            # Normalize copywriter labels ("Artist") to canonical DB values ("musical_performer")
            raw_type = entity.get("entity_type", "unknown")
            canonical_type = EntityType.normalize(raw_type).value
            await conn.execute(
                """
                UPDATE entities
                SET description = COALESCE($3, description),
                    urls = COALESCE($4::jsonb, urls)
                WHERE poster_id = $1
                  AND LOWER(name) = LOWER($2)
                  AND entity_type = $5
                """,
                poster_id,
                entity_name,
                entity.get("description"),
                json.dumps(entity_urls) if entity_urls else None,
                canonical_type,
            )

        # 3. Store search_blob and update status
        await self._store_copywriter_result_with_conn(
            conn, poster_id, None, search_blob, status="compiled"
        )

        # 4. Set copywriter version marker
        await conn.execute(
            """
            UPDATE posters
            SET copywriter_version = 'structured_v1',
                updated_at = NOW()
            WHERE poster_id = $1
            """,
            poster_id,
        )

    async def store_search_blob(self, poster_id: str, search_blob: dict[str, Any]) -> None:
        """
        Store search blob for event discovery.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param search_blob: Extracted search data (title, venue_city, etc.)
        @type search_blob: dict[str, Any]
        """
        await self._guard_and_store_search_blob(
            poster_id=poster_id,
            search_blob=search_blob,
        )

    async def store_copywriter_result(
        self,
        poster_id: str,
        pulse_script: str,
        search_blob: dict[str, Any],
        *,
        status: str = "compiled",
        conn: asyncpg.Connection | None = None,
    ) -> None:
        """
        Store output, search blob, and status in a single transaction.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param pulse_script: Generated output markdown
        @type pulse_script: str
        @param search_blob: Extracted search data (title, venue_city, etc.)
        @type search_blob: dict[str, Any]
        @param status: Poster status to set after copywriting
        @type status: str
        """
        if conn is None:
            async with self.db_pool.acquire() as conn_ctx, conn_ctx.transaction():
                await self._store_copywriter_result_with_conn(
                    conn_ctx,
                    poster_id,
                    pulse_script,
                    search_blob,
                    status=status,
                )
            return

        await self._store_copywriter_result_with_conn(
            conn,
            poster_id,
            pulse_script,
            search_blob,
            status=status,
        )

    async def _store_copywriter_result_with_conn(
        self,
        conn: asyncpg.Connection,
        poster_id: str,
        pulse_script: str | None,
        search_blob: dict[str, Any],
        *,
        status: str,
    ) -> None:
        if pulse_script is not None:
            await self._update_compiled_script(conn, poster_id, pulse_script)

        await self._guard_and_store_search_blob(
            poster_id=poster_id,
            search_blob=search_blob,
            conn=conn,
        )

        await self._update_status(conn, poster_id, status)

    async def _guard_and_store_search_blob(
        self,
        *,
        poster_id: str,
        search_blob: dict[str, Any] | None,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        """Apply storage guard once, then persist with either provided or acquired connection."""
        if not self._should_store_search_blob(poster_id, search_blob):
            return
        if search_blob is None:
            return

        if conn is not None:
            await self._store_search_blob_with_conn(conn, poster_id, search_blob)
            return

        async with self.db_pool.acquire() as conn_ctx:
            await self._store_search_blob_with_conn(conn_ctx, poster_id, search_blob)

    async def _load_venue_data(
        self,
        poster_id: str,
        *,
        conn: asyncpg.Connection | None = None,
    ) -> dict[str, Any] | None:
        query = """
            SELECT venue_data
            FROM posters
            WHERE poster_id = $1
            LIMIT 1
        """

        if conn is None:
            row = await self._fetch_one(query, poster_id)
        else:
            row = await conn.fetchrow(query, poster_id)
        if not row:
            return None

        venue_data = row.get("venue_data")
        if isinstance(venue_data, dict):
            return venue_data
        if isinstance(venue_data, str):
            try:
                parsed = json.loads(venue_data)
                return parsed if isinstance(parsed, dict) else None
            except json.JSONDecodeError:
                # Malformed venue_data should not block copywriting.
                return None
        return None

    async def _store_search_blob_with_conn(
        self,
        conn: asyncpg.Connection,
        poster_id: str,
        search_blob: dict[str, Any],
    ) -> None:
        venue_data = await self._load_venue_data(poster_id, conn=conn)
        prepared = self._prepare_search_blob(search_blob, venue_data)
        await conn.execute(
            """
            UPDATE posters
            SET search_blob = $1::jsonb, updated_at = NOW()
            WHERE poster_id = $2
            """,
            json.dumps(prepared),
            poster_id,
        )

        logger.info(
            "   Stored search_blob: title='%s', city='%s'",
            prepared.get("title"),
            prepared.get("venue_city"),
        )

    async def _update_compiled_script(
        self,
        conn: asyncpg.Connection,
        poster_id: str,
        pulse_script: str,
    ) -> None:
        await conn.execute(
            """
            UPDATE posters
            SET compiled_pulse_script = $1,
                compiled_at = NOW(),
                updated_at = NOW()
            WHERE poster_id = $2
            """,
            pulse_script,
            poster_id,
        )

    async def _update_status(
        self,
        conn: asyncpg.Connection,
        poster_id: str,
        status: str,
    ) -> None:
        await self._status_updater.update_poster_status_with_conn(conn, poster_id, status)

    def _should_store_search_blob(
        self,
        poster_id: str,
        search_blob: dict[str, Any] | None,
    ) -> bool:
        if not search_blob or not isinstance(search_blob, dict) or not search_blob.get("title"):
            logger.warning(
                "Could not store search_blob for poster_id=%s - missing title",
                poster_id,
            )
            return False
        return True

    def _prepare_search_blob(
        self,
        search_blob: dict[str, Any],
        venue_data: dict[str, Any] | None,
    ) -> dict[str, Any]:
        updated = dict(search_blob)
        if venue_data:
            updated = self._merge_venue_data(updated, venue_data)
        elif not updated.get("venue_maps_url"):
            maps_url = build_google_maps_url(
                updated.get("venue_name") if isinstance(updated.get("venue_name"), str) else None,
                updated.get("venue_address")
                if isinstance(updated.get("venue_address"), str)
                else None,
                updated.get("venue_place_id")
                if isinstance(updated.get("venue_place_id"), str)
                else None,
            )
            if maps_url:
                updated["venue_maps_url"] = maps_url

        return updated

    def _merge_venue_data(
        self,
        search_blob: dict[str, Any],
        venue_data: dict[str, Any],
    ) -> dict[str, Any]:
        updated = dict(search_blob)
        venue_name = venue_data.get("name") or updated.get("venue_name")
        venue_address = venue_data.get("address") or updated.get("venue_address")
        place_id = (
            venue_data.get("place_id") or venue_data.get("id") or updated.get("venue_place_id")
        )

        if venue_name and not updated.get("venue_name"):
            updated["venue_name"] = venue_name
        if venue_address and not updated.get("venue_address"):
            updated["venue_address"] = venue_address

        maps_url = venue_data.get("google_maps_uri") or build_google_maps_url(
            venue_name if isinstance(venue_name, str) else None,
            venue_address if isinstance(venue_address, str) else None,
            place_id if isinstance(place_id, str) else None,
        )
        if maps_url and not updated.get("venue_maps_url"):
            updated["venue_maps_url"] = maps_url
        if place_id and not updated.get("venue_place_id"):
            updated["venue_place_id"] = place_id

        return updated

    async def update_poster_status(self, poster_id: str, status: str) -> None:
        """Update poster status (delegates to status updater)."""
        await self._status_updater.update_poster_status(poster_id, status)
