"""Enrichment pipeline trigger — DECOMMISSIONED in Phase 4 of the publish-v2 rollout.

The legacy multi-stage enrichment pipeline (vision + scrapers + copywriter +
ABSURD workflow runtime) was retired when ``publish_v2_enabled`` flipped to
``true`` everywhere. Publishing now runs synchronously inside
``PublishService`` directly from ``POST /api/drafts/{id}/publish``.

This file is intentionally kept as a no-op shell so that older callers in
``CombinedProcessor`` and ``UploadService`` continue to compile and the
legacy ``POST /api/v1/upload`` route — which now returns 410 Gone before
reaching this code — has a stable import target. It will be deleted along
with those callers in a follow-up cleanup pass.
"""

import logging
from dataclasses import dataclass

import asyncpg

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class EnrichmentTrigger:
    """No-op trigger preserved for legacy import compatibility."""

    db_pool: asyncpg.Pool

    async def trigger(self, poster_id: str) -> bool:  # noqa: ARG002
        logger.warning(
            "EnrichmentTrigger.trigger called after Phase 4 retirement; "
            "legacy enrichment pipeline is gone, use PublishService instead."
        )
        return True
