"""
Enrichment Poller Module

Handles polling for enrichment completion in LOCAL_MODE.
"""

import asyncio
from dataclasses import dataclass

from asyncpg import Pool

from apps.shared.settings import settings

ENRICHMENT_POLL_INTERVAL_SECONDS = settings.enrichment_poll_interval_seconds
ENRICHMENT_TIMEOUT_SECONDS = settings.enrichment_timeout_seconds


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

    async def wait_for_completion(self, poster_id: str) -> EnrichmentResult:
        """
        Wait for enrichment to complete for the given poster.

        @param poster_id: UUID of poster to wait for
        @return: EnrichmentResult with event details if completed
        """
        waited = 0.0

        async with self.db_pool.acquire() as conn:
            while waited < self.timeout:
                status_row = await conn.fetchrow(
                    "SELECT status FROM posters WHERE poster_id = $1 LIMIT 1", poster_id
                )

                if status_row and status_row["status"] in (
                    "pending_enrichment",
                    "enriched",
                    "compiled",
                ):
                    event_row = await conn.fetchrow(
                        """
                        SELECT e.title, ven.name as venue_name
                        FROM posters p
                        LEFT JOIN events e ON p.poster_id = e.poster_id
                        LEFT JOIN entities ven ON p.poster_id = ven.poster_id
                            AND ven.entity_type IN ('Venue', 'venue', 'VENUE')
                        WHERE p.poster_id = $1
                        ORDER BY ven.confidence DESC NULLS LAST
                        LIMIT 1
                        """,
                        poster_id,
                    )

                    return EnrichmentResult(
                        completed=True,
                        event_title=event_row.get("title") if event_row else None,
                        venue_name=event_row.get("venue_name") if event_row else None,
                        wait_time=waited,
                    )

                await asyncio.sleep(self.poll_interval)
                waited += self.poll_interval

        return EnrichmentResult(completed=False, wait_time=waited)
