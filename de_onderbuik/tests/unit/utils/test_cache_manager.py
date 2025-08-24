"""
Comprehensive test suite for cache manager utilities.

Tests cover:
- Key generation and normalization
- TTL management and expiration logic
- Batch operations and performance
- Error handling scenarios
- Concurrency and thread safety
- Performance characteristics
- Cost tracking functionality
- Perceptual hashing operations
- Image deduplication logic
- Hash distance calculations
"""

import pytest
from unittest.mock import Mock, patch, MagicMock, call
from datetime import datetime, timedelta
from typing import Dict, List, Any
import threading
import time
import tempfile
import os

from de_onderbuik.utils.cache_manager import (
    CacheManager,
    VenueCacheManager,
    ArtistCacheManager,
    PerceptualHashManager,
    ImageDeduplicationCache,
    CostAwareCacheManager,
    create_venue_cache,
    create_artist_cache,
    create_image_dedup_cache,
    create_cost_aware_cache
)


class TestCacheManager:
    """Test suite for base CacheManager class."""

    @pytest.fixture
    def mock_firestore_client(self):
        """Mock Firestore client with collections."""
        client = Mock()
        collection = Mock()
        client.collection.return_value = collection
        return client, collection

    @pytest.fixture
    def cache_manager(self, mock_firestore_client):
        """Create CacheManager instance with mocked Firestore."""
        client, collection = mock_firestore_client
        with patch('de_onderbuik.utils.cache_manager.firestore.Client', return_value=client):
            manager = CacheManager('test_collection', ttl_days=1)
            manager.db = client
            manager.collection = collection
            return manager

    def test_init_with_project_id(self):
        """Test CacheManager initialization with project ID."""
        with patch('de_onderbuik.utils.cache_manager.firestore.Client') as mock_client:
            CacheManager('test_collection', project_id='test-project')
            mock_client.assert_called_once_with(project='test-project')

    def test_init_without_project_id(self):
        """Test CacheManager initialization without project ID."""
        with patch('de_onderbuik.utils.cache_manager.firestore.Client') as mock_client:
            CacheManager('test_collection')
            mock_client.assert_called_once_with()

    def test_normalize_key_basic(self, cache_manager):
        """Test basic key normalization."""
        result = cache_manager._normalize_key("Test Key 123")
        assert isinstance(result, str)
        assert '_' in result  # Should have hash suffix
        assert 'test_key_123' in result

    def test_normalize_key_unicode(self, cache_manager):
        """Test key normalization with unicode characters."""
        result = cache_manager._normalize_key("Café München")
        assert isinstance(result, str)
        assert 'cafe_munchen' in result.lower()

    def test_normalize_key_special_chars(self, cache_manager):
        """Test key normalization with special characters."""
        result = cache_manager._normalize_key("Test@#$%Key!@#")
        assert isinstance(result, str)
        assert '@' not in result
        assert '#' not in result

    def test_normalize_key_collision_resistance(self, cache_manager):
        """Test that similar keys generate different normalized keys."""
        key1 = cache_manager._normalize_key("test key")
        key2 = cache_manager._normalize_key("testkey")
        assert key1 != key2

    def test_normalize_key_error_handling(self, cache_manager):
        """Test key normalization error handling."""
        # Test with problematic input
        result = cache_manager._normalize_key("")
        assert isinstance(result, str)
        assert len(result) > 0

    def test_get_cache_hit(self, cache_manager):
        """Test successful cache get operation."""
        # Mock document exists and is not expired
        mock_doc = Mock()
        mock_doc.exists = True
        mock_doc.to_dict.return_value = {
            'payload': {'data': 'test'},
            'cached_at': datetime.now() - timedelta(minutes=30)
        }
        
        cache_manager.collection.document.return_value.get.return_value = mock_doc
        
        result = cache_manager.get('test_key')
        
        assert result == {'data': 'test'}
        assert cache_manager.stats['hits'] == 1
        assert cache_manager.stats['misses'] == 0

    def test_get_cache_miss(self, cache_manager):
        """Test cache miss scenario."""
        # Mock document doesn't exist
        mock_doc = Mock()
        mock_doc.exists = False
        
        cache_manager.collection.document.return_value.get.return_value = mock_doc
        
        result = cache_manager.get('test_key')
        
        assert result is None
        assert cache_manager.stats['hits'] == 0
        assert cache_manager.stats['misses'] == 1

    def test_get_expired_entry(self, cache_manager):
        """Test retrieval of expired cache entry."""
        # Mock expired document
        mock_doc = Mock()
        mock_doc.exists = True
        mock_doc.to_dict.return_value = {
            'payload': {'data': 'test'},
            'cached_at': datetime.now() - timedelta(days=2)  # Expired
        }
        mock_doc_ref = Mock()
        mock_doc_ref.get.return_value = mock_doc
        mock_doc_ref.delete = Mock()
        
        cache_manager.collection.document.return_value = mock_doc_ref
        
        result = cache_manager.get('test_key')
        
        assert result is None
        assert cache_manager.stats['expired'] == 1
        mock_doc_ref.delete.assert_called_once()

    def test_get_with_timezone_aware_datetime(self, cache_manager):
        """Test cache get with timezone-aware datetime."""
        from datetime import timezone
        
        mock_doc = Mock()
        mock_doc.exists = True
        mock_doc.to_dict.return_value = {
            'payload': {'data': 'test'},
            'cached_at': datetime.now(timezone.utc) - timedelta(minutes=30)
        }
        
        cache_manager.collection.document.return_value.get.return_value = mock_doc
        
        result = cache_manager.get('test_key')
        
        assert result == {'data': 'test'}
        assert cache_manager.stats['hits'] == 1

    def test_get_compressed_payload(self, cache_manager):
        """Test retrieval of compressed payload."""
        import json
        import gzip
        import base64
        
        # Create compressed payload
        original_data = {'large_data': 'x' * 2000}  # Large enough to trigger compression
        json_str = json.dumps(original_data)
        compressed = gzip.compress(json_str.encode('utf-8'))
        compressed_str = base64.b64encode(compressed).decode('utf-8')
        
        mock_doc = Mock()
        mock_doc.exists = True
        mock_doc.to_dict.return_value = {
            'payload': compressed_str,
            'cached_at': datetime.now() - timedelta(minutes=30)
        }
        
        cache_manager.collection.document.return_value.get.return_value = mock_doc
        
        result = cache_manager.get('test_key')
        
        assert result == original_data

    def test_get_error_handling(self, cache_manager):
        """Test error handling in get operation."""
        cache_manager.collection.document.side_effect = Exception("Firestore error")
        
        result = cache_manager.get('test_key')
        
        assert result is None
        assert cache_manager.stats['errors'] == 1

    def test_set_success(self, cache_manager):
        """Test successful cache set operation."""
        mock_doc_ref = Mock()
        cache_manager.collection.document.return_value = mock_doc_ref
        
        result = cache_manager.set('test_key', {'data': 'test'})
        
        assert result is True
        mock_doc_ref.set.assert_called_once()
        
        # Check the data structure
        call_args = mock_doc_ref.set.call_args[0][0]
        assert 'payload' in call_args
        assert 'cached_at' in call_args
        assert 'key_original' in call_args
        assert call_args['key_original'] == 'test_key'

    def test_set_with_metadata(self, cache_manager):
        """Test cache set with metadata."""
        mock_doc_ref = Mock()
        cache_manager.collection.document.return_value = mock_doc_ref
        
        metadata = {'source': 'api', 'version': '1.0'}
        result = cache_manager.set('test_key', {'data': 'test'}, metadata)
        
        assert result is True
        call_args = mock_doc_ref.set.call_args[0][0]
        assert call_args['metadata'] == metadata

    def test_set_large_payload_compression(self, cache_manager):
        """Test that large payloads get compressed."""
        mock_doc_ref = Mock()
        cache_manager.collection.document.return_value = mock_doc_ref
        
        # Large payload that should trigger compression
        large_payload = {'data': 'x' * 2000}
        result = cache_manager.set('test_key', large_payload)
        
        assert result is True
        call_args = mock_doc_ref.set.call_args[0][0]
        # Payload should be a string (compressed) not dict
        assert isinstance(call_args['payload'], str)

    def test_set_raw_key(self, cache_manager):
        """Test cache set with raw key (no normalization)."""
        mock_doc_ref = Mock()
        cache_manager.collection.document.return_value = mock_doc_ref
        
        result = cache_manager.set('raw_key', {'data': 'test'}, raw=True)
        
        assert result is True
        cache_manager.collection.document.assert_called_with('raw_key')

    def test_set_error_handling(self, cache_manager):
        """Test error handling in set operation."""
        cache_manager.collection.document.return_value.set.side_effect = Exception("Firestore error")
        
        result = cache_manager.set('test_key', {'data': 'test'})
        
        assert result is False
        assert cache_manager.stats['errors'] == 1

    def test_delete_success(self, cache_manager):
        """Test successful cache delete operation."""
        mock_doc_ref = Mock()
        cache_manager.collection.document.return_value = mock_doc_ref
        
        result = cache_manager.delete('test_key')
        
        assert result is True
        mock_doc_ref.delete.assert_called_once()

    def test_delete_error_handling(self, cache_manager):
        """Test error handling in delete operation."""
        cache_manager.collection.document.return_value.delete.side_effect = Exception("Delete error")
        
        result = cache_manager.delete('test_key')
        
        assert result is False
        assert cache_manager.stats['errors'] == 1

    def test_get_multi_success(self, cache_manager):
        """Test successful batch get operation."""
        # Mock multiple documents
        mock_doc1 = Mock()
        mock_doc1.exists = True
        mock_doc1.id = cache_manager._normalize_key('key1')
        mock_doc1.to_dict.return_value = {
            'payload': {'data': 'test1'},
            'cached_at': datetime.now() - timedelta(minutes=30)
        }
        
        mock_doc2 = Mock()
        mock_doc2.exists = False
        mock_doc2.id = cache_manager._normalize_key('key2')
        
        cache_manager.db.get_all.return_value = [mock_doc1, mock_doc2]
        
        result = cache_manager.get_multi(['key1', 'key2'])
        
        assert result['key1'] == {'data': 'test1'}
        assert result['key2'] is None
        assert cache_manager.stats['hits'] == 1
        assert cache_manager.stats['misses'] == 1

    def test_get_multi_empty_keys(self, cache_manager):
        """Test get_multi with empty key list."""
        result = cache_manager.get_multi([])
        assert result == {}

    def test_get_multi_batch_processing(self, cache_manager):
        """Test get_multi with large number of keys (batch processing)."""
        keys = [f'key_{i}' for i in range(600)]  # More than batch size of 500
        
        # Mock documents for both batches
        mock_docs_batch1 = []
        mock_docs_batch2 = []
        
        for i in range(500):
            mock_doc = Mock()
            mock_doc.exists = True
            mock_doc.id = cache_manager._normalize_key(f'key_{i}')
            mock_doc.to_dict.return_value = {
                'payload': {'data': f'test{i}'},
                'cached_at': datetime.now() - timedelta(minutes=30)
            }
            mock_docs_batch1.append(mock_doc)
        
        for i in range(500, 600):
            mock_doc = Mock()
            mock_doc.exists = True
            mock_doc.id = cache_manager._normalize_key(f'key_{i}')
            mock_doc.to_dict.return_value = {
                'payload': {'data': f'test{i}'},
                'cached_at': datetime.now() - timedelta(minutes=30)
            }
            mock_docs_batch2.append(mock_doc)
        
        cache_manager.db.get_all.side_effect = [mock_docs_batch1, mock_docs_batch2]
        
        result = cache_manager.get_multi(keys)
        
        assert len(result) == 600
        assert cache_manager.db.get_all.call_count == 2

    def test_get_multi_error_handling(self, cache_manager):
        """Test error handling in get_multi operation."""
        cache_manager.db.get_all.side_effect = Exception("Batch get error")
        
        result = cache_manager.get_multi(['key1', 'key2'])
        
        assert result['key1'] is None
        assert result['key2'] is None
        assert cache_manager.stats['errors'] == 1

    def test_get_stats(self, cache_manager):
        """Test statistics retrieval."""
        # Simulate some cache operations
        cache_manager.stats['hits'] = 10
        cache_manager.stats['misses'] = 5
        cache_manager.stats['expired'] = 2
        cache_manager.stats['errors'] = 1
        
        stats = cache_manager.get_stats()
        
        assert stats['hits'] == 10
        assert stats['misses'] == 5
        assert stats['expired'] == 2
        assert stats['errors'] == 1
        assert stats['total_requests'] == 15
        assert stats['hit_rate'] == 10/15
        assert stats['collection'] == 'test_collection'

    def test_get_stats_no_requests(self, cache_manager):
        """Test statistics with no requests."""
        stats = cache_manager.get_stats()
        
        assert stats['hit_rate'] == 0
        assert stats['total_requests'] == 0

    def test_clear_stats(self, cache_manager):
        """Test clearing statistics."""
        # Set some stats
        cache_manager.stats['hits'] = 10
        cache_manager.stats['misses'] = 5
        
        cache_manager.clear_stats()
        
        assert cache_manager.stats['hits'] == 0
        assert cache_manager.stats['misses'] == 0
        assert cache_manager.stats['expired'] == 0
        assert cache_manager.stats['errors'] == 0

    def test_cleanup_expired(self, cache_manager):
        """Test cleanup of expired entries."""
        # Mock expired documents
        mock_doc1 = Mock()
        mock_doc1.reference = Mock()
        mock_doc2 = Mock()
        mock_doc2.reference = Mock()
        
        cache_manager.collection.where.return_value.limit.return_value.stream.return_value = [mock_doc1, mock_doc2]
        
        mock_batch = Mock()
        cache_manager.db.batch.return_value = mock_batch
        
        result = cache_manager.cleanup_expired(batch_size=10)
        
        assert result == 2
        assert mock_batch.delete.call_count == 2
        mock_batch.commit.assert_called_once()

    def test_cleanup_expired_error_handling(self, cache_manager):
        """Test error handling in cleanup operation."""
        cache_manager.collection.where.side_effect = Exception("Cleanup error")
        
        result = cache_manager.cleanup_expired()
        
        assert result == 0  # Should return 0 on error

    def test_thread_safety(self, cache_manager):
        """Test thread safety of cache operations."""
        # Mock successful operations
        mock_doc = Mock()
        mock_doc.exists = True
        mock_doc.to_dict.return_value = {
            'payload': {'data': 'test'},
            'cached_at': datetime.now() - timedelta(minutes=30)
        }
        cache_manager.collection.document.return_value.get.return_value = mock_doc
        
        results = []
        
        def cache_operation():
            for _ in range(10):
                result = cache_manager.get('test_key')
                results.append(result)
        
        # Run multiple threads
        threads = []
        for _ in range(5):
            thread = threading.Thread(target=cache_operation)
            threads.append(thread)
            thread.start()
        
        for thread in threads:
            thread.join()
        
        # All operations should succeed
        assert len(results) == 50
        assert all(r == {'data': 'test'} for r in results)
        assert cache_manager.stats['hits'] == 50


class TestVenueCacheManager:
    """Test suite for VenueCacheManager."""

    @pytest.fixture
    def venue_cache(self):
        """Create VenueCacheManager with mocked Firestore."""
        with patch('de_onderbuik.utils.cache_manager.firestore.Client'):
            return VenueCacheManager(ttl_days=7)

    def test_init(self, venue_cache):
        """Test VenueCacheManager initialization."""
        assert venue_cache.collection_name == 'cached_venues'
        assert venue_cache.ttl.days == 7

    def test_generate_venue_key_with_city(self, venue_cache):
        """Test venue key generation with city."""
        key = venue_cache.generate_venue_key('Madison Square Garden', 'New York')
        assert key == 'Madison Square Garden_New York'

    def test_generate_venue_key_without_city(self, venue_cache):
        """Test venue key generation without city."""
        key = venue_cache.generate_venue_key('Madison Square Garden')
        assert key == 'Madison Square Garden'

    def test_get_venue(self, venue_cache):
        """Test getting venue data."""
        with patch.object(venue_cache, 'get') as mock_get:
            mock_get.return_value = {'name': 'Test Venue'}
            
            result = venue_cache.get_venue('Test Venue', 'Test City')
            
            mock_get.assert_called_once_with('Test Venue_Test City')
            assert result == {'name': 'Test Venue'}

    def test_set_venue(self, venue_cache):
        """Test setting venue data."""
        venue_data = {
            'name': 'Test Venue',
            'venue_type': 'concert_hall',
            'capacity': 5000
        }
        
        with patch.object(venue_cache, 'set') as mock_set:
            mock_set.return_value = True
            
            result = venue_cache.set_venue('Test Venue', venue_data, 'Test City')
            
            assert result is True
            mock_set.assert_called_once()
            call_args = mock_set.call_args
            assert call_args[0][0] == 'Test Venue_Test City'  # key
            assert call_args[0][1] == venue_data  # payload
            # Check metadata is passed as third positional argument
            assert len(call_args[0]) >= 3
            metadata = call_args[0][2]
            assert metadata['city'] == 'Test City'

    def test_get_venues_by_city(self, venue_cache):
        """Test getting venues by city."""
        # Mock Firestore query
        mock_doc1 = Mock()
        mock_doc1.to_dict.return_value = {
            'payload': {'name': 'Venue 1'},
            'cached_at': datetime.now() - timedelta(minutes=30)
        }
        mock_doc2 = Mock()
        mock_doc2.to_dict.return_value = {
            'payload': {'name': 'Venue 2'},
            'cached_at': datetime.now() - timedelta(minutes=30)
        }
        
        venue_cache.collection.where.return_value.limit.return_value.stream.return_value = [mock_doc1, mock_doc2]
        
        result = venue_cache.get_venues_by_city('Test City')
        
        assert len(result) == 2
        assert result[0] == {'name': 'Venue 1'}
        assert result[1] == {'name': 'Venue 2'}

    def test_get_venues_by_city_error_handling(self, venue_cache):
        """Test error handling in get_venues_by_city."""
        venue_cache.collection.where.side_effect = Exception("Query error")
        
        result = venue_cache.get_venues_by_city('Test City')
        
        assert result == []


class TestArtistCacheManager:
    """Test suite for ArtistCacheManager."""

    @pytest.fixture
    def artist_cache(self):
        """Create ArtistCacheManager with mocked Firestore."""
        with patch('de_onderbuik.utils.cache_manager.firestore.Client'):
            return ArtistCacheManager(ttl_days=30)

    def test_init(self, artist_cache):
        """Test ArtistCacheManager initialization."""
        assert artist_cache.collection_name == 'cached_artists'
        assert artist_cache.ttl.days == 30

    def test_get_artist(self, artist_cache):
        """Test getting artist data."""
        with patch.object(artist_cache, 'get') as mock_get:
            mock_get.return_value = {'name': 'Test Artist'}
            
            result = artist_cache.get_artist('Test Artist')
            
            mock_get.assert_called_once_with('Test Artist')
            assert result == {'name': 'Test Artist'}

    def test_set_artist(self, artist_cache):
        """Test setting artist data."""
        artist_data = {
            'name': 'Test Artist',
            'genres': ['rock', 'pop'],
            'popularity': 85,
            'spotify_id': 'spotify123'
        }
        
        with patch.object(artist_cache, 'set') as mock_set:
            mock_set.return_value = True
            
            result = artist_cache.set_artist('Test Artist', artist_data)
            
            assert result is True
            mock_set.assert_called_once()
            call_args = mock_set.call_args
            assert call_args[0][0] == 'Test Artist'  # key
            assert call_args[0][1] == artist_data  # payload
            # Check metadata is passed as third positional argument
            assert len(call_args[0]) >= 3
            metadata = call_args[0][2]
            assert metadata['genres'] == ['rock', 'pop']

    def test_get_artists_by_genre(self, artist_cache):
        """Test getting artists by genre."""
        # Mock Firestore query
        mock_doc1 = Mock()
        mock_doc1.to_dict.return_value = {
            'payload': {'name': 'Artist 1'},
            'cached_at': datetime.now() - timedelta(minutes=30)
        }
        
        artist_cache.collection.where.return_value.limit.return_value.stream.return_value = [mock_doc1]
        
        result = artist_cache.get_artists_by_genre('rock')
        
        assert len(result) == 1
        assert result[0] == {'name': 'Artist 1'}

    def test_get_artists_by_genre_error_handling(self, artist_cache):
        """Test error handling in get_artists_by_genre."""
        artist_cache.collection.where.side_effect = Exception("Query error")
        
        result = artist_cache.get_artists_by_genre('rock')
        
        assert result == []


class TestPerceptualHashManager:
    """Test suite for PerceptualHashManager."""

    @pytest.fixture
    def phash_manager(self):
        """Create PerceptualHashManager instance."""
        # Mock imagehash to avoid dependency issues
        with patch('de_onderbuik.utils.cache_manager.imagehash') as mock_imagehash, \
             patch('de_onderbuik.utils.cache_manager.Image') as mock_image:
            mock_imagehash.phash.return_value = Mock(__str__=lambda x: 'abc123def456')
            mock_imagehash.hex_to_hash.return_value = Mock(__sub__=lambda x, y: 3)
            return PerceptualHashManager()

    @pytest.fixture
    def sample_image_file(self):
        """Create a temporary image file for testing."""
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as f:
            # Create a minimal valid JPEG header
            f.write(b'\xff\xd8\xff\xe0\x00\x10JFIF\x00\x01\x01\x01\x00H\x00H\x00\x00\xff\xdb')
            f.flush()
            yield f.name
        os.unlink(f.name)

    def test_init(self, phash_manager):
        """Test PerceptualHashManager initialization."""
        assert phash_manager.hash_size == 8
        assert phash_manager.similarity_threshold == 5

    def test_init_custom_params(self):
        """Test initialization with custom parameters."""
        with patch('de_onderbuik.utils.cache_manager.imagehash'), \
             patch('de_onderbuik.utils.cache_manager.Image'):
            manager = PerceptualHashManager(hash_size=16, similarity_threshold=10)
            assert manager.hash_size == 16
            assert manager.similarity_threshold == 10

    def test_generate_phash(self, phash_manager, sample_image_file):
        """Test perceptual hash generation from file."""
        with patch('de_onderbuik.utils.cache_manager.Image.open') as mock_open, \
             patch('de_onderbuik.utils.cache_manager.imagehash.phash') as mock_phash:
            mock_phash.return_value = Mock(__str__=lambda x: 'abc123def456')
            
            result = phash_manager.generate_phash(sample_image_file)
            
            assert result == 'abc123def456'
            mock_open.assert_called_once_with(sample_image_file)

    def test_generate_phash_error_handling(self, phash_manager):
        """Test error handling in phash generation."""
        with patch('de_onderbuik.utils.cache_manager.Image.open') as mock_open:
            mock_open.side_effect = Exception("File not found")
            
            with pytest.raises(Exception):
                phash_manager.generate_phash('nonexistent.jpg')

    def test_generate_phash_from_pil(self, phash_manager):
        """Test perceptual hash generation from PIL Image."""
        with patch('de_onderbuik.utils.cache_manager.imagehash.phash') as mock_phash:
            mock_phash.return_value = Mock(__str__=lambda x: 'def456abc123')
            mock_image = Mock()
            
            result = phash_manager.generate_phash_from_pil(mock_image)
            
            assert result == 'def456abc123'
            mock_phash.assert_called_once_with(mock_image, hash_size=8)

    def test_generate_phash_from_bytes(self, phash_manager):
        """Test perceptual hash generation from bytes."""
        with patch('de_onderbuik.utils.cache_manager.Image.open') as mock_open, \
             patch('de_onderbuik.utils.cache_manager.imagehash.phash') as mock_phash:
            mock_phash.return_value = Mock(__str__=lambda x: 'bytes123hash')
            
            image_bytes = b'fake_image_data'
            result = phash_manager.generate_phash_from_bytes(image_bytes)
            
            assert result == 'bytes123hash'

    def test_are_similar_true(self, phash_manager):
        """Test similarity check returning True."""
        with patch('de_onderbuik.utils.cache_manager.imagehash.hex_to_hash') as mock_hex_to_hash:
            mock_hash1 = Mock()
            mock_hash2 = Mock()
            mock_hash1.__sub__ = Mock(return_value=3)  # Distance 3 <= threshold 5
            mock_hex_to_hash.side_effect = [mock_hash1, mock_hash2]
            
            result = phash_manager.are_similar('hash1', 'hash2')
            
            assert result is True

    def test_are_similar_false(self, phash_manager):
        """Test similarity check returning False."""
        with patch('de_onderbuik.utils.cache_manager.imagehash.hex_to_hash') as mock_hex_to_hash:
            mock_hash1 = Mock()
            mock_hash2 = Mock()
            mock_hash1.__sub__ = Mock(return_value=8)  # Distance 8 > threshold 5
            mock_hex_to_hash.side_effect = [mock_hash1, mock_hash2]
            
            result = phash_manager.are_similar('hash1', 'hash2')
            
            assert result is False

    def test_are_similar_error_handling(self, phash_manager):
        """Test error handling in similarity check."""
        with patch('de_onderbuik.utils.cache_manager.imagehash.hex_to_hash') as mock_hex_to_hash:
            mock_hex_to_hash.side_effect = Exception("Invalid hash")
            
            result = phash_manager.are_similar('invalid1', 'invalid2')
            
            assert result is False

    def test_hamming_distance(self, phash_manager):
        """Test Hamming distance calculation."""
        with patch('de_onderbuik.utils.cache_manager.imagehash.hex_to_hash') as mock_hex_to_hash:
            mock_hash1 = Mock()
            mock_hash2 = Mock()
            mock_hash1.__sub__ = Mock(return_value=7)
            mock_hex_to_hash.side_effect = [mock_hash1, mock_hash2]
            
            result = phash_manager.hamming_distance('hash1', 'hash2')
            
            assert result == 7

    def test_hamming_distance_error_handling(self, phash_manager):
        """Test error handling in Hamming distance calculation."""
        with patch('de_onderbuik.utils.cache_manager.imagehash.hex_to_hash') as mock_hex_to_hash:
            mock_hex_to_hash.side_effect = Exception("Invalid hash")
            
            result = phash_manager.hamming_distance('invalid1', 'invalid2')
            
            assert result == float('inf')

    def test_find_similar_in_batch(self, phash_manager):
        """Test finding similar hashes in batch."""
        with patch('de_onderbuik.utils.cache_manager.imagehash.hex_to_hash') as mock_hex_to_hash:
            # Mock target hash
            mock_target = Mock()
            
            # Mock batch hashes with different distances
            mock_hash1 = Mock()
            mock_hash2 = Mock()
            mock_hash3 = Mock()
            
            mock_target.__sub__ = Mock(side_effect=[2, 8, 4])  # Distances: 2, 8, 4
            
            mock_hex_to_hash.side_effect = [
                mock_target,  # Target hash
                mock_hash1,   # Distance 2 (similar)
                mock_hash2,   # Distance 8 (not similar)
                mock_hash3    # Distance 4 (similar)
            ]
            
            phash_list = ['hash1', 'hash2', 'hash3']
            result = phash_manager.find_similar_in_batch('target', phash_list)
            
            # Should return similar hashes sorted by distance
            assert len(result) == 2
            assert result[0] == ('hash1', 2)
            assert result[1] == ('hash3', 4)

    def test_find_similar_in_batch_error_handling(self, phash_manager):
        """Test error handling in batch similarity search."""
        with patch('de_onderbuik.utils.cache_manager.imagehash.hex_to_hash') as mock_hex_to_hash:
            mock_hex_to_hash.side_effect = Exception("Invalid target hash")
            
            result = phash_manager.find_similar_in_batch('invalid', ['hash1', 'hash2'])
            
            assert result == []


class TestImageDeduplicationCache:
    """Test suite for ImageDeduplicationCache."""

    @pytest.fixture
    def dedup_cache(self):
        """Create ImageDeduplicationCache with mocked dependencies."""
        with patch('de_onderbuik.utils.cache_manager.firestore.Client'), \
             patch('de_onderbuik.utils.cache_manager.imagehash'), \
             patch('de_onderbuik.utils.cache_manager.Image'):
            return ImageDeduplicationCache(ttl_days=90)

    def test_init(self, dedup_cache):
        """Test ImageDeduplicationCache initialization."""
        assert dedup_cache.collection_name == 'image_deduplication'
        assert dedup_cache.ttl.days == 90
        assert dedup_cache.phash_manager is not None

    def test_check_duplicate_exact_match(self, dedup_cache):
        """Test duplicate check with exact match."""
        with patch.object(dedup_cache.phash_manager, 'generate_phash') as mock_gen, \
             patch.object(dedup_cache, 'get') as mock_get:
            mock_gen.return_value = 'abc123'
            mock_get.return_value = {'processed_data': 'test'}
            
            result = dedup_cache.check_duplicate('test_image.jpg')
            
            assert result['is_duplicate'] is True
            assert result['match_type'] == 'exact'
            assert result['phash'] == 'abc123'
            assert result['similarity_score'] == 1.0

    def test_check_duplicate_no_match(self, dedup_cache):
        """Test duplicate check with no match."""
        with patch.object(dedup_cache.phash_manager, 'generate_phash') as mock_gen, \
             patch.object(dedup_cache, 'get') as mock_get:
            mock_gen.return_value = 'abc123'
            mock_get.return_value = None
            
            result = dedup_cache.check_duplicate('test_image.jpg')
            
            assert result is None

    def test_check_duplicate_error_handling(self, dedup_cache):
        """Test error handling in duplicate check."""
        with patch.object(dedup_cache.phash_manager, 'generate_phash') as mock_gen:
            mock_gen.side_effect = Exception("Hash generation error")
            
            result = dedup_cache.check_duplicate('test_image.jpg')
            
            assert result is None

    def test_check_duplicate_by_phash(self, dedup_cache):
        """Test duplicate check by existing phash."""
        with patch.object(dedup_cache, 'get') as mock_get:
            mock_get.return_value = {'processed_data': 'test'}
            
            result = dedup_cache.check_duplicate_by_phash('abc123')
            
            assert result['is_duplicate'] is True
            assert result['phash'] == 'abc123'

    def test_register_image(self, dedup_cache):
        """Test registering processed image."""
        with patch.object(dedup_cache.phash_manager, 'generate_phash') as mock_gen, \
             patch.object(dedup_cache, 'set') as mock_set:
            mock_gen.return_value = 'abc123'
            mock_set.return_value = True
            
            processing_result = {
                'events': ['event1', 'event2'],
                'file_size': 1024,
                'dimensions': (800, 600),
                'format': 'JPEG'
            }
            
            result = dedup_cache.register_image('test_image.jpg', processing_result)
            
            assert result == 'abc123'
            mock_set.assert_called_once()

    def test_register_image_by_phash(self, dedup_cache):
        """Test registering image by existing phash."""
        with patch.object(dedup_cache, 'set') as mock_set:
            mock_set.return_value = True
            
            processing_result = {'events': ['event1']}
            metadata = {'source': 'api'}
            
            result = dedup_cache.register_image_by_phash('abc123', processing_result, metadata)
            
            assert result is True
            mock_set.assert_called_once()

    def test_get_similar_images(self, dedup_cache):
        """Test getting similar images."""
        with patch.object(dedup_cache, 'get') as mock_get:
            mock_get.return_value = {'processed_data': 'test'}
            
            result = dedup_cache.get_similar_images('abc123')
            
            assert len(result) == 1
            assert result[0] == {'processed_data': 'test'}


class TestCostAwareCacheManager:
    """Test suite for CostAwareCacheManager."""

    @pytest.fixture
    def cost_cache(self):
        """Create CostAwareCacheManager with mocked Firestore."""
        with patch('de_onderbuik.utils.cache_manager.firestore.Client'):
            return CostAwareCacheManager('cost_test', ttl_days=30)

    def test_init(self, cost_cache):
        """Test CostAwareCacheManager initialization."""
        assert cost_cache.collection_name == 'cost_test'
        assert cost_cache.cost_stats['total_savings'] == 0.0
        assert cost_cache.cost_stats['api_calls_avoided'] == 0

    def test_get_with_cost_tracking_hit(self, cost_cache):
        """Test cost tracking on cache hit."""
        with patch.object(cost_cache, 'get') as mock_get:
            mock_get.return_value = {'data': 'test'}
            
            result = cost_cache.get_with_cost_tracking('test_key', 'tavily_search')
            
            assert result == {'data': 'test'}
            assert cost_cache.cost_stats['total_savings'] == 0.001
            assert cost_cache.cost_stats['api_calls_avoided'] == 1
            assert cost_cache.cost_stats['cost_by_api']['tavily_search'] == 0.001

    def test_get_with_cost_tracking_miss(self, cost_cache):
        """Test cost tracking on cache miss."""
        with patch.object(cost_cache, 'get') as mock_get:
            mock_get.return_value = None
            
            result = cost_cache.get_with_cost_tracking('test_key', 'tavily_search')
            
            assert result is None
            assert cost_cache.cost_stats['total_savings'] == 0.0
            assert cost_cache.cost_stats['api_calls_avoided'] == 0

    def test_get_with_cost_tracking_unknown_api(self, cost_cache):
        """Test cost tracking with unknown API type."""
        with patch.object(cost_cache, 'get') as mock_get:
            mock_get.return_value = {'data': 'test'}
            
            result = cost_cache.get_with_cost_tracking('test_key', 'unknown_api')
            
            assert result == {'data': 'test'}
            assert cost_cache.cost_stats['total_savings'] == 0.0  # No cost tracking for unknown API

    def test_calculate_savings(self, cost_cache):
        """Test cost savings calculation."""
        cost_cache.cost_stats['total_savings'] = 0.123
        
        result = cost_cache.calculate_savings()
        
        assert result == 0.123

    def test_get_cost_stats(self, cost_cache):
        """Test getting cost statistics."""
        # Set up some cost data
        cost_cache.cost_stats['total_savings'] = 0.05
        cost_cache.cost_stats['api_calls_avoided'] = 10
        cost_cache.stats['hits'] = 10
        cost_cache.stats['misses'] = 5
        
        stats = cost_cache.get_cost_stats()
        
        assert 'cache_performance' in stats
        assert 'cost_savings' in stats
        assert stats['avg_cost_per_hit'] == 0.005
        assert stats['estimated_monthly_savings'] == 1.5

    def test_reset_cost_stats(self, cost_cache):
        """Test resetting cost statistics."""
        # Set some cost data
        cost_cache.cost_stats['total_savings'] = 0.123
        cost_cache.cost_stats['api_calls_avoided'] = 10
        
        cost_cache.reset_cost_stats()
        
        assert cost_cache.cost_stats['total_savings'] == 0.0
        assert cost_cache.cost_stats['api_calls_avoided'] == 0


class TestFactoryFunctions:
    """Test suite for factory functions."""

    def test_create_venue_cache(self):
        """Test venue cache factory function."""
        with patch('de_onderbuik.utils.cache_manager.firestore.Client'):
            cache = create_venue_cache(ttl_days=14, project_id='test-project')
            assert isinstance(cache, VenueCacheManager)
            assert cache.ttl.days == 14

    def test_create_artist_cache(self):
        """Test artist cache factory function."""
        with patch('de_onderbuik.utils.cache_manager.firestore.Client'):
            cache = create_artist_cache(ttl_days=60)
            assert isinstance(cache, ArtistCacheManager)
            assert cache.ttl.days == 60

    def test_create_image_dedup_cache(self):
        """Test image deduplication cache factory function."""
        with patch('de_onderbuik.utils.cache_manager.firestore.Client'), \
             patch('de_onderbuik.utils.cache_manager.imagehash'), \
             patch('de_onderbuik.utils.cache_manager.Image'):
            cache = create_image_dedup_cache(ttl_days=120)
            assert isinstance(cache, ImageDeduplicationCache)
            assert cache.ttl.days == 120

    def test_create_cost_aware_cache(self):
        """Test cost-aware cache factory function."""
        with patch('de_onderbuik.utils.cache_manager.firestore.Client'):
            cache = create_cost_aware_cache('test_collection', ttl_days=45)
            assert isinstance(cache, CostAwareCacheManager)
            assert cache.collection_name == 'test_collection'
            assert cache.ttl.days == 45


class TestPerformanceCharacteristics:
    """Test suite for performance characteristics."""

    @pytest.fixture
    def cache_manager(self):
        """Create cache manager for performance testing."""
        with patch('de_onderbuik.utils.cache_manager.firestore.Client'):
            return CacheManager('perf_test', ttl_days=1)

    def test_key_normalization_performance(self, cache_manager):
        """Test key normalization performance."""
        import time
        
        keys = [f"test_key_{i}_with_unicode_café_münchen" for i in range(1000)]
        
        start_time = time.time()
        normalized_keys = [cache_manager._normalize_key(key) for key in keys]
        end_time = time.time()
        
        # Should normalize 1000 keys in reasonable time (< 1 second)
        assert end_time - start_time < 1.0
        assert len(normalized_keys) == 1000
        assert all(isinstance(key, str) for key in normalized_keys)

    def test_compression_performance(self, cache_manager):
        """Test payload compression performance."""
        import time
        
        # Large payload
        large_payload = {'data': 'x' * 10000, 'items': [{'id': i} for i in range(1000)]}
        
        start_time = time.time()
        compressed = cache_manager._compress_payload(large_payload)
        decompressed = cache_manager._decompress_payload(compressed)
        end_time = time.time()
        
        # Should compress/decompress in reasonable time
        assert end_time - start_time < 0.5
        assert decompressed == large_payload

    def test_stats_thread_safety_performance(self, cache_manager):
        """Test statistics thread safety under load."""
        import time
        
        def update_stats():
            for _ in range(100):
                with cache_manager._stats_lock:
                    cache_manager.stats['hits'] += 1
        
        start_time = time.time()
        
        # Run multiple threads updating stats
        threads = []
        for _ in range(10):
            thread = threading.Thread(target=update_stats)
            threads.append(thread)
            thread.start()
        
        for thread in threads:
            thread.join()
        
        end_time = time.time()
        
        # Should complete in reasonable time
        assert end_time - start_time < 2.0
        assert cache_manager.stats['hits'] == 1000  # 10 threads * 100 updates


if __name__ == '__main__':
    pytest.main([__file__, '-v', '--cov=de_onderbuik.utils.cache_manager', '--cov-report=term-missing'])
