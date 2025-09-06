"""
Tests for Cache Collection

Purpose:
    Comprehensive test coverage for high-performance caching
    including TTL management, LRU eviction, and statistics.

Test Coverage:
    - Cache operations (get, set, delete)
    - TTL expiration and cleanup
    - LRU eviction when size limit reached
    - Statistics tracking and accuracy
    - Error handling and resilience
    - Background cleanup task

Navigation Guide:
    1. Basic operations tests (lines 40-100)
    2. TTL and expiration tests (lines 101-160)
    3. LRU eviction tests (lines 161-220)
    4. Statistics tests (lines 221-280)
    5. Error handling tests (lines 281-320)
"""

import pytest
import asyncio
import json
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

from de_onderbuik_v4.core.collections.cache_collection import (
    CacheCollection, CacheEntry, CacheStats
)


@pytest.fixture
async def mock_db_manager():
    """Mock ChromaDB manager."""
    db_manager = MagicMock()
    
    # Mock collection
    mock_collection = AsyncMock()
    db_manager.get_collection.return_value = mock_collection
    
    return db_manager, mock_collection


@pytest.fixture
async def cache_collection(mock_db_manager):
    """Create cache collection with mocked dependencies."""
    db_manager, mock_collection = mock_db_manager
    
    cache = CacheCollection(db_manager, max_size_mb=10, default_ttl=300)
    
    # Mock the cleanup task to avoid background execution in tests
    with patch('asyncio.create_task') as mock_create_task:
        await cache.initialize()
    
    return cache, mock_collection


class TestCacheBasicOperations:
    """Test basic cache operations."""

    @pytest.mark.asyncio
    async def test_cache_set_and_get_success(self, cache_collection):
        """Test successful cache set and get operations."""
        cache, mock_collection = cache_collection
        
        # Mock successful set
        mock_collection.upsert.return_value = None
        
        # Set cache entry
        success = await cache.set("test_key", {"data": "value"}, ttl_seconds=300)
        assert success is True
        
        # Verify upsert was called correctly
        mock_collection.upsert.assert_called_once()
        call_args = mock_collection.upsert.call_args
        assert len(call_args[1]["ids"]) == 1
        assert len(call_args[1]["documents"]) == 1
        assert len(call_args[1]["metadatas"]) == 1

    @pytest.mark.asyncio
    async def test_cache_get_hit(self, cache_collection):
        """Test cache hit scenario."""
        cache, mock_collection = cache_collection
        
        # Mock successful get
        test_data = {"data": "value"}
        mock_collection.get.return_value = MagicMock(
            ids=["test_hash"],
            documents=[json.dumps(test_data)],
            metadatas=[{
                "key": "test_key",
                "created_at": datetime.now().isoformat(),
                "expires_at": (datetime.now() + timedelta(minutes=5)).isoformat(),
                "hit_count": 0,
                "last_accessed": datetime.now().isoformat(),
                "size_bytes": 100,
                "entry_type": "response"
            }]
        )
        mock_collection.update.return_value = None
        
        # Get from cache
        result = await cache.get("test_key")
        
        assert result == test_data
        assert cache.stats.total_hits == 1
        assert cache.stats.total_misses == 0
        
        # Verify update was called to increment hit count
        mock_collection.update.assert_called_once()

    @pytest.mark.asyncio
    async def test_cache_get_miss(self, cache_collection):
        """Test cache miss scenario."""
        cache, mock_collection = cache_collection
        
        # Mock cache miss
        mock_collection.get.return_value = MagicMock(ids=[])
        
        # Get from cache
        result = await cache.get("nonexistent_key")
        
        assert result is None
        assert cache.stats.total_hits == 0
        assert cache.stats.total_misses == 1

    @pytest.mark.asyncio
    async def test_cache_delete(self, cache_collection):
        """Test cache deletion."""
        cache, mock_collection = cache_collection
        
        # Mock successful delete
        mock_collection.delete.return_value = None
        
        # Delete from cache
        success = await cache.delete("test_key")
        
        assert success is True
        mock_collection.delete.assert_called_once()

    @pytest.mark.asyncio
    async def test_cache_clear(self, cache_collection):
        """Test cache clearing."""
        cache, mock_collection = cache_collection
        
        # Mock get all and delete
        mock_collection.get.return_value = MagicMock(ids=["id1", "id2"])
        mock_collection.delete.return_value = None
        
        # Clear cache
        success = await cache.clear()
        
        assert success is True
        assert cache.stats.total_entries == 0
        assert cache.stats.total_hits == 0
        assert cache.stats.total_misses == 0


class TestCacheTTLAndExpiration:
    """Test TTL management and expiration."""

    @pytest.mark.asyncio
    async def test_cache_entry_expiration(self, cache_collection):
        """Test that expired entries are handled correctly."""
        cache, mock_collection = cache_collection
        
        # Mock expired entry
        expired_time = datetime.now() - timedelta(minutes=1)
        mock_collection.get.return_value = MagicMock(
            ids=["test_hash"],
            documents=['{"data": "value"}'],
            metadatas=[{
                "key": "test_key",
                "expires_at": expired_time.isoformat(),
                "hit_count": 0,
                "last_accessed": datetime.now().isoformat()
            }]
        )
        mock_collection.delete.return_value = None
        
        # Get should return None and delete expired entry
        result = await cache.get("test_key")
        
        assert result is None
        assert cache.stats.total_misses == 1
        mock_collection.delete.assert_called_once()

    @pytest.mark.asyncio
    async def test_cache_entry_model_expiration(self):
        """Test CacheEntry expiration logic."""
        # Non-expiring entry
        entry1 = CacheEntry(key="test", value="data", expires_at=None)
        assert entry1.is_expired() is False
        
        # Future expiration
        entry2 = CacheEntry(
            key="test", 
            value="data", 
            expires_at=datetime.now() + timedelta(minutes=5)
        )
        assert entry2.is_expired() is False
        
        # Past expiration
        entry3 = CacheEntry(
            key="test", 
            value="data", 
            expires_at=datetime.now() - timedelta(minutes=1)
        )
        assert entry3.is_expired() is True

    @pytest.mark.asyncio
    async def test_cache_cleanup_expired_entries(self, cache_collection):
        """Test background cleanup of expired entries."""
        cache, mock_collection = cache_collection
        
        # Mock expired entries
        now = datetime.now()
        expired_time = now - timedelta(minutes=1)
        valid_time = now + timedelta(minutes=5)
        
        mock_collection.get.return_value = MagicMock(
            ids=["expired_id", "valid_id"],
            metadatas=[
                {"expires_at": expired_time.isoformat()},
                {"expires_at": valid_time.isoformat()}
            ]
        )
        mock_collection.delete.return_value = None
        
        # Run cleanup
        await cache._cleanup_expired()
        
        # Should delete only expired entry
        mock_collection.delete.assert_called_once_with(ids=["expired_id"])


class TestCacheLRUEviction:
    """Test LRU eviction logic."""

    @pytest.mark.asyncio
    async def test_size_limit_check(self, cache_collection):
        """Test size limit checking."""
        cache, _ = cache_collection
        
        # Set current size
        cache.stats.total_size_bytes = 9 * 1024 * 1024  # 9MB
        
        # Check with 2MB addition (would exceed 10MB limit)
        should_evict = await cache._check_size_limit(2 * 1024 * 1024)
        assert should_evict is True
        
        # Check with 0.5MB addition (within limit)
        should_evict = await cache._check_size_limit(0.5 * 1024 * 1024)
        assert should_evict is False

    @pytest.mark.asyncio
    async def test_lru_eviction(self, cache_collection):
        """Test LRU eviction process."""
        cache, mock_collection = cache_collection
        
        # Mock entries with different access times
        old_time = datetime.now() - timedelta(hours=2)
        recent_time = datetime.now() - timedelta(minutes=5)
        
        mock_collection.get.return_value = MagicMock(
            ids=["old_id", "recent_id"],
            metadatas=[
                {"last_accessed": old_time.isoformat(), "size_bytes": 1000},
                {"last_accessed": recent_time.isoformat(), "size_bytes": 2000}
            ]
        )
        mock_collection.delete.return_value = None
        
        # Run LRU eviction
        await cache._evict_lru()
        
        # Should delete oldest entry
        mock_collection.delete.assert_called_once_with(ids=["old_id"])
        assert cache.stats.total_evictions == 1


class TestCacheStatistics:
    """Test cache statistics tracking."""

    def test_cache_stats_hit_tracking(self):
        """Test cache hit statistics tracking."""
        stats = CacheStats()
        
        # Record hits
        stats.record_hit(10.5)
        stats.record_hit(20.0)
        
        assert stats.total_hits == 2
        assert stats.total_misses == 0
        assert stats.avg_hit_time_ms == 15.25
        assert stats.hit_rate == 100.0

    def test_cache_stats_miss_tracking(self):
        """Test cache miss statistics tracking."""
        stats = CacheStats()
        
        # Record hits and misses
        stats.record_hit(10.0)
        stats.record_miss()
        stats.record_miss()
        
        assert stats.total_hits == 1
        assert stats.total_misses == 2
        assert stats.hit_rate == 33.33  # 1/3 * 100

    def test_cache_stats_hit_rate_calculation(self):
        """Test hit rate calculation accuracy."""
        stats = CacheStats()
        
        # No events
        assert stats.hit_rate == 0
        
        # All hits
        for _ in range(5):
            stats.record_hit(10.0)
        assert stats.hit_rate == 100.0
        
        # Mixed hits and misses
        for _ in range(5):
            stats.record_miss()
        assert stats.hit_rate == 50.0  # 5 hits, 5 misses

    @pytest.mark.asyncio
    async def test_get_stats_format(self, cache_collection):
        """Test statistics output format."""
        cache, _ = cache_collection
        
        # Set some stats
        cache.stats.total_hits = 10
        cache.stats.total_misses = 5
        cache.stats.avg_hit_time_ms = 15.5
        cache.stats.total_size_bytes = 1024 * 1024  # 1MB
        
        stats = cache.get_stats()
        
        assert "total_hits" in stats
        assert "hit_rate" in stats
        assert stats["hit_rate"].endswith("%")
        assert "size_mb" in stats
        assert stats["size_mb"] == 1.0


class TestCacheErrorHandling:
    """Test error handling and resilience."""

    @pytest.mark.asyncio
    async def test_get_error_handling(self, cache_collection):
        """Test error handling in get operation."""
        cache, mock_collection = cache_collection
        
        # Mock database error
        mock_collection.get.side_effect = Exception("Database error")
        
        # Should return None and record miss
        result = await cache.get("test_key")
        
        assert result is None
        assert cache.stats.total_misses == 1

    @pytest.mark.asyncio
    async def test_set_error_handling(self, cache_collection):
        """Test error handling in set operation."""
        cache, mock_collection = cache_collection
        
        # Mock database error
        mock_collection.upsert.side_effect = Exception("Database error")
        
        # Should return False
        success = await cache.set("test_key", "value")
        
        assert success is False

    @pytest.mark.asyncio
    async def test_delete_error_handling(self, cache_collection):
        """Test error handling in delete operation."""
        cache, mock_collection = cache_collection
        
        # Mock database error
        mock_collection.delete.side_effect = Exception("Database error")
        
        # Should return False
        success = await cache.delete("test_key")
        
        assert success is False

    @pytest.mark.asyncio
    async def test_cleanup_error_handling(self, cache_collection):
        """Test error handling in cleanup task."""
        cache, mock_collection = cache_collection
        
        # Mock database error
        mock_collection.get.side_effect = Exception("Database error")
        
        # Cleanup should not crash
        await cache._cleanup_expired()
        
        # Should continue running despite error


class TestCacheEntryModel:
    """Test CacheEntry model functionality."""

    def test_cache_entry_creation(self):
        """Test CacheEntry creation and defaults."""
        entry = CacheEntry(key="test", value={"data": "value"})
        
        assert entry.key == "test"
        assert entry.value == {"data": "value"}
        assert entry.hit_count == 0
        assert entry.size_bytes == 0
        assert entry.entry_type == "response"
        assert isinstance(entry.created_at, datetime)
        assert isinstance(entry.last_accessed, datetime)

    def test_cache_entry_metadata_conversion(self):
        """Test metadata conversion."""
        entry = CacheEntry(
            key="test",
            value="data",
            hit_count=5,
            size_bytes=1024,
            entry_type="query"
        )
        
        metadata = entry.to_metadata()
        
        assert metadata["key"] == "test"
        assert metadata["hit_count"] == 5
        assert metadata["size_bytes"] == 1024
        assert metadata["entry_type"] == "query"
        assert "created_at" in metadata
        assert "last_accessed" in metadata

    def test_cache_entry_document_serialization(self):
        """Test document serialization."""
        # String value
        entry1 = CacheEntry(key="test1", value="simple string")
        assert entry1.to_document() == "simple string"
        
        # Complex object
        entry2 = CacheEntry(key="test2", value={"data": "value", "count": 42})
        doc = entry2.to_document()
        assert isinstance(doc, str)
        
        # Should be valid JSON
        import json
        parsed = json.loads(doc)
        assert parsed["data"] == "value"
        assert parsed["count"] == 42
