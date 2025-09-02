"""
SCAN safety tests for cache invalidation.

Critical tests to ensure that the cache invalidation system NEVER uses
the Redis KEYS command in production, which can block Redis servers.
All pattern matching must use SCAN for production safety.

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import pytest
import asyncio
from unittest.mock import AsyncMock, MagicMock, patch, call

from de_onderbuik_v3.storage.cache.invalidator import CacheInvalidator


class TestScanSafety:
    """Critical tests to ensure SCAN usage instead of KEYS command."""
    
    @pytest.fixture
    def mock_redis(self):
        """Mock Redis client with SCAN and KEYS methods."""
        mock = AsyncMock()
        
        # Mock SCAN to return sample data
        mock.scan.return_value = (0, ["key1", "key2", "key3"])
        
        # Mock KEYS method (should NEVER be called in production)
        mock.keys = AsyncMock()
        
        # Mock other operations
        mock.delete = AsyncMock(return_value=1)
        mock.pipeline.return_value = mock
        mock.execute.return_value = [1, 1, 1]
        
        return mock
    
    @pytest.fixture
    def mock_cache_manager(self):
        """Mock cache tier manager."""
        mock = MagicMock()
        mock.memory_cache = {}
        mock.firestore_cache = None
        return mock
    
    @pytest.fixture
    async def invalidator(self, mock_cache_manager, mock_redis):
        """Create CacheInvalidator with mocked dependencies."""
        with patch('de_onderbuik_v3.storage.cache.invalidator.get_settings') as mock_settings:
            mock_settings.return_value.get_redis_config.return_value = {
                "host": "localhost",
                "port": 6379
            }
            
            with patch('de_onderbuik_v3.storage.cache.invalidator.redis.from_url') as mock_redis_from_url:
                mock_redis_from_url.return_value = mock_redis
                
                invalidator = CacheInvalidator(mock_cache_manager)
                invalidator.redis_cache = mock_redis
                
                yield invalidator
                
                await invalidator.close()
    
    async def test_invalidate_pattern_uses_scan_not_keys(self, invalidator, mock_redis):
        """CRITICAL: Verify that pattern invalidation uses SCAN, never KEYS."""
        pattern = "v1:test:*"
        
        await invalidator.invalidate_pattern(pattern)
        
        # CRITICAL ASSERTION: SCAN must be called
        mock_redis.scan.assert_called()
        
        # CRITICAL ASSERTION: KEYS must NEVER be called
        mock_redis.keys.assert_not_called()
        
        # Verify SCAN was called with correct parameters
        scan_call = mock_redis.scan.call_args
        assert scan_call[0][0] == 0  # cursor
        assert scan_call[1]["match"] == pattern
        assert scan_call[1]["count"] == 100  # batch size
    
    async def test_invalidate_namespace_uses_scan(self, invalidator, mock_redis):
        """Verify namespace invalidation uses SCAN."""
        namespace = "embeddings"
        
        await invalidator.invalidate_namespace(namespace)
        
        # Must use SCAN
        mock_redis.scan.assert_called()
        
        # Must NEVER use KEYS
        mock_redis.keys.assert_not_called()
        
        # Verify pattern construction
        expected_pattern = "v1:embeddings:*"
        scan_call = mock_redis.scan.call_args
        assert scan_call[1]["match"] == expected_pattern
    
    async def test_get_cache_info_uses_scan(self, invalidator, mock_redis):
        """Verify cache info gathering uses SCAN."""
        pattern = "v1:*"
        
        await invalidator.get_cache_info(pattern)
        
        # Must use SCAN
        mock_redis.scan.assert_called()
        
        # Must NEVER use KEYS  
        mock_redis.keys.assert_not_called()
    
    async def test_scan_with_large_dataset(self, invalidator, mock_redis):
        """Test SCAN behavior with large datasets (multiple iterations)."""
        # Mock multiple SCAN iterations
        mock_redis.scan.side_effect = [
            (1, ["key1", "key2"]),  # First iteration
            (2, ["key3", "key4"]),  # Second iteration
            (0, ["key5"])           # Final iteration (cursor = 0)
        ]
        
        await invalidator.invalidate_pattern("v1:large:*")
        
        # Verify SCAN was called multiple times
        assert mock_redis.scan.call_count == 3
        
        # Verify KEYS was never called
        mock_redis.keys.assert_not_called()
        
        # Verify all keys were processed
        assert mock_redis.delete.call_count == 5  # 5 keys total
    
    async def test_scan_batch_processing(self, invalidator, mock_redis):
        """Test that SCAN processes keys in batches efficiently."""
        # Mock SCAN to return batch of keys
        test_keys = [f"key{i}" for i in range(150)]  # More than batch size
        mock_redis.scan.side_effect = [
            (1, test_keys[:100]),   # First batch
            (0, test_keys[100:])    # Second batch
        ]
        
        await invalidator.invalidate_pattern("v1:batch:*")
        
        # Verify SCAN called twice (for batches)
        assert mock_redis.scan.call_count == 2
        
        # Verify pipeline was used for batch operations
        mock_redis.pipeline.assert_called()
        
        # Verify KEYS never called
        mock_redis.keys.assert_not_called()
    
    async def test_scan_error_handling(self, invalidator, mock_redis):
        """Test error handling during SCAN operations."""
        # Mock SCAN to raise exception
        mock_redis.scan.side_effect = Exception("Redis connection error")
        
        # Should not raise exception
        await invalidator.invalidate_pattern("v1:error:*")
        
        # Verify SCAN was attempted
        mock_redis.scan.assert_called()
        
        # Verify KEYS was never called even during error
        mock_redis.keys.assert_not_called()
    
    async def test_cleanup_expired_dependencies_uses_scan(self, invalidator, mock_redis):
        """Verify dependency cleanup uses SCAN."""
        await invalidator.clear_expired_dependencies()
        
        # Must use SCAN to find dependency keys
        mock_redis.scan.assert_called()
        
        # Must NEVER use KEYS
        mock_redis.keys.assert_not_called()
        
        # Verify correct pattern for dependencies
        scan_call = mock_redis.scan.call_args
        assert "cache:deps:" in scan_call[1]["match"]
    
    async def test_scan_cursor_progression(self, invalidator, mock_redis):
        """Test proper cursor progression in SCAN iterations."""
        # Mock SCAN with cursor progression
        mock_redis.scan.side_effect = [
            (123, ["key1"]),  # cursor = 123
            (456, ["key2"]),  # cursor = 456  
            (0, ["key3"])     # cursor = 0 (end)
        ]
        
        await invalidator.invalidate_pattern("v1:cursor:*")
        
        # Verify SCAN called with proper cursor progression
        scan_calls = mock_redis.scan.call_args_list
        
        # First call: cursor = 0
        assert scan_calls[0][0][0] == 0
        
        # Second call: cursor = 123
        assert scan_calls[1][0][0] == 123
        
        # Third call: cursor = 456
        assert scan_calls[2][0][0] == 456
        
        # Verify KEYS never called
        mock_redis.keys.assert_not_called()
    
    async def test_concurrent_scan_operations(self, invalidator, mock_redis):
        """Test multiple concurrent SCAN operations."""
        # Run multiple invalidation operations concurrently
        tasks = [
            invalidator.invalidate_pattern("v1:concurrent1:*"),
            invalidator.invalidate_pattern("v1:concurrent2:*"),
            invalidator.invalidate_pattern("v1:concurrent3:*")
        ]
        
        await asyncio.gather(*tasks)
        
        # Verify SCAN was used for all operations
        assert mock_redis.scan.call_count >= 3
        
        # Verify KEYS was never used
        mock_redis.keys.assert_not_called()
    
    async def test_scan_with_empty_results(self, invalidator, mock_redis):
        """Test SCAN behavior with no matching keys."""
        # Mock SCAN to return no keys
        mock_redis.scan.return_value = (0, [])
        
        await invalidator.invalidate_pattern("v1:nonexistent:*")
        
        # Verify SCAN was called
        mock_redis.scan.assert_called_once()
        
        # Verify KEYS was not called
        mock_redis.keys.assert_not_called()
        
        # Verify no delete operations (no keys found)
        mock_redis.delete.assert_not_called()


class TestProductionSafetyGuards:
    """Additional safety tests for production deployment."""
    
    async def test_keys_command_not_imported(self):
        """Verify KEYS command is not accidentally imported or used."""
        # Import the invalidator module
        from de_onderbuik_v3.storage.cache import invalidator
        
        # Check that the module doesn't contain any KEYS usage
        module_source = invalidator.__file__
        
        with open(module_source, 'r') as f:
            source_code = f.read()
        
        # CRITICAL: Source code must not contain KEYS usage
        assert "redis.keys(" not in source_code.lower()
        assert ".keys(" not in source_code.lower()
        assert "redis_cache.keys" not in source_code.lower()
        
        # Should contain SCAN usage
        assert "scan(" in source_code.lower()
    
    async def test_monitoring_uses_scan(self):
        """Verify monitoring components use SCAN."""
        from de_onderbuik_v3.storage.cache.monitoring import metrics_store
        
        with open(metrics_store.__file__, 'r') as f:
            source_code = f.read()
        
        # Must use SCAN, not KEYS
        assert "scan(" in source_code.lower()
        assert "redis.keys(" not in source_code.lower()
    
    async def test_warming_uses_scan_for_cleanup(self):
        """Verify cache warming uses SCAN for cleanup operations."""
        from de_onderbuik_v3.storage.cache.warming import lock_manager
        
        with open(lock_manager.__file__, 'r') as f:
            source_code = f.read()
        
        # Must use SCAN for lock cleanup
        assert "scan(" in source_code.lower()
        assert "redis.keys(" not in source_code.lower()


class TestScanPerformance:
    """Tests for SCAN performance characteristics."""
    
    async def test_scan_batch_size_configuration(self, invalidator, mock_redis):
        """Test SCAN batch size is properly configured."""
        await invalidator.invalidate_pattern("v1:performance:*")
        
        # Verify SCAN called with appropriate batch size
        scan_call = mock_redis.scan.call_args
        batch_size = scan_call[1]["count"]
        
        # Should use reasonable batch size (not too small, not too large)
        assert 50 <= batch_size <= 1000
        assert batch_size == 100  # Expected default
    
    async def test_scan_memory_efficiency(self, invalidator, mock_redis):
        """Test SCAN operations are memory efficient."""
        # Mock large number of keys
        large_key_set = [f"key{i}" for i in range(10000)]
        
        # Mock SCAN to return keys in batches
        batch_size = 100
        batches = [large_key_set[i:i+batch_size] for i in range(0, len(large_key_set), batch_size)]
        
        scan_responses = []
        for i, batch in enumerate(batches):
            cursor = 0 if i == len(batches) - 1 else i + 1
            scan_responses.append((cursor, batch))
        
        mock_redis.scan.side_effect = scan_responses
        
        await invalidator.invalidate_pattern("v1:large:*")
        
        # Verify SCAN was called multiple times (batched)
        assert mock_redis.scan.call_count == len(batches)
        
        # Verify KEYS was never called (would load all keys at once)
        mock_redis.keys.assert_not_called()
    
    async def test_scan_non_blocking_behavior(self, invalidator, mock_redis):
        """Test SCAN operations don't block Redis server."""
        # This test verifies that we use SCAN instead of KEYS
        # KEYS would block the Redis server, SCAN does not
        
        await invalidator.invalidate_pattern("v1:nonblocking:*")
        
        # Verify SCAN is used (non-blocking)
        mock_redis.scan.assert_called()
        
        # Verify KEYS is not used (would block)
        mock_redis.keys.assert_not_called()
        
        # Verify SCAN parameters are production-safe
        scan_call = mock_redis.scan.call_args
        assert scan_call[1]["count"] <= 1000  # Reasonable batch size
