"""
Enrichment Poller Module

Handles polling for enrichment completion in LOCAL_MODE.
"""

import asyncio
from dataclasses import dataclass

from asyncpg import Connection, Pool

from local_pulse.ingestion.core.enrichment_status import (
    fetch_poster_status,
    is_enrichment_completion_status,
)
from local_pulse.shared.settings import settings

ENRICHMENT_EVENT_DETAILS_QUERY = """
    SELECT e.title, ven.name as venue_name
    FROM posters p
    LEFT JOIN events e ON p.poster_id = e.poster_id
    LEFT JOIN entities ven ON p.poster_id = ven.poster_id
        AND ven.entity_type IN ('Venue', 'venue', 'VENUE')
    WHERE p.poster_id = $1
    ORDER BY ven.confidence DESC NULLS LAST
    LIMIT 1
"""


@dataclass
class EnrichmentResult:
    """Result of waiting for enrichment completion."""

    completed: bool
    event_title: str | None = None
    venue_name: str | None = None
    wait_time: float = 0.0


async def _fetch_event_details(
    conn: Connection,
    poster_id: str,
) -> tuple[str | None, str | None]:
    event_row = await conn.fetchrow(ENRICHMENT_EVENT_DETAILS_QUERY, poster_id)
    if not event_row:
        return None, None
    return event_row.get("title"), event_row.get("venue_name")


async def wait_for_enrichment(
    db_pool: Pool,
    poster_id: str,
    *,
    poll_interval: float | None = None,
    timeout: float | None = None,
) -> EnrichmentResult:
    """
    Wait for enrichment to complete for the given poster.

    Used in LOCAL_MODE to wait for async enrichment to complete
    before returning upload response.

    @param db_pool: Database connection pool
    @param poster_id: UUID of poster to wait for
    @param poll_interval: Seconds between polls (default from settings)
    @param timeout: Max seconds to wait (default from settings)
    @return: EnrichmentResult with event details if completed
    """
    interval = poll_interval or settings.enrichment_poll_interval_seconds
    max_wait = timeout or settings.enrichment_timeout_seconds
    waited = 0.0

    async with db_pool.acquire() as conn:
        while waited < max_wait:
            status = await fetch_poster_status(conn, poster_id)
            if is_enrichment_completion_status(status):
                event_title, venue_name = await _fetch_event_details(conn, poster_id)
                return EnrichmentResult(
                    completed=True,
                    event_title=event_title,
                    venue_name=venue_name,
                    wait_time=waited,
                )

            await asyncio.sleep(interval)
            waited += interval

    return EnrichmentResult(completed=False, wait_time=waited)
