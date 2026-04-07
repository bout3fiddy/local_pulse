"""No-op trigger kept for legacy import compatibility.

The old vision/copywriter/scrapers/ABSURD pipeline was deleted. Publishing
runs synchronously inside ``PublishService`` from
``POST /api/drafts/{draft_id}/publish``. This shell exists so the legacy
``CombinedProcessor`` / ``UploadService`` chain still compiles.
"""

import logging
from dataclasses import dataclass

import asyncpg

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EnrichmentTrigger:
    """No-op. Use ``PublishService`` for actual publishing."""

    db_pool: asyncpg.Pool

    async def trigger(self, poster_id: str) -> bool:  # noqa: ARG002
        logger.warning("EnrichmentTrigger.trigger is a no-op; use PublishService instead.")
        return True
