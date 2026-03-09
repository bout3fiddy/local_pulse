"""
Compiler Repository - Database Operations for Pulse Script Compilation

Purpose:
    Provides data access layer for the Pulse Script compiler, handling all
    database reads and writes related to compilation.

Design Principles:
    - DIP: Compiler depends on this abstraction, not direct DB access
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
class CompilationState:
    """State of compilation vs. context freshness."""

    compiled_pulse_script: str | None
    compiled_at: datetime | None
    context_updated_at: datetime | None

    def is_current(self) -> bool:
        """Return True when compiled script exists and is at least as fresh as context."""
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


class CompilerRepository:
    """
    Repository for Pulse Script compiler database operations.

    Handles:
    - Loading context documents from vision_analysis
    - Storing compiled Pulse Scripts to posters
    - Managing poster compilation status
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

    async def get_existing_pulse_script(self, poster_id: str) -> str | None:
        """
        Check if poster already has compiled Pulse Script.

        @param poster_id: UUID of poster
        @type poster_id: str
        @return: Existing Pulse Script or None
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

    async def get_compilation_state(self, poster_id: str) -> CompilationState:
        """
        Fetch compilation metadata for deciding whether to recompile.

        @param poster_id: UUID of poster
        @type poster_id: str
        @return: CompilationState with compiled script and timestamps
        @rtype: CompilationState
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
            return CompilationState(None, None, None)

        return CompilationState(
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

    async def store_pulse_script(self, poster_id: str, pulse_script: str) -> None:
        """
        Store compiled Pulse Script to posters table.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param pulse_script: Compiled Pulse Script markdown
        @type pulse_script: str
        """
        async with self.db_pool.acquire() as conn:
            await self._update_compiled_script(conn, poster_id, pulse_script)

        logger.debug(f"Stored Pulse Script for poster_id={poster_id}")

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

    async def store_compilation_result(
        self,
        poster_id: str,
        pulse_script: str,
        search_blob: dict[str, Any],
        *,
        status: str = "compiled",
        conn: asyncpg.Connection | None = None,
    ) -> None:
        """
        Store compiled script, search blob, and status in a single transaction.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param pulse_script: Compiled Pulse Script markdown
        @type pulse_script: str
        @param search_blob: Extracted search data (title, venue_city, etc.)
        @type search_blob: dict[str, Any]
        @param status: Poster status to set after compilation
        @type status: str
        """
        if conn is None:
            async with self.db_pool.acquire() as conn_ctx, conn_ctx.transaction():
                await self._store_compilation_result_with_conn(
                    conn_ctx,
                    poster_id,
                    pulse_script,
                    search_blob,
                    status=status,
                )
            return

        await self._store_compilation_result_with_conn(
            conn,
            poster_id,
            pulse_script,
            search_blob,
            status=status,
        )

    async def _store_compilation_result_with_conn(
        self,
        conn: asyncpg.Connection,
        poster_id: str,
        pulse_script: str,
        search_blob: dict[str, Any],
        *,
        status: str,
    ) -> None:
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
                # Malformed venue_data should not block compilation.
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
