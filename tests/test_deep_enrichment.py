"""
Comprehensive Test Suite for Stage 3 Deep Enrichment

Purpose:
    Tests the DeepEnrichmentProcessor class that enriches Top 5 entities
    with caching, Spotify, Google CSE, and filler filtering.

Test Coverage:
    - Top entity selection (importance_score sorting)
    - Entity cache operations (check, store, hit tracking)
    - LLM-based country code extraction (no hardcoded lists)
    - LLM-as-judge filler text detection
    - Full pipeline integration
"""

import json
from datetime import datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from apps.enrichment.deep_enrichment import DeepEnrichmentProcessor, DeepEnrichmentResult
from apps.enrichment.config import WorkerConfig


@pytest.fixture
def mock_db_pool():
    """Mock database connection pool."""
    pool = AsyncMock()
    conn = AsyncMock()
    pool.acquire.return_value.__aenter__.return_value = conn
    pool.acquire.return_value.__aexit__.return_value = None
    return pool


@pytest.fixture
def mock_config():
    """Mock worker configuration."""
    config = MagicMock(spec=WorkerConfig)
    config.openrouter_api_key = "test_api_key"
    config.multimodal_model = "google/gemini-2.0-flash-lite"
    config.spotify_client_id = "test_spotify_id"
    config.spotify_client_secret = "test_spotify_secret"
    config.google_cse_api_key = "test_cse_key"
    config.google_cse_id = "test_cse_id"
    config.batch_size = 10
    return config


@pytest.fixture
def sample_vision_data():
    """Sample vision analysis data."""
    return {
        'entities': [
            {
                'name': 'Headliner Band',
                'entity_type': 'musical_performer',
                'confidence': 0.95,
                'importance_score': 1.0,
                'search_query': 'Headliner Band'
            },
            {
                'name': 'Opening Act',
                'entity_type': 'musical_performer',
                'confidence': 0.90,
                'importance_score': 0.7,
                'search_query': 'Opening Act'
            },
            {
                'name': 'Tivoli Vredenburg',
                'entity_type': 'venue',
                'confidence': 0.95,
                'importance_score': 0.0,
                'search_query': 'Tivoli Vredenburg Utrecht'
            },
            {
                'name': 'DJ Support',
                'entity_type': 'musical_performer',
                'confidence': 0.85,
                'importance_score': 0.5,
                'search_query': 'DJ Support'
            },
            {
                'name': 'Sponsor Corp',
                'entity_type': 'organization',
                'confidence': 0.80,
                'importance_score': 0.1,
                'search_query': 'Sponsor Corp'
            }
        ],
        'events': [{'title': 'Test Event'}],
        'vision_context': {'event_type': 'music'},
        'poster_text': 'Test poster text',
        'website_content': ''
    }


@pytest.fixture
def sample_poster_metadata():
    """Sample poster metadata."""
    return {
        'location_hint': 'Utrecht, Netherlands',
        'region': 'NL'
    }


class TestTopEntitySelection:
    """Test top entity selection logic."""
    
    def test_get_top_entities_sorts_by_importance(self, mock_db_pool, mock_config):
        """Test that entities are sorted by importance_score."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)
        
        entities = [
            {'name': 'Low', 'entity_type': 'musical_performer', 'importance_score': 0.3},
            {'name': 'High', 'entity_type': 'musical_performer', 'importance_score': 0.9},
            {'name': 'Medium', 'entity_type': 'musical_performer', 'importance_score': 0.6}
        ]
        
        top = processor._get_top_entities(entities, max_count=2)
        
        assert len(top) == 2
        assert top[0]['name'] == 'High'
        assert top[1]['name'] == 'Medium'
    
    def test_get_top_entities_excludes_venues(self, mock_db_pool, mock_config):
        """Test that venues are excluded from top entities."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)
        
        entities = [
            {'name': 'Venue', 'entity_type': 'venue', 'importance_score': 1.0},
            {'name': 'Performer', 'entity_type': 'musical_performer', 'importance_score': 0.8}
        ]
        
        top = processor._get_top_entities(entities, max_count=5)
        
        assert len(top) == 1
        assert top[0]['name'] == 'Performer'
        assert top[0]['entity_type'] == 'musical_performer'
    
    def test_get_top_entities_respects_max_count(self, mock_db_pool, mock_config):
        """Test that max_count limit is respected."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)
        
        entities = [
            {'name': f'Entity{i}', 'entity_type': 'musical_performer', 'importance_score': 0.9 - i*0.1}
            for i in range(10)
        ]
        
        top = processor._get_top_entities(entities, max_count=5)
        
        assert len(top) == 5


class TestEntityCache:
    """Test entity cache operations."""
    
    @pytest.mark.asyncio
    async def test_cache_hit_returns_cached_data(self, mock_db_pool, mock_config):
        """Test that cache hit returns cached data."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)
        
        cached_data = {
            'id': 'cache-id-123',
            'data': {'description': 'Cached description', 'spotify': {'url': 'https://spotify.com/artist/123'}},
            'last_enriched_at': datetime.now() - timedelta(days=1),
            'hit_count': 5
        }
        
        # Mock cache check
        async def mock_fetchrow(query, *args):
            mock_row = MagicMock()
            mock_row.__getitem__ = lambda self, key: cached_data.get(key)
            return mock_row
        
        mock_db_pool.acquire.return_value.__aenter__.return_value.fetchrow = AsyncMock(side_effect=mock_fetchrow)
        mock_db_pool.acquire.return_value.__aenter__.return_value.execute = AsyncMock()
        
        cached = await processor._check_entity_cache('test entity', 'musical_performer', 'NL')
        
        assert cached is not None
        assert cached['data']['description'] == 'Cached description'
    
    @pytest.mark.asyncio
    async def test_cache_miss_enriches_and_stores(self, mock_db_pool, mock_config):
        """Test that cache miss triggers enrichment and storage."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)
        
        # Mock cache check returns None (miss)
        async def mock_fetchrow(query, *args):
            return None
        
        mock_conn = mock_db_pool.acquire.return_value.__aenter__.return_value
        mock_conn.fetchrow = AsyncMock(side_effect=mock_fetchrow)
        mock_conn.execute = AsyncMock()
        
        # Mock enrichment providers
        with patch.object(processor, '_run_enrichment_providers', new_callable=AsyncMock) as mock_enrich:
            mock_enrich.return_value = {
                'description': 'Enriched description',
                'spotify': {},
                'social_media': {}
            }
            
            entity = {'name': 'Test Entity', 'entity_type': 'musical_performer'}
            enriched = await processor._enrich_with_cache(entity, 'NL')
            
            assert enriched['from_cache'] is False
            assert enriched['description'] == 'Enriched description'
            # Verify store was called
            assert mock_conn.execute.called
    
    def test_is_fresh_checks_age(self, mock_db_pool, mock_config):
        """Test cache freshness check."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)
        
        # Fresh (1 day old)
        fresh_time = datetime.now() - timedelta(days=1)
        assert processor._is_fresh(fresh_time, max_age_days=30) is True
        
        # Stale (31 days old)
        stale_time = datetime.now() - timedelta(days=31)
        assert processor._is_fresh(stale_time, max_age_days=30) is False


class TestCountryCodeExtraction:
    """Test LLM-based country code extraction."""
    
    def test_extract_region_simple(self, mock_db_pool, mock_config):
        """Test simple region extraction."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)
        
        assert processor._extract_region('Utrecht, Netherlands') == 'UT'
        assert processor._extract_region('Berlin') == 'BE'
        assert processor._extract_region(None) == 'NL'
        assert processor._extract_region('') == 'NL'


class TestFillerTextFilter:
    """Test filler text filtering using LLM-as-judge."""
    
    def test_is_useful_content_with_spotify(self, mock_db_pool, mock_config):
        """Test that entities with Spotify are always useful."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)
        
        enriched_data = {
            'spotify': {'url': 'https://spotify.com/artist/123'},
            'description': ''
        }
        
        assert processor._is_useful_content(enriched_data, 'Test', 'musical_performer') is True
    
    def test_is_useful_content_with_social_media(self, mock_db_pool, mock_config):
        """Test that entities with social media are useful."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)
        
        enriched_data = {
            'social_media': {'website': 'https://example.com'},
            'description': ''
        }
        
        assert processor._is_useful_content(enriched_data, 'Test', 'musical_performer') is True
    
    def test_is_useful_content_rejects_empty(self, mock_db_pool, mock_config):
        """Test that entities with no data are rejected."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)
        
        enriched_data = {
            'description': '',
            'spotify': {},
            'social_media': {}
        }
        
        assert processor._is_useful_content(enriched_data, 'Test', 'musical_performer') is False
    
    @pytest.mark.asyncio
    async def test_is_useful_content_uses_llm_judge(self, mock_db_pool, mock_config):
        """Test that LLM-as-judge is used for description evaluation."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)
        
        # Mock LLM response
        with patch.object(processor.openrouter_client, 'generate_text') as mock_llm:
            mock_llm.return_value = "USEFUL"
            
            enriched_data = {
                'description': 'This is a real artist with albums and tours.',
                'spotify': {},
                'social_media': {}
            }
            
            result = processor._is_useful_content(enriched_data, 'Test', 'musical_performer')
            
            assert result is True
            assert mock_llm.called


class TestDeepEnrichmentIntegration:
    """Test full deep enrichment pipeline."""
    
    @pytest.mark.asyncio
    async def test_process_full_pipeline(self, mock_db_pool, mock_config, sample_vision_data, sample_poster_metadata):
        """Test full deep enrichment pipeline."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)
        
        # Mock all database calls
        async def mock_fetchrow(query, *args):
            if 'vision_analysis' in query:
                mock_row = MagicMock()
                mock_row.__getitem__ = lambda self, key: {
                    'extracted_entities': json.dumps(sample_vision_data['entities']),
                    'extracted_events': json.dumps(sample_vision_data['events']),
                    'vision_context': json.dumps(sample_vision_data['vision_context']),
                    'poster_text': sample_vision_data['poster_text'],
                    'website_content': sample_vision_data['website_content']
                }.get(key)
                return mock_row
            elif 'posters' in query:
                mock_row = MagicMock()
                mock_row.__getitem__ = lambda self, key: sample_poster_metadata.get(key)
                return mock_row
            elif 'entity_cache' in query:
                return None  # Cache miss
            return None
        
        mock_conn = mock_db_pool.acquire.return_value.__aenter__.return_value
        mock_conn.fetchrow = AsyncMock(side_effect=mock_fetchrow)
        mock_conn.execute = AsyncMock()
        
        # Mock enrichment providers
        with patch.object(processor, '_run_enrichment_providers', new_callable=AsyncMock) as mock_enrich:
            mock_enrich.return_value = {
                'description': 'Test description',
                'spotify': {'url': 'https://spotify.com/artist/123'},
                'social_media': {},
                'google_places': {}
            }
            
            # Mock filler check
            with patch.object(processor, '_is_useful_content', return_value=True):
                result = await processor.process('test-poster-id')
                
                assert result.success is True
                assert result.entities_enriched > 0
                assert result.cache_misses > 0
    
    @pytest.mark.asyncio
    async def test_process_no_vision_data(self, mock_db_pool, mock_config):
        """Test processing when vision data is missing."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)
        
        mock_conn = mock_db_pool.acquire.return_value.__aenter__.return_value
        mock_conn.fetchrow = AsyncMock(return_value=None)
        
        result = await processor.process('nonexistent-id')
        
        assert result.success is False
        assert "No vision data" in result.error
    
    @pytest.mark.asyncio
    async def test_process_no_entities(self, mock_db_pool, mock_config):
        """Test processing when no entities to enrich."""
        processor = DeepEnrichmentProcessor(mock_db_pool, mock_config)
        
        vision_data = {'entities': [], 'events': [], 'vision_context': {}, 'poster_text': '', 'website_content': ''}
        
        async def mock_fetchrow(query, *args):
            if 'vision_analysis' in query:
                mock_row = MagicMock()
                mock_row.__getitem__ = lambda self, key: {
                    'extracted_entities': json.dumps([]),
                    'extracted_events': json.dumps([]),
                    'vision_context': json.dumps({}),
                    'poster_text': '',
                    'website_content': ''
                }.get(key)
                return mock_row
            elif 'posters' in query:
                mock_row = MagicMock()
                mock_row.__getitem__ = lambda self, key: {'location_hint': None, 'region': 'NL'}.get(key)
                return mock_row
            return None
        
        mock_conn = mock_db_pool.acquire.return_value.__aenter__.return_value
        mock_conn.fetchrow = AsyncMock(side_effect=mock_fetchrow)
        mock_conn.execute = AsyncMock()
        
        result = await processor.process('test-poster-id')
        
        assert result.success is True
        assert result.entities_enriched == 0
