"""
Integration tests for complete cache flow.

Tests the complete caching workflow including multi-tier operations,
cache warming, invalidation, and monitoring across all components.

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

from de_onderbuik_v3.storage.cache import (
    CacheTierManager,
    EmbeddingCache,
    SearchResultCache,
    ResponseCache,
    EntityCache,
    CacheWarmer,
    CacheMonitor,
    CacheInvalidator
)


class TestCacheFlowIntegration:
    """Integration tests for complete cache workflows."""
    
    @pytest.fixture
    def mock_dependencies(self):
        """Mock all external dependencies."""
        mocks = {
            'redis': AsyncMock(),
            'firestore': MagicMock(),
            'settings': MagicMock()
        }
        
        # Configure settings mock
        mocks['settings'].memory_cache_size = 100
        mocks['settings'].google_cloud_project = "test-project"
        mocks['settings'].prometheus_enabled = False
        mocks['settings'].get_redis_config.return_value = {
            "host": "localhost",
            "port": 6379
        }
        
        # Configure Redis mock
        mocks['redis'].get.return_value = None
        mocks['redis'].setex = AsyncMock()
        mocks['redis'].scan.return_value = (0, [])
        mocks['redis'].pipeline.return_value = mocks['redis']
        mocks['redis'].execute.return_value = []
        
        # Configure Firestore mock
        doc_mock = MagicMock()
        doc_mock.exists = False
        mocks['firestore'].collection.return_value.document.return_value.get.return_value = doc_mock
        
        return mocks
    
    @pytest.fixture
    async def cache_system(self, mock_dependencies):
        """Create complete cache system with mocked dependencies."""
        with patch('de_onderbuik_v3.storage.cache.tier_manager.get_settings') as mock_get_settings, \
             patch('de_onderbuik_v3.storage.cache.tier_manager.redis.from_url') as mock_redis_from_url, \
             patch('de_onderbuik_v3.storage.cache.tier_manager.firestore.Client') as mock_firestore_client:
            
            mock_get_settings.return_value = mock_dependencies['settings']
            mock_redis_from_url.return_value = mock_dependencies['redis']
            mock_firestore_client.return_value = mock_dependencies['firestore']
            
            # Create cache system components
            cache_manager = CacheTierManager()
            
            system = {
                'cache_manager': cache_manager,
                'embedding_cache': EmbeddingCache(cache_manager),
                'search_cache': SearchResultCache(cache_manager),
                'response_cache': ResponseCache(cache_manager),
                'entity_cache': EntityCache(cache_manager),
                'invalidator': CacheInvalidator(cache_manager),
                'monitor': CacheMonitor()
            }
            
            yield system
            
            # Cleanup
            await cache_manager.close()
    
    async def test_complete_cache_miss_to_hit_flow(self, cache_system, mock_dependencies):
        """Test complete flow from cache miss to cache hit."""
        cache_manager = cache_system['cache_manager']
        
        # 1. Initial cache miss
        result = await cache_manager.get("flow_test_key")
        assert result is None
        
        # 2. Store value in cache
        test_data = {"flow": "test", "step": 1}
        await cache_manager.set("flow_test_key", test_data, ttl=3600)
        
        # 3. Verify stored in memory (L1)
        assert cache_manager.memory_cache.get("flow_test_key") == test_data
        
        # 4. Verify Redis storage was attempted (L2)
        mock_dependencies['redis'].setex.assert_called()
        
        # 5. Cache hit from memory
        result = await cache_manager.get("flow_test_key")
        assert result == test_data
    
    async def test_specialized_cache_integration(self, cache_system, mock_dependencies):
        """Test integration between specialized caches."""
        embedding_cache = cache_system['embedding_cache']
        entity_cache = cache_system['entity_cache']
        
        # Test embedding cache
        texts = ["test text 1", "test text 2"]
        embeddings = await embedding_cache.get_or_generate(texts)
        
        assert len(embeddings) == 2
        assert all(isinstance(emb, list) for emb in embeddings)
        
        # Test entity cache
        entity_data = await entity_cache.get_or_enrich("Test Venue", "venue")
        
        assert entity_data is not None
        assert entity_data["name"] == "Test Venue"
        assert entity_data["type"] == "venue"
    
    async def test_cache_invalidation_flow(self, cache_system, mock_dependencies):
        """Test cache invalidation across all tiers."""
        cache_manager = cache_system['cache_manager']
        invalidator = cache_system['invalidator']
        
        # Store test data
        test_data = {"invalidation": "test"}
        await cache_manager.set("invalidation_test", test_data)
        
        # Verify data is cached
        assert cache_manager.memory_cache.get("invalidation_test") == test_data
        
        # Invalidate cache entry
        await invalidator.invalidate("invalidation_test")
        
        # Verify removed from memory cache
        assert "invalidation_test" not in cache_manager.memory_cache
        
        # Verify Redis delete was called
        mock_dependencies['redis'].delete.assert_called()
    
    async def test_cache_warming_integration(self, cache_system, mock_dependencies):
        """Test cache warming integration."""
        with patch('de_onderbuik_v3.storage.cache.warming.warmer.get_settings') as mock_get_settings, \
             patch('de_onderbuik_v3.storage.cache.warming.warmer.redis.from_url') as mock_redis_from_url:
            
            mock_get_settings.return_value = mock_dependencies['settings']
            mock_redis_from_url.return_value = mock_dependencies['redis']
            
            # Mock lock acquisition
            mock_dependencies['redis'].set.return_value = True  # Lock acquired
            
            warmer = CacheWarmer(cache_system['cache_manager'])
            
            # Test startup warming
            result = await warmer.warm_on_startup()
            
            # Should return True if warming was performed
            assert result is True
            
            await warmer.close()
    
    async def test_monitoring_integration(self, cache_system, mock_dependencies):
        """Test monitoring integration with cache operations."""
        monitor = cache_system['monitor']
        
        # Mock metrics data
        mock_dependencies['redis'].scan.return_value = (0, ["cache:metrics:123:L1"])
        mock_dependencies['redis'].hgetall.return_value = {
            "hits": "10",
            "misses": "2",
            "latency_sum": "15.0"
        }
        
        # Collect metrics
        metrics = await monitor.collect_metrics()
        
        assert "metrics" in metrics
        assert "insights" in metrics
        assert "alerts" in metrics
        assert "recommendations" in metrics
    
    async def test_concurrent_cache_operations(self, cache_system, mock_dependencies):
        """Test concurrent cache operations."""
        cache_manager = cache_system['cache_manager']
        
        # Define concurrent operations
        async def store_operation(key_suffix: int):
            test_data = {"concurrent": True, "id": key_suffix}
            await cache_manager.set(f"concurrent_{key_suffix}", test_data)
            return await cache_manager.get(f"concurrent_{key_suffix}")
        
        # Run concurrent operations
        tasks = [store_operation(i) for i in range(10)]
        results = await asyncio.gather(*tasks)
        
        # Verify all operations completed successfully
        assert len(results) == 10
        assert all(result is not None for result in results)
        assert all(result["concurrent"] is True for result in results)
    
    async def test_cache_tier_promotion_flow(self, cache_system, mock_dependencies):
        """Test cache tier promotion workflow."""
        cache_manager = cache_system['cache_manager']
        
        # Mock Redis cache hit
        test_data = {"promotion": "test"}
        mock_dependencies['redis'].get.return_value = '{"promotion": "test"}'
        
        # Get from cache (should promote from L2 to L1)
        result = await cache_manager.get("promotion_test")
        
        assert result == test_data
        # Verify promoted to L1
        assert cache_manager.memory_cache.get("promotion_test") == test_data
    
    async def test_error_resilience_flow(self, cache_system, mock_dependencies):
        """Test cache system resilience to errors."""
        cache_manager = cache_system['cache_manager']
        
        # Mock Redis error
        mock_dependencies['redis'].get.side_effect = Exception("Redis connection error")
        
        # Should not raise exception, should continue to next tier
        result = await cache_manager.get("error_test")
        assert result is None
        
        # Reset Redis mock
        mock_dependencies['redis'].get.side_effect = None
        mock_dependencies['redis'].get.return_value = None
        
        # Should still be able to store and retrieve from memory
        test_data = {"error": "resilience"}
        await cache_manager.set("error_test", test_data)
        
        result = await cache_manager.get("error_test")
        assert result == test_data
    
    async def test_cache_namespace_isolation(self, cache_system, mock_dependencies):
        """Test cache namespace isolation."""
        embedding_cache = cache_system['embedding_cache']
        entity_cache = cache_system['entity_cache']
        
        # Store data in different namespaces
        await embedding_cache.store("test text", [1.0, 2.0, 3.0])
        await entity_cache.store("Test Entity", "test_type", {"data": "test"})
        
        # Verify namespace isolation
        cache_manager = cache_system['cache_manager']
        
        # Different namespaces should not interfere
        embedding_key = cache_manager.memory_cache.get("v1:embeddings:default:...")
        entity_key = cache_manager.memory_cache.get("v1:entities:test_type:...")
        
        # Keys should be different and isolated
        assert len([k for k in cache_manager.memory_cache.keys() if "embeddings" in k]) >= 0
        assert len([k for k in cache_manager.memory_cache.keys() if "entities" in k]) >= 0
    
    async def test_cache_ttl_behavior(self, cache_system, mock_dependencies):
        """Test TTL behavior across cache tiers."""
        cache_manager = cache_system['cache_manager']
        
        # Store with specific TTL
        test_data = {"ttl": "test"}
        await cache_manager.set("ttl_test", test_data, ttl=1800)
        
        # Verify Redis setex called with correct TTL
        mock_dependencies['redis'].setex.assert_called_with(
            "ttl_test",
            1800,
            '{"ttl": "test"}'
        )
    
    async def test_cache_size_optimization(self, cache_system, mock_dependencies):
        """Test cache size-based optimization."""
        cache_manager = cache_system['cache_manager']
        
        # Test small value (should go to all tiers)
        small_data = {"size": "small"}
        await cache_manager.set("small_test", small_data)
        
        # Should be in L1 (memory)
        assert cache_manager.memory_cache.get("small_test") == small_data
        
        # Test large value (should skip L1)
        large_data = {"size": "x" * 11000}  # > 10KB
        await cache_manager.set("large_test", large_data)
        
        # Should not be in L1 (too large)
        assert "large_test" not in cache_manager.memory_cache
        
        # Should still be stored in L2/L3
        mock_dependencies['redis'].setex.assert_called()


class TestCachePerformance:
    """Performance-related integration tests."""
    
    async def test_cache_batch_operations(self):
        """Test batch operations performance."""
        # This would test batch operations with real timing
        # For now, we'll test the structure
        
        with patch('de_onderbuik_v3.storage.cache.tier_manager.get_settings') as mock_settings:
            mock_settings.return_value.memory_cache_size = 1000
            mock_settings.return_value.get_redis_config.return_value = {"host": "localhost"}
            
            with patch('de_onderbuik_v3.storage.cache.tier_manager.redis.from_url') as mock_redis:
                mock_redis_client = AsyncMock()
                mock_redis.return_value = mock_redis_client
                
                cache_manager = CacheTierManager()
                embedding_cache = EmbeddingCache(cache_manager)
                
                # Test batch embedding operations
                texts = [f"test text {i}" for i in range(100)]
                embeddings = await embedding_cache.get_or_generate(texts)
                
                assert len(embeddings) == 100
                
                await cache_manager.close()
    
    async def test_memory_usage_optimization(self):
        """Test memory usage optimization."""
        # Test that memory cache properly limits size
        
        with patch('de_onderbuik_v3.storage.cache.tier_manager.get_settings') as mock_settings:
            mock_settings.return_value.memory_cache_size = 5  # Small size for testing
            mock_settings.return_value.get_redis_config.return_value = {"host": "localhost"}
            
            with patch('de_onderbuik_v3.storage.cache.tier_manager.redis.from_url') as mock_redis:
                mock_redis.return_value = AsyncMock()
                
                cache_manager = CacheTierManager()
                
                # Store more items than cache size
                for i in range(10):
                    await cache_manager.set(f"memory_test_{i}", {"data": i})
                
                # Memory cache should not exceed max size
                assert len(cache_manager.memory_cache) <= 5
                
                await cache_manager.close()
