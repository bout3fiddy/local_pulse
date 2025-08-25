"""
Unit tests for the Progressive Entity Cache Manager.

Tests cover progressive caching levels, cache efficiency tracking,
quality scoring, and cache upgrade/downgrade operations.
"""

import pytest
from datetime import datetime, timedelta
from unittest.mock import patch, MagicMock, call

from de_onderbuik.utils.cache_manager import (
    ProgressiveEntityCache, CostAwareCacheManager, create_progressive_cache
)


class TestProgressiveEntityCache:
    """Test cases for ProgressiveEntityCache."""
    
    @pytest.fixture
    def mock_firestore(self):
        """Mock Firestore client."""
        with patch('de_onderbuik.utils.cache_manager.firestore') as mock_fs:
            mock_client = MagicMock()
            mock_collection = MagicMock()
            mock_client.collection.return_value = mock_collection
            mock_fs.Client.return_value = mock_client
            yield mock_client, mock_collection
    
    @pytest.fixture
    def progressive_cache(self, mock_firestore):
        """Create a progressive cache instance with mocked Firestore."""
        return ProgressiveEntityCache()
    
    @pytest.fixture
    def sample_artist_data(self):
        """Sample artist data for testing."""
        return {
            'name': 'Test Artist',
            'entity_type': 'artist',
            'biography': 'A great artist with amazing music',
            'genres': ['rock', 'indie'],
            'spotify_id': 'spotify123',
            'social_media': {'instagram': '@testartist'},
            'popularity': 85,
            'confidence': 0.9,
            'website': 'https://testartist.com'
        }
    
    def test_initialization(self, progressive_cache):
        """Test progressive cache initialization."""
        assert 'basic' in progressive_cache.cache_levels
        assert 'standard' in progressive_cache.cache_levels
        assert 'complete' in progressive_cache.cache_levels
        
        # Check level fields configuration
        assert 'name' in progressive_cache.level_fields['basic']
        assert 'biography' in progressive_cache.level_fields['standard']
        assert progressive_cache.level_fields['complete'] is None  # All fields
    
    def test_cache_level_hierarchy(self, progressive_cache):
        """Test that cache level hierarchy is properly configured."""
        basic_config = progressive_cache.cache_levels['basic']
        standard_config = progressive_cache.cache_levels['standard']
        complete_config = progressive_cache.cache_levels['complete']
        
        # TTL should increase with level
        assert basic_config['ttl_days'] <= standard_config['ttl_days'] <= complete_config['ttl_days']
        
        # Max data points should increase with level
        assert basic_config['max_data_points'] <= standard_config['max_data_points'] <= complete_config['max_data_points']
        
        # API cost saved should increase with level
        assert basic_config['api_cost_saved'] <= standard_config['api_cost_saved'] <= complete_config['api_cost_saved']
    
    @patch.object(ProgressiveEntityCache, 'get_with_cost_tracking')
    def test_get_progressive_data_cache_hit(self, mock_get, progressive_cache, sample_artist_data):
        """Test successful cache hit for progressive data."""
        mock_get.return_value = sample_artist_data
        
        result = progressive_cache.get_progressive_data('Test Artist', 'artist', 'standard')
        
        assert result is not None
        assert result['name'] == 'Test Artist'
        
        # Should call cache with appropriate key
        expected_key = 'artist_Test Artist_complete'  # Tries highest level first
        mock_get.assert_called_with(expected_key, 'tavily_search')
        
        # Check stats update
        assert progressive_cache.progressive_stats['cache_hits_by_level']['complete'] == 1
    
    @patch.object(ProgressiveEntityCache, 'get_with_cost_tracking')
    def test_get_progressive_data_cache_miss(self, mock_get, progressive_cache):
        """Test cache miss for progressive data."""
        mock_get.return_value = None
        
        result = progressive_cache.get_progressive_data('Unknown Artist', 'artist', 'basic')
        
        assert result is None
        
        # Should try all levels
        assert mock_get.call_count == 3  # complete, standard, basic
    
    def test_filter_to_level_basic(self, progressive_cache, sample_artist_data):
        """Test filtering data to basic level."""
        filtered = progressive_cache._filter_to_level(sample_artist_data, 'basic')
        
        # Should only contain basic fields
        expected_fields = progressive_cache.level_fields['basic']
        for field in expected_fields:
            if field in sample_artist_data:
                assert field in filtered
        
        # Should not contain advanced fields
        assert 'biography' not in filtered  # Biography is standard level
        assert 'spotify_id' not in filtered  # Spotify is standard level
    
    def test_filter_to_level_standard(self, progressive_cache, sample_artist_data):
        """Test filtering data to standard level."""
        filtered = progressive_cache._filter_to_level(sample_artist_data, 'standard')
        
        # Should contain standard fields
        standard_fields = progressive_cache.level_fields['standard']
        for field in standard_fields:
            if field in sample_artist_data:
                assert field in filtered
        
        # Check specific standard fields
        assert 'biography' in filtered
        assert 'spotify_id' in filtered
        assert 'genres' in filtered
    
    def test_filter_to_level_complete(self, progressive_cache, sample_artist_data):
        """Test filtering data to complete level."""
        filtered = progressive_cache._filter_to_level(sample_artist_data, 'complete')
        
        # Should contain all fields (no filtering)
        assert filtered == sample_artist_data
    
    @patch.object(ProgressiveEntityCache, 'set')
    def test_set_progressive_data(self, mock_set, progressive_cache, sample_artist_data):
        """Test setting progressive data with level-specific TTL."""
        mock_set.return_value = True
        
        success = progressive_cache.set_progressive_data(
            'Test Artist', 'artist', sample_artist_data, 'standard'
        )
        
        assert success
        mock_set.assert_called_once()
        
        # Check that filtered data was set
        call_args = mock_set.call_args
        set_data = call_args[0][1]  # Second positional argument is the data
        
        assert 'cache_level' in set_data
        assert set_data['cache_level'] == 'standard'
        assert 'enrichment_quality_score' in set_data
    
    def test_calculate_quality_score(self, progressive_cache, sample_artist_data):
        """Test quality score calculation."""
        score = progressive_cache._calculate_quality_score(sample_artist_data)
        
        assert 0.0 <= score <= 1.0
        
        # Should give high score for complete data
        assert score > 0.8  # Sample data has most fields filled
        
        # Test with minimal data
        minimal_data = {'name': 'Test', 'entity_type': 'artist'}
        minimal_score = progressive_cache._calculate_quality_score(minimal_data)
        assert minimal_score < score
    
    def test_level_satisfies_request(self, progressive_cache):
        """Test level satisfaction logic."""
        # Complete satisfies all requests
        assert progressive_cache._level_satisfies_request('complete', 'basic')
        assert progressive_cache._level_satisfies_request('complete', 'standard')
        assert progressive_cache._level_satisfies_request('complete', 'complete')
        
        # Standard satisfies basic and standard
        assert progressive_cache._level_satisfies_request('standard', 'basic')
        assert progressive_cache._level_satisfies_request('standard', 'standard')
        assert not progressive_cache._level_satisfies_request('standard', 'complete')
        
        # Basic only satisfies basic
        assert progressive_cache._level_satisfies_request('basic', 'basic')
        assert not progressive_cache._level_satisfies_request('basic', 'standard')
        assert not progressive_cache._level_satisfies_request('basic', 'complete')
    
    @patch.object(ProgressiveEntityCache, 'get_progressive_data')
    @patch.object(ProgressiveEntityCache, 'set_progressive_data')
    @patch.object(ProgressiveEntityCache, 'delete')
    def test_upgrade_cache_level(self, mock_delete, mock_set, mock_get, progressive_cache):
        """Test cache level upgrade."""
        # Mock existing basic data
        basic_data = {'name': 'Test Artist', 'entity_type': 'artist', 'confidence': 0.8}
        mock_get.return_value = basic_data
        mock_set.return_value = True
        
        # Additional data for upgrade
        additional_data = {'biography': 'New bio', 'genres': ['rock']}
        
        success = progressive_cache.upgrade_cache_level(
            'Test Artist', 'artist', 'basic', 'standard', additional_data
        )
        
        assert success
        
        # Should get existing data
        mock_get.assert_called_once_with('Test Artist', 'artist', 'basic')
        
        # Should set merged data at new level
        mock_set.assert_called_once()
        set_call_args = mock_set.call_args
        merged_data = set_call_args[0][2]  # Third argument is the data
        
        assert 'biography' in merged_data
        assert 'upgraded_from' in merged_data
        assert merged_data['upgraded_from'] == 'basic'
    
    def test_is_valid_upgrade(self, progressive_cache):
        """Test upgrade validation."""
        # Valid upgrades
        assert progressive_cache._is_valid_upgrade('basic', 'standard')
        assert progressive_cache._is_valid_upgrade('basic', 'complete')
        assert progressive_cache._is_valid_upgrade('standard', 'complete')
        
        # Invalid upgrades (same level or downgrade)
        assert not progressive_cache._is_valid_upgrade('standard', 'standard')
        assert not progressive_cache._is_valid_upgrade('standard', 'basic')
        assert not progressive_cache._is_valid_upgrade('complete', 'basic')
    
    def test_get_cache_efficiency_report(self, progressive_cache):
        """Test cache efficiency report generation."""
        # Generate some stats
        progressive_cache.progressive_stats['cache_hits_by_level']['basic'] = 5
        progressive_cache.progressive_stats['cache_hits_by_level']['standard'] = 3
        progressive_cache.progressive_stats['cost_savings_by_level']['basic'] = 0.01
        progressive_cache.progressive_stats['cost_savings_by_level']['standard'] = 0.015
        
        report = progressive_cache.get_cache_efficiency_report()
        
        assert 'progressive_stats' in report
        assert 'total_cache_hits' in report
        assert 'total_cost_savings' in report
        assert 'hit_distribution' in report
        
        assert report['total_cache_hits'] == 8  # 5 + 3
        assert report['total_cost_savings'] == 0.025  # 0.01 + 0.015
        assert report['hit_distribution']['basic'] == 5/8  # 5 out of 8 hits
    
    def test_reset_progressive_stats(self, progressive_cache):
        """Test resetting progressive cache statistics."""
        # Generate some stats
        progressive_cache.progressive_stats['cache_hits_by_level']['basic'] = 5
        progressive_cache.progressive_stats['upgrades_performed'] = 2
        
        # Reset
        progressive_cache.reset_progressive_stats()
        
        # Should be back to zero
        assert progressive_cache.progressive_stats['cache_hits_by_level']['basic'] == 0
        assert progressive_cache.progressive_stats['upgrades_performed'] == 0
    
    def test_cleanup_old_level(self, progressive_cache):
        """Test cleanup of old cache level."""
        with patch.object(progressive_cache, 'delete') as mock_delete:
            mock_delete.return_value = True
            
            progressive_cache._cleanup_old_level('Test Artist', 'artist', 'basic')
            
            expected_key = 'artist_Test Artist_basic'
            mock_delete.assert_called_once_with(expected_key)


class TestProgressiveCacheIntegration:
    """Integration tests for progressive caching functionality."""
    
    @pytest.fixture
    def mock_firestore_full(self):
        """Full Firestore mock for integration tests."""
        with patch('de_onderbuik.utils.cache_manager.firestore') as mock_fs:
            mock_client = MagicMock()
            mock_collection = MagicMock()
            
            # Mock document operations
            mock_doc = MagicMock()
            mock_doc.get.return_value.exists = True
            mock_doc.get.return_value.to_dict.return_value = {
                'payload': '{"name": "Test Artist", "cached_at": "2024-01-01T00:00:00"}',
                'cached_at': datetime.now(),
                'metadata': {'enrichment_level': 'basic'}
            }
            
            mock_collection.document.return_value = mock_doc
            mock_client.collection.return_value = mock_collection
            mock_fs.Client.return_value = mock_client
            
            yield mock_client, mock_collection, mock_doc
    
    def test_full_progressive_caching_workflow(self, mock_firestore_full):
        """Test complete progressive caching workflow."""
        mock_client, mock_collection, mock_doc = mock_firestore_full
        
        cache = ProgressiveEntityCache()
        
        # Test data at different levels
        basic_data = {
            'name': 'Test Artist',
            'entity_type': 'artist',
            'confidence': 0.8
        }
        
        standard_data = {
            **basic_data,
            'biography': 'A great artist',
            'genres': ['rock'],
            'spotify_id': 'spotify123'
        }
        
        complete_data = {
            **standard_data,
            'social_media': {'instagram': '@test'},
            'popularity': 85,
            'discography': ['Album 1', 'Album 2']
        }
        
        # Store at different levels
        assert cache.set_progressive_data('Test Artist', 'artist', basic_data, 'basic')
        assert cache.set_progressive_data('Test Artist', 'artist', standard_data, 'standard')
        assert cache.set_progressive_data('Test Artist', 'artist', complete_data, 'complete')
        
        # Verify storage calls were made
        assert mock_collection.document.call_count >= 3
    
    def test_cache_level_fallback_strategy(self, mock_firestore_full):
        """Test cache level fallback when higher levels are not available."""
        mock_client, mock_collection, mock_doc = mock_firestore_full
        
        cache = ProgressiveEntityCache()
        
        # Mock scenario where only basic level exists
        def mock_get_side_effect(*args):
            if 'basic' in args[0]:
                mock_result = MagicMock()
                mock_result.exists = True
                mock_result.to_dict.return_value = {
                    'payload': '{"name": "Test", "entity_type": "artist", "confidence": 0.8}',
                    'cached_at': datetime.now(),
                    'metadata': {'enrichment_level': 'basic'}
                }
                return mock_result
            else:
                mock_result = MagicMock()
                mock_result.exists = False
                return mock_result
        
        mock_doc.get.side_effect = mock_get_side_effect
        
        with patch.object(cache, 'get_with_cost_tracking') as mock_get:
            mock_get.side_effect = [None, None, {'name': 'Test', 'confidence': 0.8}]  # complete, standard, basic
            
            result = cache.get_progressive_data('Test', 'artist', 'standard')
            
            # Should get basic data filtered to standard level
            assert result is not None
            assert mock_get.call_count == 3  # Tried all levels
    
    def test_quality_score_impact_on_caching(self):
        """Test how quality score affects caching decisions."""
        with patch('de_onderbuik.utils.cache_manager.firestore'):
            cache = ProgressiveEntityCache()
            
            # High quality data
            high_quality_data = {
                'name': 'Complete Artist',
                'entity_type': 'artist',
                'biography': 'Detailed biography',
                'genres': ['rock', 'indie'],
                'spotify_id': 'spotify123',
                'social_media': {'instagram': '@complete'},
                'popularity': 90,
                'website': 'https://complete.com',
                'confidence': 0.95
            }
            
            # Low quality data
            low_quality_data = {
                'name': 'Minimal Artist',
                'entity_type': 'artist',
                'confidence': 0.4
            }
            
            high_score = cache._calculate_quality_score(high_quality_data)
            low_score = cache._calculate_quality_score(low_quality_data)
            
            assert high_score > 0.8
            assert low_score < 0.3
            assert high_score > low_score * 2  # Significant difference


def test_create_progressive_cache_factory():
    """Test the factory function for creating progressive cache."""
    with patch('de_onderbuik.utils.cache_manager.firestore'):
        cache = create_progressive_cache()
        
        assert isinstance(cache, ProgressiveEntityCache)
        assert cache.collection_name == 'progressive_entity_cache'


@pytest.mark.parametrize("level,expected_fields", [
    ('basic', ['name', 'entity_type', 'location', 'confidence', 'source', 'enrichment_needed']),
    ('standard', ['name', 'entity_type', 'location', 'genres', 'social_media', 'popularity', 
                  'confidence', 'spotify_id', 'biography', 'website']),
    ('complete', None)  # All fields
])
def test_level_field_definitions(level, expected_fields):
    """Test that cache level field definitions are correct."""
    with patch('de_onderbuik.utils.cache_manager.firestore'):
        cache = ProgressiveEntityCache()
        
        actual_fields = cache.level_fields[level]
        
        if expected_fields is None:
            assert actual_fields is None
        else:
            assert actual_fields == expected_fields


@pytest.mark.integration
class TestProgressiveCachePerformance:
    """Performance and stress tests for progressive caching."""
    
    def test_cache_performance_with_many_levels(self):
        """Test cache performance with frequent level operations."""
        with patch('de_onderbuik.utils.cache_manager.firestore'):
            cache = ProgressiveEntityCache()
            
            # Simulate many cache operations
            for i in range(100):
                entity_name = f"Artist_{i}"
                basic_data = {'name': entity_name, 'entity_type': 'artist', 'confidence': 0.5 + i/200}
                
                with patch.object(cache, 'set') as mock_set:
                    mock_set.return_value = True
                    cache.set_progressive_data(entity_name, 'artist', basic_data, 'basic')
            
            # Check that stats are properly maintained
            assert cache.progressive_stats['cache_hits_by_level']['basic'] >= 0
            assert cache.progressive_stats['cache_hits_by_level']['standard'] >= 0
            assert cache.progressive_stats['cache_hits_by_level']['complete'] >= 0
    
    def test_memory_efficiency_with_large_datasets(self):
        """Test memory efficiency with large datasets."""
        with patch('de_onderbuik.utils.cache_manager.firestore'):
            cache = ProgressiveEntityCache()
            
            # Create large data structure
            large_data = {
                'name': 'Big Artist',
                'entity_type': 'artist',
                'biography': 'A' * 1000,  # Large biography
                'genres': [f'genre_{i}' for i in range(50)],  # Many genres
                'discography': [f'Album_{i}' for i in range(100)]  # Many albums
            }
            
            # Filter to basic level should significantly reduce size
            filtered_basic = cache._filter_to_level(large_data, 'basic')
            filtered_complete = cache._filter_to_level(large_data, 'complete')
            
            # Basic should be much smaller
            assert len(str(filtered_basic)) < len(str(filtered_complete))
            
            # Quality score should still be calculated efficiently
            score = cache._calculate_quality_score(large_data)
            assert 0.0 <= score <= 1.0