"""
Unit tests for SHA256-based cache key generation.

Tests the collision-resistant, hierarchical cache key generation system
with proper namespace separation and consistent parameter ordering.

@author: De Onderbuik v3 Team
@version: 1.0.0
"""

import pytest
import hashlib
import json

from de_onderbuik_v3.storage.cache.key_generator import (
    CacheKeyGenerator,
    get_key_generator
)


class TestCacheKeyGenerator:
    """Test SHA256-based cache key generation."""
    
    @pytest.fixture
    def key_generator(self):
        """Create CacheKeyGenerator instance."""
        return CacheKeyGenerator(version="v1")
    
    def test_generate_key_basic(self, key_generator):
        """Test basic key generation."""
        params = {"query": "test", "limit": 10}
        key = key_generator.generate_key("search", "results", params)
        
        # Should have hierarchical structure
        parts = key.split(":")
        assert len(parts) == 4
        assert parts[0] == "v1"
        assert parts[1] == "search"
        assert parts[2] == "results"
        assert len(parts[3]) == 16  # SHA256 truncated to 16 chars
    
    def test_generate_key_consistency(self, key_generator):
        """Test key generation consistency with same parameters."""
        params = {"query": "test", "limit": 10}
        
        key1 = key_generator.generate_key("search", "results", params)
        key2 = key_generator.generate_key("search", "results", params)
        
        assert key1 == key2
    
    def test_generate_key_parameter_order_independence(self, key_generator):
        """Test that parameter order doesn't affect key generation."""
        params1 = {"query": "test", "limit": 10, "filter": "active"}
        params2 = {"limit": 10, "filter": "active", "query": "test"}
        
        key1 = key_generator.generate_key("search", "results", params1)
        key2 = key_generator.generate_key("search", "results", params2)
        
        assert key1 == key2
    
    def test_generate_key_collision_resistance(self, key_generator):
        """Test collision resistance with similar parameters."""
        params1 = {"query": "test1"}
        params2 = {"query": "test2"}
        
        key1 = key_generator.generate_key("search", "results", params1)
        key2 = key_generator.generate_key("search", "results", params2)
        
        assert key1 != key2
    
    def test_generate_key_namespace_separation(self, key_generator):
        """Test namespace separation in keys."""
        params = {"query": "test"}
        
        key1 = key_generator.generate_key("search", "results", params)
        key2 = key_generator.generate_key("embeddings", "results", params)
        
        assert key1 != key2
        assert "search" in key1
        assert "embeddings" in key2
    
    def test_generate_key_operation_separation(self, key_generator):
        """Test operation separation in keys."""
        params = {"query": "test"}
        
        key1 = key_generator.generate_key("search", "results", params)
        key2 = key_generator.generate_key("search", "suggestions", params)
        
        assert key1 != key2
        assert "results" in key1
        assert "suggestions" in key2
    
    def test_generate_key_complex_parameters(self, key_generator):
        """Test key generation with complex nested parameters."""
        params = {
            "query": "complex search",
            "filters": {
                "category": "music",
                "date_range": {"start": "2024-01-01", "end": "2024-12-31"}
            },
            "sort": ["date", "relevance"],
            "limit": 50
        }
        
        key = key_generator.generate_key("search", "results", params)
        
        # Should generate valid key
        parts = key.split(":")
        assert len(parts) == 4
        assert parts[0] == "v1"
        assert len(parts[3]) == 16
    
    def test_generate_pattern(self, key_generator):
        """Test pattern generation for bulk operations."""
        pattern = key_generator.generate_pattern("search", "results")
        
        assert pattern == "v1:search:results:*"
    
    def test_generate_pattern_wildcards(self, key_generator):
        """Test pattern generation with wildcards."""
        pattern1 = key_generator.generate_pattern("*", "results")
        pattern2 = key_generator.generate_pattern("search", "*")
        pattern3 = key_generator.generate_pattern()
        
        assert pattern1 == "v1:*:results:*"
        assert pattern2 == "v1:search:*:*"
        assert pattern3 == "v1:*:*:*"
    
    def test_embedding_key(self, key_generator):
        """Test embedding key generation."""
        text = "This is a test text for embedding"
        
        key1 = key_generator.embedding_key(text)
        key2 = key_generator.embedding_key(text, model="custom-model")
        
        assert key1.startswith("v1:embeddings:default:")
        assert key2.startswith("v1:embeddings:custom-model:")
        assert len(key1.split(":")[-1]) == 16  # SHA256 truncated
        
        # Same text should generate same key
        key3 = key_generator.embedding_key(text)
        assert key1 == key3
    
    def test_search_key(self, key_generator):
        """Test search key generation."""
        query = "test search"
        filters = {"category": "music"}
        
        key = key_generator.search_key(query, filters)
        
        assert key.startswith("v1:search:results:")
        assert len(key.split(":")[-1]) == 16
    
    def test_context_key(self, key_generator):
        """Test context key generation."""
        context_id = "ctx_12345"
        
        key = key_generator.context_key(context_id)
        
        assert key == "v1:contexts:ctx_12345"
    
    def test_entity_key(self, key_generator):
        """Test entity key generation."""
        entity_name = "The Beatles"
        entity_type = "artist"
        
        key = key_generator.entity_key(entity_name, entity_type)
        
        assert key == "v1:entities:artist:the_beatles"
    
    def test_entity_key_normalization(self, key_generator):
        """Test entity key normalization."""
        # Test space replacement and lowercase
        key1 = key_generator.entity_key("The Rolling Stones", "artist")
        key2 = key_generator.entity_key("THE ROLLING STONES", "artist")
        
        assert key1 == "v1:entities:artist:the_rolling_stones"
        assert key2 == "v1:entities:artist:the_rolling_stones"
    
    def test_response_key(self, key_generator):
        """Test response key generation."""
        query = "What time does the concert start?"
        context_hash = "abc123def456"
        
        key = key_generator.response_key(query, context_hash)
        
        assert key.startswith("v1:responses:generate:")
        assert len(key.split(":")[-1]) == 16
    
    def test_conversation_key(self, key_generator):
        """Test conversation key generation."""
        session_id = "session_abc123"
        turn = 5
        
        key = key_generator.conversation_key(session_id, turn)
        
        assert key == "v1:conversations:session_abc123:5"
    
    def test_enrichment_key(self, key_generator):
        """Test enrichment key generation."""
        entity_name = "Concertgebouw"
        entity_category = "venue"
        
        key = key_generator.enrichment_key(entity_name, entity_category)
        
        assert key.startswith("v1:enrichments:data:")
        assert len(key.split(":")[-1]) == 16
    
    def test_extract_namespace(self, key_generator):
        """Test namespace extraction from keys."""
        key = "v1:search:results:abc123"
        
        namespace = key_generator.extract_namespace(key)
        
        assert namespace == "search"
    
    def test_extract_operation(self, key_generator):
        """Test operation extraction from keys."""
        key = "v1:search:results:abc123"
        
        operation = key_generator.extract_operation(key)
        
        assert operation == "results"
    
    def test_is_valid_key(self, key_generator):
        """Test key validation."""
        valid_key = "v1:search:results:abc123"
        invalid_key1 = "search:results:abc123"  # Missing version
        invalid_key2 = "v1:search"  # Too few parts
        invalid_key3 = "v1::results:abc123"  # Empty part
        
        assert key_generator.is_valid_key(valid_key) is True
        assert key_generator.is_valid_key(invalid_key1) is False
        assert key_generator.is_valid_key(invalid_key2) is False
        assert key_generator.is_valid_key(invalid_key3) is False
    
    def test_version_handling(self):
        """Test different version handling."""
        gen_v1 = CacheKeyGenerator(version="v1")
        gen_v2 = CacheKeyGenerator(version="v2")
        
        params = {"query": "test"}
        
        key_v1 = gen_v1.generate_key("search", "results", params)
        key_v2 = gen_v2.generate_key("search", "results", params)
        
        assert key_v1.startswith("v1:")
        assert key_v2.startswith("v2:")
        assert key_v1 != key_v2
    
    def test_error_handling(self, key_generator):
        """Test error handling in key generation."""
        # Test with non-serializable parameters
        params = {"function": lambda x: x}  # Non-serializable
        
        key = key_generator.generate_key("search", "results", params)
        
        # Should return fallback key
        assert key == "v1:search:results:error"
    
    def test_sha256_collision_resistance(self, key_generator):
        """Test SHA256 collision resistance properties."""
        # Generate many keys with similar parameters
        keys = set()
        
        for i in range(1000):
            params = {"query": f"test_{i}", "id": i}
            key = key_generator.generate_key("test", "collision", params)
            keys.add(key)
        
        # Should have 1000 unique keys (no collisions)
        assert len(keys) == 1000
    
    def test_hash_truncation_entropy(self, key_generator):
        """Test that hash truncation maintains sufficient entropy."""
        params1 = {"query": "test1"}
        params2 = {"query": "test2"}
        
        key1 = key_generator.generate_key("search", "results", params1)
        key2 = key_generator.generate_key("search", "results", params2)
        
        hash1 = key1.split(":")[-1]
        hash2 = key2.split(":")[-1]
        
        # 16 characters = 64 bits of entropy (sufficient for cache keys)
        assert len(hash1) == 16
        assert len(hash2) == 16
        assert hash1 != hash2
    
    def test_unicode_handling(self, key_generator):
        """Test proper Unicode handling in key generation."""
        # Test with Unicode text
        unicode_text = "Müsik Cøncert 音楽 🎵"
        
        key = key_generator.embedding_key(unicode_text)
        
        # Should generate valid key without errors
        assert key.startswith("v1:embeddings:default:")
        assert len(key.split(":")[-1]) == 16
    
    def test_large_parameter_handling(self, key_generator):
        """Test handling of large parameter sets."""
        # Create large parameter dictionary
        large_params = {f"param_{i}": f"value_{i}" for i in range(100)}
        
        key = key_generator.generate_key("test", "large", large_params)
        
        # Should generate valid key
        parts = key.split(":")
        assert len(parts) == 4
        assert len(parts[3]) == 16


class TestGlobalKeyGenerator:
    """Test global key generator singleton."""
    
    def test_get_key_generator_singleton(self):
        """Test that get_key_generator returns singleton."""
        gen1 = get_key_generator()
        gen2 = get_key_generator()
        
        assert gen1 is gen2
    
    def test_get_key_generator_functionality(self):
        """Test that global key generator works correctly."""
        gen = get_key_generator()
        
        key = gen.generate_key("test", "global", {"param": "value"})
        
        assert key.startswith("v1:test:global:")
        assert len(key.split(":")[-1]) == 16


class TestKeyGeneratorCompatibility:
    """Test compatibility and edge cases."""
    
    def test_empty_parameters(self):
        """Test key generation with empty parameters."""
        gen = CacheKeyGenerator()
        
        key = gen.generate_key("test", "empty", {})
        
        assert key.startswith("v1:test:empty:")
        assert len(key.split(":")[-1]) == 16
    
    def test_none_parameters(self):
        """Test key generation with None values."""
        gen = CacheKeyGenerator()
        
        params = {"query": "test", "filter": None, "limit": 10}
        key = gen.generate_key("test", "none", params)
        
        assert key.startswith("v1:test:none:")
        assert len(key.split(":")[-1]) == 16
    
    def test_nested_parameter_consistency(self):
        """Test consistency with nested parameters."""
        gen = CacheKeyGenerator()
        
        params1 = {
            "filters": {"a": 1, "b": 2},
            "sort": ["x", "y"]
        }
        
        params2 = {
            "sort": ["x", "y"],
            "filters": {"b": 2, "a": 1}
        }
        
        key1 = gen.generate_key("test", "nested", params1)
        key2 = gen.generate_key("test", "nested", params2)
        
        # Should be identical due to sorted serialization
        assert key1 == key2
