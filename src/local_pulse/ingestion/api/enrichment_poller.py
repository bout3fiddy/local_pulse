"""
Enrichment Poller Module

Handles polling for enrichment completion in LOCAL_MODE.
"""

import asyncio
from dataclasses import dataclass

from asyncpg import Connection, Pool

from local_pulse.ingestion.core.enrichment_trigger import (
    fetch_poster_status,
    is_enrichment_completion_status,
)
from local_pulse.shared.settings import settings

ENRICHMENT_POLL_INTERVAL_SECONDS = settings.enrichment_poll_interval_seconds
ENRICHMENT_TIMEOUT_SECONDS = settings.enrichment_timeout_seconds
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


class EnrichmentPoller:
    """
    Polls database for enrichment completion.

    Used in LOCAL_MODE to wait for async enrichment to complete
    before returning upload response.
    """

    def __init__(
        self,
        db_pool: Pool,
        poll_interval: float | None = None,
        timeout: float | None = None,
    ) -> None:
        self.db_pool = db_pool
        self.poll_interval = poll_interval or settings.enrichment_poll_interval_seconds
        self.timeout = timeout or settings.enrichment_timeout_seconds

    async def _fetch_event_details(
        self,
        conn: Connection,
        poster_id: str,
    ) -> tuple[str | None, str | None]:
        event_row = await conn.fetchrow(ENRICHMENT_EVENT_DETAILS_QUERY, poster_id)
        if not event_row:
            return None, None
        return event_row.get("title"), event_row.get("venue_name")

    async def _fetch_poster_status(self, conn: Connection, poster_id: str) -> str | None:
        return await fetch_poster_status(conn, poster_id)

    async def wait_for_completion(self, poster_id: str) -> EnrichmentResult:
        """
        Wait for enrichment to complete for the given poster.

        @param poster_id: UUID of poster to wait for
        @return: EnrichmentResult with event details if completed
        """
        waited = 0.0

        async with self.db_pool.acquire() as conn:
            while waited < self.timeout:
                status = await self._fetch_poster_status(conn, poster_id)
                if is_enrichment_completion_status(status):
                    event_title, venue_name = await self._fetch_event_details(conn, poster_id)
                    return EnrichmentResult(
                        completed=True,
                        event_title=event_title,
                        venue_name=venue_name,
                        wait_time=waited,
                    )

                await asyncio.sleep(self.poll_interval)
                waited += self.poll_interval

        return EnrichmentResult(completed=False, wait_time=waited)
