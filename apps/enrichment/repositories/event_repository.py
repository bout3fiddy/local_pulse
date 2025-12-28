"""
Event Repository - Database operations for event storage.

Consolidates event storage logic that was duplicated between
pre_enrichment.py (~230 lines) and deep_enrichment.py (~240 lines).

This single implementation replaces ~470 lines of duplicated code.
"""

import json
import logging
import re
from datetime import datetime
from typing import Any, Optional

import asyncpg
from dateutil import parser as dateutil_parser

from apps.enrichment.utils.pricing_utils import normalize_pricing

logger = logging.getLogger(__name__)


def normalize_event_date_to_next_occurrence(
    event_datetime: datetime, reference_date: Any = None
) -> datetime:
    """
    Normalize an event date to its NEXT occurrence from the reference date.

    If the extracted date is in the future, trust the LLM's year extraction.
    If the date is in the past, normalize to next occurrence.

    @param event_datetime: The datetime extracted from vision analysis
    @type event_datetime: datetime
    @param reference_date: The reference date (defaults to today in UTC)
    @type reference_date: Any
    @return: Datetime adjusted to next occurrence (if past) or as-is (if future)
    @rtype: datetime
    """
    from datetime import date as date_type
    from datetime import timezone

    # Get reference date as a date object
    if reference_date is None:
        ref_date: date_type = datetime.now(timezone.utc).date()
    elif hasattr(reference_date, "date"):
        ref_date = reference_date.date()
    else:
        ref_date = reference_date

    # Preserve the event's original timezone if present
    if event_datetime.tzinfo is None:
        event_datetime = event_datetime.replace(tzinfo=timezone.utc)

    event_date = event_datetime.date()

    # If the extracted date is in the future, trust LLM's year extraction
    if event_date >= ref_date:
        return event_datetime

    # Date is in the past - normalize to next occurrence
    month = event_datetime.month
    day = event_datetime.day
    time_part = event_datetime.time()

    # Try this year first
    try:
        this_year_date = date_type(ref_date.year, month, day)
    except ValueError:
        # Handle Feb 29 on non-leap years
        this_year_date = date_type(ref_date.year, month, 28)

    target_year = ref_date.year if this_year_date >= ref_date else ref_date.year + 1

    try:
        corrected_date = date_type(target_year, month, day)
    except ValueError:
        corrected_date = date_type(target_year, month, 28)

    corrected_datetime = datetime.combine(
        corrected_date,
        time_part,
        tzinfo=event_datetime.tzinfo,
    )

    return corrected_datetime


class EventRepository:
    """
    Repository for event database operations.

    Handles:
    - Storing events from vision analysis
    - Date normalization and parsing
    - Pricing normalization
    - Multi-day event handling
    - Series linking
    """

    def __init__(self, db_pool: asyncpg.Pool):
        """
        Initialize repository with database pool.

        @param db_pool: Database connection pool
        @type db_pool: asyncpg.Pool
        """
        self.db_pool = db_pool

    async def store_events(
        self,
        poster_id: str,
        events: list[dict[str, Any]],
        *,
        preserve_series: bool = True,
    ) -> int:
        """
        Store extracted events from vision analysis to events table.

        @param poster_id: UUID of poster
        @type poster_id: str
        @param events: List of event dicts from vision analysis
        @type events: list[dict[str, Any]]
        @param preserve_series: If True, preserve existing series_id/series_name
        @type preserve_series: bool
        @return: Number of event records created
        @rtype: int
        """
        if not events:
            logger.warning(f"No events to store for poster_id={poster_id}")
            return 0

        async with self.db_pool.acquire() as conn, conn.transaction():
            # Preserve existing series data if requested
            existing_series = None
            if preserve_series:
                existing_series = await conn.fetchrow(
                    """
                    SELECT series_id, series_name, is_series_instance
                    FROM events
                    WHERE poster_id = $1
                    LIMIT 1
                    """,
                    poster_id,
                )

            # Delete existing events (idempotency)
            await conn.execute("DELETE FROM events WHERE poster_id = $1", poster_id)

            # Insert new events
            for event in events:
                await self._insert_event(conn, poster_id, event, existing_series)

        # Count total records created
        async with self.db_pool.acquire() as conn:
            count = await conn.fetchval(
                "SELECT COUNT(*) FROM events WHERE poster_id = $1", poster_id
            )

        logger.info(
            f"Stored {count} event record(s) for poster_id={poster_id} "
            f"(from {len(events)} extracted event(s))"
        )
        return count

    async def _insert_event(
        self,
        conn: asyncpg.Connection,
        poster_id: str,
        event: dict[str, Any],
        existing_series: Optional[asyncpg.Record],
    ) -> None:
        """
        Insert a single event record.

        @param conn: Database connection
        @param poster_id: UUID of poster
        @param event: Event dict from vision analysis
        @param existing_series: Existing series data to preserve
        """
        # Parse datetime
        event_datetime = self._parse_event_datetime(event)
        parsed_datetimes = self._parse_event_datetimes(event, event_datetime)

        # Normalize pricing
        pricing = self._normalize_pricing(event.get("pricing", {}))

        # Determine multi-day status
        is_multi_day = len(parsed_datetimes) > 1
        datetimes_to_store = parsed_datetimes[:5]  # Cap at 5 dates

        # Extract event fields
        title = event.get("title", "Untitled Event")
        description = event.get("description", "")
        schedule = event.get("schedule", [])
        time_info = event.get("time_info", [])
        location = event.get("location", "")
        performers = event.get("performers", [])
        is_recurring = event.get("is_recurring", False)
        recurrence_pattern = event.get("recurrence_pattern")

        # Handle series fields
        if existing_series and existing_series["series_id"]:
            is_series = existing_series["is_series_instance"]
            series_name = existing_series["series_name"]
            series_id = existing_series["series_id"]
        else:
            is_series = event.get("is_series", False)
            series_name = event.get("series_name")
            series_id = None

        if is_multi_day and datetimes_to_store:
            # Create one event record per date
            for dt in datetimes_to_store:
                schedule_for_date = [dt.strftime("%A, %d %B %Y")]
                await self._execute_insert(
                    conn,
                    poster_id,
                    title,
                    description,
                    schedule_for_date,
                    dt,
                    [dt],
                    location,
                    performers,
                    pricing,
                    is_recurring=is_recurring,
                    recurrence_pattern=recurrence_pattern,
                    is_multi_day=True,
                    is_series=is_series,
                    series_name=series_name,
                    series_id=series_id,
                )
        else:
            # Single date event
            # Build schedule from datetime if needed
            if time_info and not schedule and isinstance(event_datetime, datetime):
                schedule = [event_datetime.strftime("%A, %d %B %Y")]

            single_datetime = (
                event_datetime
                if event_datetime
                else (datetimes_to_store[0] if datetimes_to_store else None)
            )

            await self._execute_insert(
                conn,
                poster_id,
                title,
                description,
                schedule,
                single_datetime,
                parsed_datetimes if parsed_datetimes else None,
                location,
                performers,
                pricing,
                is_recurring=is_recurring,
                recurrence_pattern=recurrence_pattern,
                is_multi_day=False,
                is_series=is_series,
                series_name=series_name,
                series_id=series_id,
            )

    async def _execute_insert(
        self,
        conn: asyncpg.Connection,
        poster_id: str,
        title: str,
        description: str,
        schedule: list[str],
        event_datetime: Optional[datetime],
        event_datetimes: Optional[list[datetime]],
        location: str,
        performers: list[str],
        pricing: dict[str, Any],
        *,
        is_recurring: bool,
        recurrence_pattern: Optional[str],
        is_multi_day: bool,
        is_series: bool,
        series_name: Optional[str],
        series_id: Optional[str],
    ) -> None:
        """Execute the INSERT statement for an event."""
        await conn.execute(
            """
            INSERT INTO events (
                poster_id, title, description, schedule,
                event_datetime, event_datetimes,
                location, performers, pricing,
                is_recurring, recurrence_pattern, is_multi_day,
                is_series_instance, series_name, series_id
            ) VALUES ($1, $2, $3, $4, $5, $6, $7, $8, $9, $10, $11, $12, $13, $14, $15)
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
            is_series,
            series_name,
            series_id,
        )

    def _parse_event_datetime(self, event: dict[str, Any]) -> Optional[datetime]:
        """
        Parse event_datetime from event dict.

        Handles both 'datetime' (from vision prompt) and 'event_datetime' (from DB).

        @param event: Event dict
        @return: Parsed datetime or None
        """
        event_datetime = event.get("datetime") or event.get("event_datetime")

        if not event_datetime:
            return None

        if isinstance(event_datetime, str):
            try:
                event_datetime = dateutil_parser.isoparse(event_datetime)
            except (ValueError, TypeError) as e:
                logger.warning(f"Failed to parse event_datetime: {event_datetime}, error: {e}")
                return None
        elif hasattr(event_datetime, "isoformat"):
            pass  # Already a datetime object
        else:
            logger.warning(f"event_datetime is unexpected type: {type(event_datetime)}")
            return None

        # Normalize to next occurrence
        return normalize_event_date_to_next_occurrence(event_datetime)

    def _parse_event_datetimes(
        self,
        event: dict[str, Any],
        primary_datetime: Optional[datetime],
    ) -> list[datetime]:
        """
        Parse event_datetimes array from event dict.

        @param event: Event dict
        @param primary_datetime: Primary datetime (added if datetimes empty)
        @return: List of parsed datetimes, sorted chronologically
        """
        event_datetimes = event.get("datetimes", []) or event.get("event_datetimes", [])
        parsed_datetimes = []

        if event_datetimes:
            for dt_str in event_datetimes:
                try:
                    dt = dateutil_parser.isoparse(dt_str) if isinstance(dt_str, str) else dt_str
                    dt = normalize_event_date_to_next_occurrence(dt)
                    parsed_datetimes.append(dt)
                except (ValueError, TypeError) as e:
                    logger.warning(f"Failed to parse datetime in array: {dt_str}, error: {e}")
                    continue

        # Add primary datetime if no datetimes parsed
        if primary_datetime and not parsed_datetimes:
            parsed_datetimes = [primary_datetime]

        # Sort chronologically
        if parsed_datetimes:
            parsed_datetimes = sorted(parsed_datetimes)

        return parsed_datetimes

    def _normalize_pricing(self, pricing: Any) -> dict[str, Any]:
        """
        Normalize pricing to a consistent dict format.

        Handles string, list, and dict inputs.

        @param pricing: Raw pricing data
        @return: Normalized pricing dict
        """
        if isinstance(pricing, str):
            return {"details": pricing}

        if isinstance(pricing, list):
            prices = []
            for price_str in pricing:
                if isinstance(price_str, str):
                    match = re.search(r"([€$£]?)\s*(\d+\.?\d*)", price_str)
                    if match:
                        prices.append(float(match.group(2)))

            if prices:
                currency_map = {"€": "EUR", "$": "USD", "£": "GBP"}
                currency_symbol = re.search(r"([€$£])", pricing[0] if pricing else "€")
                currency = currency_map.get(
                    currency_symbol.group(1) if currency_symbol else "€", "EUR"
                )

                if len(prices) == 1:
                    result = {
                        "amount": prices[0],
                        "currency": currency,
                        "details": " | ".join(str(p) for p in pricing),
                    }
                else:
                    result = {
                        "min": min(prices),
                        "max": max(prices),
                        "currency": currency,
                        "details": " | ".join(str(p) for p in pricing),
                    }
            else:
                result = {"details": " | ".join(str(p) for p in pricing)}

            return normalize_pricing(result)

        if isinstance(pricing, dict):
            return normalize_pricing(pricing)

        return {}

    async def link_events_to_series(
        self,
        poster_id: str,
        events: list[dict[str, Any]],
        venue_entity: Optional[dict[str, Any]],
    ) -> None:
        """
        Link events to existing series or create new series_id.

        @param poster_id: UUID of poster
        @param events: List of event dicts
        @param venue_entity: Venue entity dict (if available)
        """
        import uuid as uuid_module

        if not events:
            return

        async with self.db_pool.acquire() as conn:
            for event in events:
                is_series = event.get("is_series", False)
                series_name = event.get("series_name")

                if not is_series or not series_name:
                    continue

                venue_name = venue_entity.get("name") if venue_entity else None

                # Check if series exists
                existing_series = await self._find_existing_series(
                    conn, series_name, venue_name, poster_id
                )

                if existing_series:
                    series_id = existing_series["series_id"]
                    logger.info(f"Linking to existing series: {series_name}")
                else:
                    series_id = uuid_module.uuid4()
                    logger.info(f"Creating new series: {series_name}")

                # Update events with series_id
                await conn.execute(
                    """
                    UPDATE events
                    SET series_id = $1, is_series_instance = TRUE
                    WHERE poster_id = $2 AND series_name = $3
                    """,
                    series_id,
                    poster_id,
                    series_name,
                )

    async def _find_existing_series(
        self,
        conn: asyncpg.Connection,
        series_name: str,
        venue_name: Optional[str],
        poster_id: str,
    ) -> Optional[asyncpg.Record]:
        """Find existing series by name and optionally venue."""
        # Try matching by venue first
        if venue_name:
            result = await conn.fetchrow(
                """
                SELECT series_id FROM events e
                JOIN entities ent ON e.poster_id = ent.poster_id
                WHERE e.series_name = $1
                AND ent.entity_type = 'venue'
                AND LOWER(ent.name) = LOWER($2)
                AND e.series_id IS NOT NULL
                AND e.poster_id != $3
                LIMIT 1
                """,
                series_name,
                venue_name,
                poster_id,
            )
            if result:
                return result

        # Fallback to name-only matching
        return await conn.fetchrow(
            """
            SELECT series_id FROM events
            WHERE series_name = $1
            AND series_id IS NOT NULL
            AND poster_id != $2
            LIMIT 1
            """,
            series_name,
            poster_id,
        )
