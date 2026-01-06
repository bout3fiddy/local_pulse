"""
Event Repository - Database operations for event storage.

Consolidates event storage logic that was duplicated between
pre_enrichment.py (~230 lines) and deep_enrichment.py (~240 lines).

This single implementation replaces ~470 lines of duplicated code.

Uses composition (HAS-A db_pool) rather than inheritance for database access.
"""

import json
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import asyncpg

from apps.enrichment.utils.date_parser import (
    parse_event_datetime,
    parse_event_datetimes,
)
from apps.enrichment.utils.pricing_utils import parse_raw_pricing

logger = logging.getLogger(__name__)


@dataclass
class NormalizedEvent:
    title: str
    description: str
    schedule: list[str]
    time_info: list[str]
    location: str
    performers: list[str]
    event_datetime: datetime | None
    parsed_datetimes: list[datetime]
    pricing: dict[str, Any]
    is_recurring: bool
    recurrence_pattern: str | None
    is_multi_day: bool


class EventRepository:
    """
    Repository for event database operations.

    Handles:
    - Storing events from vision analysis
    - Date normalization and parsing
    - Pricing normalization
    - Multi-day event handling

    Uses composition (HAS-A db_pool) rather than inheritance for database access.
    """

    def __init__(self, db_pool: asyncpg.Pool) -> None:
        """
        Initialize repository with database pool.

        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        """
        self.db_pool = db_pool

    # --- Private database helper methods (composition over inheritance) ---

    async def _fetch_value(self, query: str, *args: Any) -> Any:
        """Execute a query and return a single value."""
        async with self.db_pool.acquire() as conn:
            return await conn.fetchval(query, *args)

    async def store_events(
        self,
        poster_id: str,
        events: list[dict[str, Any]],
        *,
        conn: asyncpg.Connection | None = None,
    ) -> int:
        """
        Store extracted events from vision analysis to events table.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param events: List of event dicts from vision analysis
        @type events: list[dict[str, Any]]
        @return: Number of event records created
        @rtype: int
        """
        if not events:
            logger.warning(f"No events to store for poster_id={poster_id}")
            return 0

        if conn is None:
            async with self.db_pool.acquire() as conn_ctx, conn_ctx.transaction():
                count = await self._store_events_with_conn(
                    conn_ctx,
                    poster_id,
                    events,
                )
        else:
            count = await self._store_events_with_conn(
                conn,
                poster_id,
                events,
            )

        logger.info(
            "Stored %s event record(s) for poster_id=%s (from %s extracted event(s))",
            count,
            poster_id,
            len(events),
        )
        return count

    async def _store_events_with_conn(
        self,
        conn: asyncpg.Connection,
        poster_id: str,
        events: list[dict[str, Any]],
    ) -> int:
        # Delete existing events (idempotency)
        await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)

        # Insert new events
        for event in events:
            await self._insert_event(conn, poster_id, event)

        # Count total records created
        count = await conn.fetchval(
            "SELECT COUNT(*) FROM events WHERE poster_id = $1",
            poster_id,
        )

        return int(count or 0)

    async def _insert_event(
        self,
        conn: asyncpg.Connection,
        poster_id: str,
        event: dict[str, Any],
    ) -> None:
        """
        Insert a single event record.

        @param conn: Database connection
        @param poster_id: UUID of poster
        @param event: Event dict from vision analysis
        """
        normalized = self._normalize_event(event)
        datetimes_to_store = normalized.parsed_datetimes[:5]

        if normalized.is_multi_day and datetimes_to_store:
            # Create one event record per date
            for dt in datetimes_to_store:
                schedule_for_date = [dt.strftime("%A, %d %B %Y")]
                await self._execute_insert(
                    conn,
                    poster_id,
                    normalized.title,
                    normalized.description,
                    schedule_for_date,
                    dt,
                    [dt],
                    normalized.location,
                    normalized.performers,
                    normalized.pricing,
                    is_recurring=normalized.is_recurring,
                    recurrence_pattern=normalized.recurrence_pattern,
                    is_multi_day=True,
                )
        else:
            # Single date event
            # Build schedule from datetime if needed
            schedule = normalized.schedule
            if (
                normalized.time_info
                and not schedule
                and isinstance(normalized.event_datetime, datetime)
            ):
                schedule = [normalized.event_datetime.strftime("%A, %d %B %Y")]

            single_datetime = (
                normalized.event_datetime
                if normalized.event_datetime
                else (datetimes_to_store[0] if datetimes_to_store else None)
            )

            await self._execute_insert(
                conn,
                poster_id,
                normalized.title,
                normalized.description,
                schedule,
                single_datetime,
                normalized.parsed_datetimes if normalized.parsed_datetimes else None,
                normalized.location,
                normalized.performers,
                normalized.pricing,
                is_recurring=normalized.is_recurring,
                recurrence_pattern=normalized.recurrence_pattern,
                is_multi_day=False,
            )

    def _normalize_event(self, event: dict[str, Any]) -> NormalizedEvent:
        event_datetime = self._parse_event_datetime(event)
        parsed_datetimes = self._parse_event_datetimes(event, event_datetime)
        pricing = self._normalize_pricing(event.get("pricing", {}))

        parsed_datetimes = self._parse_event_datetimes(event, event_datetime)
        is_multi_day = len(parsed_datetimes) > 1

        return NormalizedEvent(
            title=event.get("title", "Untitled Event"),
            description=event.get("description", ""),
            schedule=event.get("schedule", []),
            time_info=event.get("time_info", []),
            location=event.get("location", ""),
            performers=event.get("performers", []),
            event_datetime=event_datetime,
            parsed_datetimes=parsed_datetimes,
            pricing=pricing,
            is_recurring=event.get("is_recurring", False),
            recurrence_pattern=event.get("recurrence_pattern"),
            is_multi_day=is_multi_day,
        )

    async def _execute_insert(
        self,
        conn: asyncpg.Connection,
        poster_id: str,
        title: str,
        description: str,
        schedule: list[str],
        event_datetime: datetime | None,
        event_datetimes: list[datetime] | None,
        location: str,
        performers: list[str],
        pricing: dict[str, Any],
        *,
        is_recurring: bool,
        recurrence_pattern: str | None,
        is_multi_day: bool,
    ) -> None:
        """Execute the INSERT statement for an event."""
        await conn.execute(
            """
            INSERT INTO events (
                poster_id, title, description, schedule,
                event_datetime, event_datetimes,
                location, performers, pricing,
                is_recurring, recurrence_pattern, is_multi_day
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12)
            """,
            poster_id,
            title,
            description,
            schedule,
            event_datetime,
            event_datetimes,
            location,
            performers,
            json.dumps(pricing),
            is_recurring,
            recurrence_pattern,
            is_multi_day,
        )

    def _parse_event_datetime(self, event: dict[str, Any]) -> datetime | None:
        """Delegate to date_parser module for event datetime parsing."""
        return parse_event_datetime(event)

    def _parse_event_datetimes(
        self,
        event: dict[str, Any],
        primary_datetime: datetime | None,
    ) -> list[datetime]:
        """Delegate to date_parser module for event datetimes parsing."""
        return parse_event_datetimes(event, primary_datetime)

    def _normalize_pricing(self, pricing: Any) -> dict[str, Any]:
        return parse_raw_pricing(pricing)
