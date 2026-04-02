"""
Organizer Agent Storage Service - Single Responsibility for organizer agent analysis persistence.

Purpose:
    Handles storage of organizer agent analysis results to database.
    Consolidates duplicate INSERT/UPDATE logic from PreEnrichmentProcessor.

Responsibilities:
    - Store successful organizer agent analysis results
    - Store rejected poster analysis results
    - Register new event types

Design Principles:
    - SRP: Only handles organizer agent result persistence
    - DRY: Single implementation for storing organizer agent results
"""

import json
import logging
from dataclasses import dataclass
from typing import Any

import asyncpg

logger = logging.getLogger(__name__)


# Constants
PROMPT_VERSION = "stage2_pre_enrichment_v2"
MAX_EVENT_TYPES = 200
MISSING_TABLE_SQLSTATE = "42P01"


@dataclass
class OrganizerAgentStorageInput:
    """Input data for storing organizer agent results."""

    poster_id: str
    vision_model: str
    vision_result: dict[str, Any]
    context_doc: str
    processing_time: float
    is_safe: bool = True
    rejection_reason: str | None = None
    rejection_details: str | None = None


class OrganizerAgentStorage:
    """
    Service for persisting organizer agent analysis results.

    Consolidates the duplicate INSERT/UPDATE logic for storing organizer agent results
    in both successful and rejection cases.
    """

    def __init__(self, db_pool: asyncpg.Pool) -> None:
        """
        Initialize organizer agent storage service.

        @param db_pool: Database connection pool
        """
        self.db_pool = db_pool
        self._event_type_registry_available: bool | None = None
        self._event_types_table_available: bool | None = None

    async def _execute(
        self,
        query: str,
        *args: Any,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        """
        Execute a database query that doesn't return data.

        @param query: SQL query string with positional parameters
        @param args: Query arguments
        """
        if conn is None:
            async with self.db_pool.acquire() as conn_ctx:
                await conn_ctx.execute(query, *args)
            return

        await conn.execute(query, *args)

    async def _fetch_all(self, query: str, *args: Any) -> list[asyncpg.Record]:
        """
        Execute a database query and fetch all results.

        @param query: SQL query string with positional parameters
        @param args: Query arguments
        @return: List of database records
        """
        async with self.db_pool.acquire() as conn:
            return await conn.fetch(query, *args)

    async def _get_event_type_table_capabilities(self) -> tuple[bool, bool]:
        if (
            self._event_type_registry_available is not None
            and self._event_types_table_available is not None
        ):
            return (
                self._event_type_registry_available,
                self._event_types_table_available,
            )

        rows = await self._fetch_all(
            """
            SELECT
                to_regclass('public.event_types_registry') IS NOT NULL AS has_registry,
                to_regclass('public.event_types') IS NOT NULL AS has_event_types
            """
        )
        row = rows[0] if rows else {"has_registry": False, "has_event_types": False}
        self._event_type_registry_available = bool(row["has_registry"])
        self._event_types_table_available = bool(row["has_event_types"])
        return self._event_type_registry_available, self._event_types_table_available

    @staticmethod
    def _is_missing_table_error(error: Exception) -> bool:
        return (
            isinstance(error, asyncpg.UndefinedTableError)
            or getattr(error, "sqlstate", None) == MISSING_TABLE_SQLSTATE
        )

    async def _register_event_type_registry(self, event_type: str) -> None:
        await self._execute(
            """
            INSERT INTO event_types_registry (event_type, display_name, created_at)
            VALUES ($1, $1, NOW())
            ON CONFLICT (event_type) DO NOTHING
            """,
            event_type,
        )

    async def _register_event_type_usage(self, event_type: str) -> None:
        await self._execute(
            """
            INSERT INTO event_types (event_type, usage_count, created_at, updated_at)
            VALUES ($1, 1, NOW(), NOW())
            ON CONFLICT (event_type) DO UPDATE SET
                usage_count = event_types.usage_count + 1,
                updated_at = NOW()
            """,
            event_type,
        )

    async def store(
        self,
        input_data: OrganizerAgentStorageInput,
        *,
        conn: asyncpg.Connection | None = None,
    ) -> None:
        """
        Store organizer agent analysis result to database.

        Handles both successful results and rejected posters.
        Uses UPSERT to update existing records if present.

        @param input_data: Organizer agent storage input data
        """
        payload = self._prepare_storage_payload(input_data)

        query = """
            INSERT INTO vision_analysis (
                poster_id,
                vision_model,
                prompt_version,
                vision_result,
                poster_text,
                extracted_entities,
                extracted_events,
                vision_context,
                event_type,
                context_document,
                processing_time,
                is_safe,
                rejection_reason,
                rejection_details
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14)
            ON CONFLICT (poster_id) DO UPDATE SET
                vision_model = EXCLUDED.vision_model,
                prompt_version = EXCLUDED.prompt_version,
                vision_result = EXCLUDED.vision_result,
                poster_text = EXCLUDED.poster_text,
                extracted_entities = EXCLUDED.extracted_entities,
                extracted_events = EXCLUDED.extracted_events,
                vision_context = EXCLUDED.vision_context,
                event_type = EXCLUDED.event_type,
                context_document = EXCLUDED.context_document,
                processing_time = EXCLUDED.processing_time,
                is_safe = EXCLUDED.is_safe,
                rejection_reason = EXCLUDED.rejection_reason,
                rejection_details = EXCLUDED.rejection_details,
                updated_at = NOW()
        """

        await self._execute(
            query,
            input_data.poster_id,
            input_data.vision_model,
            PROMPT_VERSION,
            payload["vision_result_json"],
            payload["poster_text"],
            payload["entities_json"],
            payload["events_json"],
            payload["vision_context_json"],
            payload["event_type"],
            input_data.context_doc,
            input_data.processing_time,
            input_data.is_safe,
            input_data.rejection_reason,
            input_data.rejection_details,
            conn=conn,
        )

        if input_data.is_safe:
            logger.info("✅ Results stored to vision_analysis table")
        else:
            logger.info(
                f"❌ Rejection stored to vision_analysis table: {input_data.rejection_reason}"
            )

    def _prepare_storage_payload(self, input_data: OrganizerAgentStorageInput) -> dict[str, Any]:
        organizer_result = input_data.vision_result
        poster_text = organizer_result.get("poster_text", "")
        entities = organizer_result.get("entities", [])
        events = organizer_result.get("events", [])
        organizer_context = organizer_result.get("vision_context", {})
        event_type = organizer_context.get("event_type")

        return {
            "vision_result_json": json.dumps(organizer_result),
            "poster_text": poster_text,
            "entities_json": json.dumps(entities),
            "events_json": json.dumps(events),
            "vision_context_json": json.dumps(organizer_context),
            "event_type": event_type,
        }

    async def store_and_reject_poster(
        self,
        input_data: OrganizerAgentStorageInput,
        poster_repo: Any,
    ) -> None:
        """
        Store organizer agent result and mark poster as rejected.

        Convenience method that combines storage and status update.

        @param input_data: Organizer agent storage input data (should have is_safe=False)
        @param poster_repo: Poster repository for status update
        """
        # Store organizer agent result with rejection info
        await self.store(input_data)

        # Update poster status to rejected
        await poster_repo.update_status(input_data.poster_id, "rejected")

        logger.info(
            f"❌ Poster {input_data.poster_id} marked as rejected: {input_data.rejection_reason}"
        )

    async def register_event_type(self, event_type: str) -> None:
        """
        Register a new event type or increment usage count for existing type.

        @param event_type: Event type string to register
        """
        if not event_type:
            return

        has_registry, has_event_types = await self._get_event_type_table_capabilities()

        if has_registry:
            try:
                await self._register_event_type_registry(event_type)
                logger.debug(f"📝 Registered event type: {event_type}")
                return
            except Exception as error:
                if not self._is_missing_table_error(error):
                    raise
                self._event_type_registry_available = False

        if has_event_types:
            try:
                await self._register_event_type_usage(event_type)
                logger.debug(f"📝 Registered event type: {event_type}")
                return
            except Exception as error:
                if not self._is_missing_table_error(error):
                    raise
                self._event_types_table_available = False

        logger.warning(
            "Could not register event type %s: no event type registry table is available",
            event_type,
        )

    async def get_existing_event_types(self) -> list[str]:
        """
        Fetch all unique event types from vision_analysis table.

        Used to inject existing types into LLM prompt for dynamic type reuse.

        @return: List of existing event type strings
        """
        rows = await self._fetch_all(
            """
            SELECT DISTINCT event_type
            FROM vision_analysis
            WHERE event_type IS NOT NULL
            ORDER BY event_type
            LIMIT $1
            """,
            MAX_EVENT_TYPES,
        )
        return [row["event_type"] for row in rows]
