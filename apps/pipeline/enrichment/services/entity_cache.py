"""
Entity Cache Service - Single Responsibility: Cache Operations for Entity Enrichment.

Handles all cache-related operations for enriched entities:
- Cache lookup
- Cache storage (upsert)
- Freshness checks
- Hit tracking
"""

import json
import logging
from dataclasses import dataclass
from datetime import datetime
from typing import Any

import asyncpg

from apps.shared.constants import ENRICHMENT_VERSION

logger = logging.getLogger(__name__)

SECONDS_PER_DAY = 86400.0


@dataclass
class CachedEntity:
    """Cached entity data with metadata."""

    id: str
    data: dict[str, Any] | str
    last_enriched_at: datetime
    hit_count: int


class EntityCache:
    """
    Entity cache service for enrichment data.

    Provides cache operations with configurable TTL and hit tracking.
    Follows SRP - only handles cache operations, no enrichment logic.
    """

    def __init__(self, db_pool: asyncpg.Pool, ttl_days: int) -> None:
        """
        Initialize entity cache service.

        @param db_pool: Database connection pool
        @param ttl_days: Cache TTL in days
        """
        self.db_pool = db_pool
        self.ttl_days = ttl_days

    async def _fetch_one(self, query: str, *args: Any) -> asyncpg.Record | None:
        """
        Execute a query and return a single row.

        @param query: SQL query with positional parameters
        @param args: Query parameters
        @return: Single record or None
        """
        async with self.db_pool.acquire() as conn:
            return await conn.fetchrow(query, *args)

    async def _execute(self, query: str, *args: Any) -> None:
        """
        Execute a query without returning results.

        @param query: SQL query with positional parameters
        @param args: Query parameters
        """
        async with self.db_pool.acquire() as conn:
            await conn.execute(query, *args)

    async def get(
        self,
        normalized_name: str,
        entity_type: str,
        region: str,
        *,
        version: str = ENRICHMENT_VERSION,
    ) -> CachedEntity | None:
        """
        Check entity cache for existing enrichment data.

        @param normalized_name: Normalized entity name (lowercase, stripped)
        @param entity_type: Entity type
        @param region: Region code for cache partitioning
        @return: CachedEntity if found, None otherwise
        """
        query = """
            SELECT id, data, last_enriched_at, hit_count
            FROM entity_cache
            WHERE normalized_name = $1
              AND entity_type = $2
              AND region = $3
              AND enrichment_version = $4
            LIMIT 1
        """

        row = await self._fetch_one(query, normalized_name, entity_type, region, version)

        if not row:
            return None

        return CachedEntity(
            id=str(row["id"]),
            data=row["data"],
            last_enriched_at=row["last_enriched_at"],
            hit_count=row["hit_count"],
        )

    async def store(
        self,
        normalized_name: str,
        entity_type: str,
        region: str,
        data: dict[str, Any],
        version: str = ENRICHMENT_VERSION,
    ) -> None:
        """
        Store enriched entity data to cache (upsert).

        @param normalized_name: Normalized entity name
        @param entity_type: Entity type
        @param region: Region code
        @param data: Enriched entity data
        @param version: Enrichment version string
        """
        query = """
            INSERT INTO entity_cache (
                normalized_name, entity_type, region, data, enrichment_version
            )
            VALUES ($1, $2, $3, $4, $5)
            ON CONFLICT (normalized_name, entity_type, region)
            DO UPDATE SET
                data = EXCLUDED.data,
                last_enriched_at = NOW(),
                enrichment_version = EXCLUDED.enrichment_version
        """

        await self._execute(query, normalized_name, entity_type, region, json.dumps(data), version)

    async def increment_hit_count(self, cache_id: str) -> None:
        """
        Increment cache hit counter for analytics.

        @param cache_id: Cache entry UUID
        """
        query = """
            UPDATE entity_cache
            SET hit_count = hit_count + 1
            WHERE id = $1
        """

        await self._execute(query, cache_id)

    def is_fresh(self, last_enriched_at: datetime) -> bool:
        """
        Check if cache entry is still fresh based on configured TTL.

        @param last_enriched_at: Timestamp of last enrichment
        @return: True if entry is within TTL
        """
        age = datetime.now(last_enriched_at.tzinfo) - last_enriched_at
        age_days = age.total_seconds() / SECONDS_PER_DAY
        return age_days < self.ttl_days

    def parse_cached_data(self, cached: CachedEntity) -> dict[str, Any]:
        """
        Parse cached data, handling both dict and JSON string formats.

        asyncpg returns JSONB as dict or str depending on context.

        @param cached: CachedEntity with data
        @return: Parsed data dict
        """
        cached_data = cached.data
        if isinstance(cached_data, str):
            cached_data = json.loads(cached_data)
        return cached_data if isinstance(cached_data, dict) else {}
