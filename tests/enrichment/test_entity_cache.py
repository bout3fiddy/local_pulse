"""Unit tests for EntityCache service."""

from datetime import datetime, timedelta, timezone
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.constants import ENRICHMENT_VERSION
from local_pulse.pipeline.enrichment.services.entity_cache import CachedEntity, EntityCache


@pytest.fixture
def mock_db_pool():
    """Mock database connection pool."""
    pool = MagicMock()
    conn = MagicMock()
    conn.fetchrow = AsyncMock()
    conn.execute = AsyncMock()

    class AcquireContextManager:
        async def __aenter__(self):
            return conn

        async def __aexit__(self, exc_type, exc_val, exc_tb):
            return None

    pool.acquire.return_value = AcquireContextManager()
    pool._mock_conn = conn
    return pool


class TestEntityCacheFreshness:
    """Test cache freshness checks."""

    def test_is_fresh_returns_true_for_recent_entry(self):
        """Entry from 1 day ago is fresh with 30-day TTL."""
        cache = EntityCache(MagicMock(), ttl_days=30)
        one_day_ago = datetime.now(timezone.utc) - timedelta(days=1)

        assert cache.is_fresh(one_day_ago) is True

    def test_is_fresh_returns_false_for_stale_entry(self):
        """Entry from 31 days ago is stale with 30-day TTL."""
        cache = EntityCache(MagicMock(), ttl_days=30)
        thirty_one_days_ago = datetime.now(timezone.utc) - timedelta(days=31)

        assert cache.is_fresh(thirty_one_days_ago) is False

    def test_is_fresh_respects_configurable_ttl(self):
        """Custom TTL of 7 days makes 10-day-old entry stale."""
        cache = EntityCache(MagicMock(), ttl_days=7)
        ten_days_ago = datetime.now(timezone.utc) - timedelta(days=10)

        assert cache.is_fresh(ten_days_ago) is False

    def test_is_fresh_boundary_just_under_ttl(self):
        """Entry just under TTL is still fresh."""
        cache = EntityCache(MagicMock(), ttl_days=30)
        almost_thirty_days = datetime.now(timezone.utc) - timedelta(days=29, hours=23)

        assert cache.is_fresh(almost_thirty_days) is True


class TestEntityCacheGet:
    """Test cache get operations."""

    @pytest.mark.asyncio
    async def test_get_returns_cached_entity_when_found(self, mock_db_pool):
        """Cache hit returns CachedEntity with correct data."""
        cache = EntityCache(mock_db_pool, ttl_days=30)
        last_enriched = datetime.now(timezone.utc) - timedelta(days=1)

        mock_db_pool._mock_conn.fetchrow.return_value = {
            "id": "cache-123",
            "data": {"spotify": {"url": "https://spotify.com/artist/123"}},
            "last_enriched_at": last_enriched,
            "hit_count": 5,
        }

        result = await cache.get("test artist", "musical_performer", "utrecht")

        assert result is not None
        assert result.id == "cache-123"
        assert result.data["spotify"]["url"] == "https://spotify.com/artist/123"
        assert result.hit_count == 5
        call_args = mock_db_pool._mock_conn.fetchrow.await_args.args
        assert call_args[-1] == ENRICHMENT_VERSION

    @pytest.mark.asyncio
    async def test_get_returns_none_when_not_found(self, mock_db_pool):
        """Cache miss returns None."""
        cache = EntityCache(mock_db_pool, ttl_days=30)
        mock_db_pool._mock_conn.fetchrow.return_value = None

        result = await cache.get("unknown artist", "musical_performer", "global")

        assert result is None


class TestEntityCacheStore:
    """Test cache store operations."""

    @pytest.mark.asyncio
    async def test_store_calls_upsert_query(self, mock_db_pool):
        """Store executes upsert SQL query."""
        cache = EntityCache(mock_db_pool, ttl_days=30)
        data = {"spotify": {"url": "https://spotify.com/artist/456"}}

        await cache.store("new artist", "musical_performer", "berlin", data)

        mock_db_pool._mock_conn.execute.assert_called_once()
        call_args = mock_db_pool._mock_conn.execute.call_args
        assert "INSERT INTO entity_cache" in call_args[0][0]
        assert "ON CONFLICT" in call_args[0][0]
        assert call_args[0][-1] == ENRICHMENT_VERSION


class TestEntityCacheHitTracking:
    """Test cache hit tracking."""

    @pytest.mark.asyncio
    async def test_increment_hit_count_updates_counter(self, mock_db_pool):
        """Hit count increment calls correct UPDATE query."""
        cache = EntityCache(mock_db_pool, ttl_days=30)

        await cache.increment_hit_count("cache-123")

        mock_db_pool._mock_conn.execute.assert_called_once()
        call_args = mock_db_pool._mock_conn.execute.call_args
        assert "UPDATE entity_cache" in call_args[0][0]
        assert "hit_count = hit_count + 1" in call_args[0][0]


class TestEntityCacheParsing:
    """Test cached data parsing."""

    def test_parse_cached_data_handles_dict(self):
        """Dict data is returned as-is."""
        cache = EntityCache(MagicMock(), ttl_days=30)
        cached = CachedEntity(
            id="123",
            data={"spotify": {"url": "test"}},
            last_enriched_at=datetime.now(timezone.utc),
            hit_count=0,
        )

        result = cache.parse_cached_data(cached)

        assert result == {"spotify": {"url": "test"}}

    def test_parse_cached_data_handles_json_string(self):
        """JSON string data is parsed to dict."""
        cache = EntityCache(MagicMock(), ttl_days=30)
        cached = CachedEntity(
            id="123",
            data='{"spotify": {"url": "test"}}',
            last_enriched_at=datetime.now(timezone.utc),
            hit_count=0,
        )

        result = cache.parse_cached_data(cached)

        assert result == {"spotify": {"url": "test"}}
