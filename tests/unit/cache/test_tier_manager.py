"""
Unit tests for multi-tier cache manager.

Tests the core functionality of the three-tier caching system including
L1 (memory), L2 (Redis), and L3 (Firestore) cache operations with
automatic promotion and distributed statistics.

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import pytest
import asyncio
import json
from unittest.mock import AsyncMock, MagicMock, patch
from datetime import datetime

from de_onderbuik_v3.storage.cache.tier_manager import (
    CacheTierManager,
    DistributedCacheStatistics
)


class TestDistributedCacheStatistics:
    """Test distributed cache statistics functionality."""
    
    @pytest.fixture
    def mock_redis(self):
        """Mock Redis client."""
        mock = AsyncMock()
        mock.pipeline.return_value = mock
        mock.execute.return_value = [None, None, None]
        mock.scan.return_value = (0, [])
        return mock
    
    @pytest.fixture
    def stats(self, mock_redis):
        """Create DistributedCacheStatistics instance."""
        return DistributedCacheStatistics(mock_redis)
    
    async def test_record_hit(self, stats, mock_redis):
        """Test recording cache hits."""
        await stats.record_hit("L1", 1.5)
        
        # Verify pipeline operations
        mock_redis.pipeline.assert_called_once()
        mock_redis.hincrby.assert_called()
        mock_redis.hincrbyfloat.assert_called()
        mock_redis.expire.assert_called()
        mock_redis.execute.assert_called()
    
    async def test_record_miss(self, stats, mock_redis):
        """Test recording cache misses."""
        await stats.record_miss(2.0)
        
        # Verify pipeline operations
        mock_redis.pipeline.assert_called_once()
        mock_redis.hincrby.assert_called()
        mock_redis.hincrbyfloat.assert_called()
        mock_redis.expire.assert_called()
        mock_redis.execute.assert_called()
    
    async def test_get_metrics_empty(self, stats, mock_redis):
        """Test getting metrics when no data exists."""
        mock_redis.scan.return_value = (0, [])
        
        metrics = await stats.get_metrics()
        
        assert metrics == {}
        mock_redis.scan.assert_called()
    
    async def test_get_metrics_with_data(self, stats, mock_redis):
        """Test getting metrics with sample data."""
        # Mock SCAN to return sample keys
        mock_redis.scan.return_value = (0, ["cache:metrics:123:L1"])
        
        # Mock HGETALL to return sample stats
        mock_redis.hgetall.return_value = {
            "hits": "10",
            "misses": "2", 
            "latency_sum": "15.5"
        }
        
        metrics = await stats.get_metrics()
        
        assert "L1" in metrics
        assert metrics["L1"]["hit_rate"] == 10 / 12  # 10 hits / 12 total
        assert metrics["L1"]["total_requests"] == 12
        assert metrics["L1"]["avg_latency_ms"] == 15.5 / 12


class TestCacheTierManager:
    """Test multi-tier cache manager functionality."""
    
    @pytest.fixture
    def mock_settings(self):
        """Mock settings."""
        mock = MagicMock()
        mock.memory_cache_size = 100
        mock.google_cloud_project = "test-project"
        mock.get_redis_config.return_value = {
            "host": "localhost",
            "port": 6379,
            "db": 0,
            "decode_responses": True
        }
        return mock
    
    @pytest.fixture
    def mock_redis(self):
        """Mock Redis client."""
        mock = AsyncMock()
        mock.get.return_value = None
        mock.setex = AsyncMock()
        return mock
    
    @pytest.fixture
    def mock_firestore(self):
        """Mock Firestore client."""
        mock = MagicMock()
        doc_mock = MagicMock()
        doc_mock.exists = False
        mock.collection.return_value.document.return_value.get.return_value = doc_mock
        return mock
    
    @pytest.fixture
    async def cache_manager(self, mock_settings, mock_redis, mock_firestore):
        """Create CacheTierManager instance with mocked dependencies."""
        with patch('de_onderbuik_v3.storage.cache.tier_manager.get_settings') as mock_get_settings:
            mock_get_settings.return_value = mock_settings
            
            with patch('de_onderbuik_v3.storage.cache.tier_manager.redis.from_url') as mock_redis_from_url:
                mock_redis_from_url.return_value = mock_redis
                
                with patch('de_onderbuik_v3.storage.cache.tier_manager.firestore.Client') as mock_firestore_client:
                    mock_firestore_client.return_value = mock_firestore
                    
                    manager = CacheTierManager()
                    yield manager
                    
                    # Cleanup
                    await manager.close()
    
    async def test_memory_cache_hit(self, cache_manager):
        """Test L1 memory cache hit."""
        # Store value in memory cache
        cache_manager.memory_cache["test_key"] = {"data": "test_value"}
        
        result = await cache_manager.get("test_key")
        
        assert result == {"data": "test_value"}
    
    async def test_redis_cache_hit_with_promotion(self, cache_manager, mock_redis):
        """Test L2 Redis cache hit with promotion to L1."""
        test_data = {"data": "test_value"}
        mock_redis.get.return_value = json.dumps(test_data)
        
        result = await cache_manager.get("test_key")
        
        assert result == test_data
        # Verify promoted to L1
        assert cache_manager.memory_cache.get("test_key") == test_data
    
    async def test_cache_miss_all_tiers(self, cache_manager, mock_redis, mock_firestore):
        """Test cache miss across all tiers."""
        # Configure all tiers to return no data
        mock_redis.get.return_value = None
        
        doc_mock = MagicMock()
        doc_mock.exists = False
        mock_firestore.collection.return_value.document.return_value.get.return_value = doc_mock
        
        result = await cache_manager.get("nonexistent_key")
        
        assert result is None
    
    async def test_set_small_value(self, cache_manager, mock_redis, mock_firestore):
        """Test storing small value (should go to all tiers)."""
        test_data = {"small": "data"}
        
        await cache_manager.set("test_key", test_data, ttl=3600)
        
        # Verify stored in L1 (memory)
        assert cache_manager.memory_cache.get("test_key") == test_data
        
        # Verify stored in L2 (Redis)
        mock_redis.setex.assert_called_with(
            "test_key",
            3600,
            json.dumps(test_data)
        )
        
        # Verify stored in L3 (Firestore)
        mock_firestore.collection.assert_called_with("cache")
    
    async def test_set_large_value(self, cache_manager, mock_redis, mock_firestore):
        """Test storing large value (should skip L1)."""
        # Create large value (> 10KB)
        large_data = {"data": "x" * 11000}
        
        await cache_manager.set("large_key", large_data, ttl=3600)
        
        # Should not be in L1 (too large)
        assert "large_key" not in cache_manager.memory_cache
        
        # Should be in L2 (Redis)
        mock_redis.setex.assert_called()
        
        # Should be in L3 (Firestore)
        mock_firestore.collection.assert_called_with("cache")
    
    async def test_firestore_cache_hit_with_promotion(self, cache_manager, mock_redis, mock_firestore):
        """Test L3 Firestore cache hit with promotion."""
        test_data = {"data": "firestore_value"}
        
        # Mock Firestore document
        doc_mock = MagicMock()
        doc_mock.exists = True
        doc_mock.to_dict.return_value = {
            "value": test_data,
            "created_at": datetime.now(),
            "ttl": 3600,
            "access_count": 5
        }
        mock_firestore.collection.return_value.document.return_value.get.return_value = doc_mock
        
        # Mock Redis to return None (cache miss)
        mock_redis.get.return_value = None
        
        result = await cache_manager.get("firestore_key")
        
        assert result == test_data
        
        # Verify promotion attempted
        mock_firestore.collection.return_value.document.return_value.update.assert_called()
    
    async def test_cache_type_filtering(self, cache_manager, mock_redis):
        """Test cache type filtering."""
        # Store in memory
        cache_manager.memory_cache["test_key"] = {"data": "memory_value"}
        
        # Test memory-only lookup
        result = await cache_manager.get("test_key", cache_type="memory")
        assert result == {"data": "memory_value"}
        
        # Test redis-only lookup (should miss)
        result = await cache_manager.get("test_key", cache_type="redis")
        assert result is None
    
    async def test_error_handling_redis(self, cache_manager, mock_redis):
        """Test error handling for Redis operations."""
        # Mock Redis to raise exception
        mock_redis.get.side_effect = Exception("Redis connection error")
        
        # Should not raise exception, should continue to next tier
        result = await cache_manager.get("test_key")
        assert result is None
    
    async def test_error_handling_firestore(self, cache_manager, mock_redis, mock_firestore):
        """Test error handling for Firestore operations."""
        # Mock Redis miss
        mock_redis.get.return_value = None
        
        # Mock Firestore to raise exception
        mock_firestore.collection.return_value.document.return_value.get.side_effect = Exception("Firestore error")
        
        # Should not raise exception
        result = await cache_manager.get("test_key")
        assert result is None
    
    async def test_close_connections(self, cache_manager, mock_redis):
        """Test closing cache connections."""
        await cache_manager.close()
        
        mock_redis.close.assert_called_once()


class TestCacheIntegration:
    """Integration tests for cache functionality."""
    
    async def test_cache_promotion_workflow(self):
        """Test complete cache promotion workflow."""
        # This would be an integration test with real Redis/Firestore
        # For now, we'll use mocks to verify the workflow
        
        with patch('de_onderbuik_v3.storage.cache.tier_manager.get_settings') as mock_settings:
            mock_settings.return_value.memory_cache_size = 100
            mock_settings.return_value.google_cloud_project = "test"
            mock_settings.return_value.get_redis_config.return_value = {"host": "localhost"}
            
            with patch('de_onderbuik_v3.storage.cache.tier_manager.redis.from_url') as mock_redis_from_url:
                mock_redis = AsyncMock()
                mock_redis_from_url.return_value = mock_redis
                
                with patch('de_onderbuik_v3.storage.cache.tier_manager.firestore.Client') as mock_firestore:
                    firestore_mock = MagicMock()
                    mock_firestore.return_value = firestore_mock
                    
                    manager = CacheTierManager()
                    
                    # Test complete miss -> store -> hit workflow
                    
                    # 1. Initial miss
                    mock_redis.get.return_value = None
                    doc_mock = MagicMock()
                    doc_mock.exists = False
                    firestore_mock.collection.return_value.document.return_value.get.return_value = doc_mock
                    
                    result = await manager.get("workflow_key")
                    assert result is None
                    
                    # 2. Store value
                    test_data = {"workflow": "test"}
                    await manager.set("workflow_key", test_data)
                    
                    # 3. Verify stored in memory
                    assert manager.memory_cache.get("workflow_key") == test_data
                    
                    # 4. Test hit from memory
                    result = await manager.get("workflow_key")
                    assert result == test_data
                    
                    await manager.close()
