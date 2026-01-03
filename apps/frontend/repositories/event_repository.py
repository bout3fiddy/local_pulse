"""
Event repository for database operations.

@summary: Provides methods for updating event and poster records with
proper partial update support.
"""

import json
import logging
from typing import Any

import asyncpg

from apps.frontend.repositories.base import NOT_PROVIDED, PartialUpdateBuilder

logger = logging.getLogger(__name__)


class EventRepository:
    """
    Repository for event and poster database operations.

    Provides methods for partial updates that only modify explicitly
    provided fields, preserving existing data.
    """

    @staticmethod
    async def update_event(
        conn: asyncpg.Connection,
        poster_id: str,
        user_email: str,
        event_id: Any = NOT_PROVIDED,  # Optional event_id for multi-day events
        title: Any = NOT_PROVIDED,
        description: Any = NOT_PROVIDED,
        event_datetime: Any = NOT_PROVIDED,
        door_time: Any = NOT_PROVIDED,
        pricing: Any = NOT_PROVIDED,
        is_cancelled: Any = NOT_PROVIDED,
        is_sold_out: Any = NOT_PROVIDED,
        is_postponed: Any = NOT_PROVIDED,
        location: Any = NOT_PROVIDED,
        event_page_url: Any = NOT_PROVIDED,
    ) -> bool:
        """
        Update event record with partial update support.

        Only fields explicitly provided (not NOT_PROVIDED) will be updated.
        Audit fields (last_edited_by, last_edited_at) are only updated if
        at least one content field is being changed.

        If event_id is provided, only updates that specific event (for multi-day posters).
        Otherwise updates all events for the poster (backwards compatible).

        @type conn: asyncpg.Connection
        @param conn: Database connection

        @type poster_id: str
        @param poster_id: UUID of the poster/event

        @type user_email: str
        @param user_email: Email of the user making the edit

        @type event_id: Any
        @param event_id: Optional event UUID for multi-day posters (NOT_PROVIDED to update all)

        @type title: Any
        @param title: Event title (NOT_PROVIDED to skip)

        @type description: Any
        @param description: Event description (NOT_PROVIDED to skip)

        @type event_datetime: Any
        @param event_datetime: Event datetime (NOT_PROVIDED to skip)

        @type door_time: Any
        @param door_time: Door opening time (NOT_PROVIDED to skip)

        @type pricing: Any
        @param pricing: Pricing dict (NOT_PROVIDED to skip)

        @type is_cancelled: Any
        @param is_cancelled: Cancelled flag (NOT_PROVIDED to skip)

        @type is_sold_out: Any
        @param is_sold_out: Sold out flag (NOT_PROVIDED to skip)

        @type is_postponed: Any
        @param is_postponed: Postponed flag (NOT_PROVIDED to skip)

        @type location: Any
        @param location: Location string (NOT_PROVIDED to skip)

        @type event_page_url: Any
        @param event_page_url: Event page URL (NOT_PROVIDED to skip)

        @rtype: bool
        @return: True if update was performed, False if no fields to update
        """
        builder = PartialUpdateBuilder("events")

        builder.add_field("title", title)
        builder.add_field("description", description)
        builder.add_field("event_datetime", event_datetime)
        builder.add_field("door_time", door_time)
        builder.add_field(
            "pricing",
            json.dumps(pricing) if pricing is not NOT_PROVIDED and pricing is not None else pricing,
            cast_type="::jsonb",
        )
        builder.add_field("is_cancelled", is_cancelled)
        builder.add_field("is_sold_out", is_sold_out)
        builder.add_field("is_postponed", is_postponed)
        builder.add_field("location", location)
        builder.add_field("event_page_url", event_page_url)

        # Only add audit fields if we have actual content updates
        if builder.has_updates():
            builder.add_field("last_edited_by", user_email)
            builder.add_always_update("last_edited_at", "NOW()")

        # WHERE clause - always include poster_id
        builder.add_where("poster_id", poster_id)

        # Conditionally add event_id for multi-day targeting
        if event_id is not NOT_PROVIDED and event_id is not None:
            # Try to convert to int if it looks like an integer ID
            try:
                if isinstance(event_id, str) and event_id.isdigit():
                    event_id = int(event_id)
            except (ValueError, TypeError):
                pass
            builder.add_where("event_id", event_id)

        sql, params = builder.build()

        if sql:
            await conn.execute(sql, *params)
            logger.info(f"✅ Updated event for poster {poster_id}")
            return True

        return False

    @staticmethod
    async def update_poster(
        conn: asyncpg.Connection,
        poster_id: str,
        user_email: str,
        ticketing_url: Any = NOT_PROVIDED,
    ) -> bool:
        """
        Update poster record with partial update support.

        @type conn: asyncpg.Connection
        @param conn: Database connection

        @type poster_id: str
        @param poster_id: UUID of the poster

        @type user_email: str
        @param user_email: Email of the user making the edit

        @type ticketing_url: Any
        @param ticketing_url: Ticketing URL (NOT_PROVIDED to skip)

        @rtype: bool
        @return: True if update was performed, False if no fields to update
        """
        builder = PartialUpdateBuilder("posters")

        builder.add_field("ticketing_url", ticketing_url)

        # Only add audit fields if we have actual updates
        if builder.has_updates():
            builder.add_field("last_edited_by", user_email)
            builder.add_always_update("last_edited_at", "NOW()")

        builder.add_where("poster_id", poster_id)

        sql, params = builder.build()

        if sql:
            await conn.execute(sql, *params)
            logger.info(f"✅ Updated poster {poster_id}")
            return True

        return False

    @staticmethod
    async def update_performers_array(
        conn: asyncpg.Connection,
        poster_id: str,
        performer_names: list[str],
        action: str = "add",
        event_id: Any = NOT_PROVIDED,
    ) -> None:
        """
        Update the performers array in the events table.

        @type conn: asyncpg.Connection
        @param conn: Database connection

        @type poster_id: str
        @param poster_id: UUID of the poster

        @type performer_names: list
        @param performer_names: List of performer names to add/remove

        @type action: str
        @param action: 'add' to append performers, 'remove' to remove them

        @type event_id: Any
        @param event_id: Optional event UUID for multi-day posters (NOT_PROVIDED to update all)
        """
        if not performer_names:
            return

        normalized_event_id = EventRepository._normalize_event_id(event_id)
        has_event_id = normalized_event_id is not NOT_PROVIDED and normalized_event_id is not None

        if action == "add":
            if has_event_id:
                await conn.execute(
                    """
                    UPDATE events
                    SET performers = array(
                        SELECT DISTINCT unnest(COALESCE(performers, ARRAY[]::text[]) || $1)
                    )
                    WHERE poster_id = $2 AND event_id = $3
                    """,
                    performer_names,
                    poster_id,
                    normalized_event_id,
                )
            else:
                await conn.execute(
                    """
                    UPDATE events
                    SET performers = array(
                        SELECT DISTINCT unnest(COALESCE(performers, ARRAY[]::text[]) || $1)
                    )
                    WHERE poster_id = $2
                    """,
                    performer_names,
                    poster_id,
                )
            logger.debug(f"Added {len(performer_names)} performers to event {poster_id}")

        elif action == "remove":
            remove_sql = """
                UPDATE events
                SET performers = (
                    SELECT array_agg(DISTINCT performer)
                    FROM unnest(COALESCE(performers, ARRAY[]::text[])) AS performer
                    WHERE NOT (performer = ANY($1))
                )
                WHERE poster_id = $2
            """
            params: list[Any] = [performer_names, poster_id]
            if has_event_id:
                remove_sql += " AND event_id = $3"
                params.append(normalized_event_id)

            await conn.execute(remove_sql, *params)
            logger.debug(f"Removed {len(performer_names)} performers from event {poster_id}")

    @staticmethod
    def _normalize_event_id(event_id: Any) -> Any:
        if event_id is NOT_PROVIDED or event_id is None:
            return event_id
        try:
            if isinstance(event_id, str) and event_id.isdigit():
                return int(event_id)
        except (ValueError, TypeError):
            return event_id
        return event_id
