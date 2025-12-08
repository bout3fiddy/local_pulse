"""
Comprehensive Test Suite for Stage 2 Pre-Enrichment

Purpose:
    Tests the Pre-EnrichmentProcessor class that builds Preview Card data.
    Validates Context Doc building, vision analysis, venue resolution, and storage.

Test Coverage:
    - Context Doc building from URLs
    - Vision analysis with Context Doc injection
    - Dynamic location inference (NO hardcoded lists)
    - Venue resolution via Google Places
    - Result storage to vision_analysis table
    - Status updates
"""

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from apps.enrichment.pre_enrichment import PreEnrichmentProcessor, PreEnrichmentResult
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
    config.google_places_api_key = "test_places_key"
    config.batch_size = 10
    return config


@pytest.fixture
def sample_poster_metadata():
    """Sample poster metadata from database."""
    return {
        'poster_id': '123e4567-e89b-12d3-a456-426614174000',
        'file_path': '/tmp/test_poster.jpg',
        'website_url': 'https://example.com/qr',
        'status': 'pending_pre_enrichment',
        'user_provided_url': 'https://example.com/user',
        'location_hint': 'Utrecht, Netherlands',
        'extra_context': 'Free entry before 11pm',
        'ticketing_url': None
    }


@pytest.fixture
def sample_vision_result():
    """Sample vision analysis result."""
    return {
        'poster_text': 'HENGE at Tivoli Vredenburg\nSaturday 13 December\nUtrecht',
        'events': [{
            'title': 'HENGE at Tivoli Vredenburg',
            'description': 'Electronic music performance',
            'datetime': '2025-12-13T20:00:00+01:00',
            'location': 'Tivoli Vredenburg, Utrecht',
            'performers': ['HENGE'],
            'pricing': ['€15']
        }],
        'entities': [
            {
                'name': 'Tivoli Vredenburg',
                'entity_type': 'venue',
                'confidence': 0.95,
                'insights': 'Major concert venue',
                'search_query': 'Tivoli Vredenburg Utrecht'
            },
            {
                'name': 'HENGE',
                'entity_type': 'musical_performer',
                'confidence': 0.90,
                'insights': 'Electronic music act',
                'search_query': 'HENGE musician'
            }
        ],
        'vision_context': {
            'event_type': 'music',
            'genre_hints': ['electronic', 'techno'],
            'atmosphere_tags': ['energetic', 'dance'],
            'overall_theme': 'Electronic music event'
        },
        'website': {
            'url': 'https://example.com/qr',
            'source': 'qr_code'
        }
    }


class TestPreEnrichmentProcessor:
    """Test suite for PreEnrichmentProcessor."""
    
    @pytest.mark.asyncio
    async def test_load_poster_metadata_success(self, mock_db_pool, mock_config, sample_poster_metadata):
        """Test loading poster metadata from database."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        # Mock database response
        mock_row = MagicMock()
        for key, value in sample_poster_metadata.items():
            setattr(mock_row, key, value)
        
        async with mock_db_pool.acquire() as conn:
            conn.fetchrow = AsyncMock(return_value=mock_row)
        
        metadata = await processor._load_poster_metadata(sample_poster_metadata['poster_id'])
        
        assert metadata is not None
        assert metadata['poster_id'] == sample_poster_metadata['poster_id']
        assert metadata['file_path'] == sample_poster_metadata['file_path']
        assert metadata['user_provided_url'] == sample_poster_metadata['user_provided_url']
    
    @pytest.mark.asyncio
    async def test_load_poster_metadata_not_found(self, mock_db_pool, mock_config):
        """Test loading non-existent poster."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        async with mock_db_pool.acquire() as conn:
            conn.fetchrow = AsyncMock(return_value=None)
        
        metadata = await processor._load_poster_metadata('nonexistent-id')
        
        assert metadata is None
    
    @pytest.mark.asyncio
    async def test_build_context_doc_from_urls(self, mock_db_pool, mock_config):
        """Test Context Doc building from user URL and QR URL."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        with patch('apps.enrichment.pre_enrichment.scrape_and_synthesize_website') as mock_scrape:
            mock_scrape.side_effect = [
                "User URL content about event",
                "QR URL content with details"
            ]
            
            context_doc = await processor._build_context_doc(
                user_url='https://example.com/user',
                qr_url='https://example.com/qr'
            )
            
            assert 'FROM USER URL:' in context_doc
            assert 'FROM QR CODE:' in context_doc
            assert 'User URL content' in context_doc
            assert 'QR URL content' in context_doc
            assert mock_scrape.call_count == 2
    
    @pytest.mark.asyncio
    async def test_build_context_doc_single_url(self, mock_db_pool, mock_config):
        """Test Context Doc building with only user URL."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        with patch('apps.enrichment.pre_enrichment.scrape_and_synthesize_website') as mock_scrape:
            mock_scrape.return_value = "User URL content"
            
            context_doc = await processor._build_context_doc(
                user_url='https://example.com/user',
                qr_url=None
            )
            
            assert 'FROM USER URL:' in context_doc
            assert 'FROM QR CODE:' not in context_doc
            assert mock_scrape.call_count == 1
    
    @pytest.mark.asyncio
    async def test_build_context_doc_no_urls(self, mock_db_pool, mock_config):
        """Test Context Doc building with no URLs."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        context_doc = await processor._build_context_doc(
            user_url=None,
            qr_url=None
        )
        
        assert context_doc == ""
    
    def test_infer_location_from_text_postal_code(self, mock_db_pool, mock_config):
        """Test location inference from postal code pattern."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        poster_text = "Tivoli Vredenburg\nVredenburgplein 1\n3511 BA Utrecht"
        location = processor._infer_location_from_text(poster_text)
        
        # Should extract location with postal code
        assert location is not None
        assert "3511 BA" in location or "Utrecht" in location
    
    def test_infer_location_from_text_at_pattern(self, mock_db_pool, mock_config):
        """Test location inference from '@ Venue, City' pattern."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        poster_text = "Event @ Tivoli Vredenburg, Utrecht"
        location = processor._infer_location_from_text(poster_text)
        
        assert location == "Utrecht"
    
    def test_infer_location_from_text_no_match(self, mock_db_pool, mock_config):
        """Test location inference when no pattern matches."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        poster_text = "Just some text without location"
        location = processor._infer_location_from_text(poster_text)
        
        assert location is None
    
    def test_find_venue_entity(self, mock_db_pool, mock_config, sample_vision_result):
        """Test finding venue entity from entities list."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        venue = processor._find_venue_entity(sample_vision_result['entities'])
        
        assert venue is not None
        assert venue['name'] == 'Tivoli Vredenburg'
        assert venue['entity_type'] == 'venue'
    
    def test_find_venue_entity_not_found(self, mock_db_pool, mock_config):
        """Test finding venue when none exists."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        entities = [{
            'name': 'HENGE',
            'entity_type': 'musical_performer'
        }]
        
        venue = processor._find_venue_entity(entities)
        
        assert venue is None
    
    @pytest.mark.asyncio
    async def test_resolve_venue_success(self, mock_db_pool, mock_config):
        """Test venue resolution via Google Places."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        # Mock Google Places extractor
        mock_places = MagicMock()
        mock_places.search_places.return_value = [{
            'displayName': {'text': 'Tivoli Vredenburg'},
            'formattedAddress': 'Vredenburgplein 1, 3511 BA Utrecht',
            'rating': 4.5,
            'googleMapsUri': 'https://maps.google.com/...',
            'internationalPhoneNumber': '+31 30 231 4544',
            'websiteUri': 'https://tivolivredenburg.nl'
        }]
        processor.places_extractor = mock_places
        
        venue_entity = {
            'name': 'Tivoli Vredenburg',
            'entity_type': 'venue'
        }
        
        venue_data = await processor._resolve_venue(venue_entity, 'Utrecht, Netherlands')
        
        assert venue_data is not None
        assert venue_data['name'] == 'Tivoli Vredenburg'
        assert venue_data['address'] == 'Vredenburgplein 1, 3511 BA Utrecht'
        assert venue_data['rating'] == 4.5
    
    @pytest.mark.asyncio
    async def test_resolve_venue_no_places_extractor(self, mock_db_pool, mock_config):
        """Test venue resolution when Google Places not configured."""
        config = MagicMock(spec=WorkerConfig)
        config.openrouter_api_key = "test_api_key"
        config.multimodal_model = "google/gemini-2.0-flash-lite"
        config.google_places_api_key = None  # Not configured
        
        processor = PreEnrichmentProcessor(mock_db_pool, config)
        
        venue_entity = {'name': 'Tivoli Vredenburg', 'entity_type': 'venue'}
        venue_data = await processor._resolve_venue(venue_entity, 'Utrecht')
        
        assert venue_data is None
    
    def test_parse_vision_response_json(self, mock_db_pool, mock_config, sample_vision_result):
        """Test parsing valid JSON vision response."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        response = json.dumps(sample_vision_result)
        parsed = processor._parse_vision_response(response)
        
        assert parsed == sample_vision_result
    
    def test_parse_vision_response_markdown_wrapped(self, mock_db_pool, mock_config, sample_vision_result):
        """Test parsing JSON wrapped in markdown code block."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        response = f"```json\n{json.dumps(sample_vision_result)}\n```"
        parsed = processor._parse_vision_response(response)
        
        assert parsed == sample_vision_result
    
    @pytest.mark.asyncio
    async def test_store_results(self, mock_db_pool, mock_config, sample_vision_result):
        """Test storing results to vision_analysis table."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        poster_id = '123e4567-e89b-12d3-a456-426614174000'
        venue_data = {
            'name': 'Tivoli Vredenburg',
            'address': 'Vredenburgplein 1, Utrecht'
        }
        context_doc = "Context from websites"
        
        async with mock_db_pool.acquire() as conn:
            conn.execute = AsyncMock()
        
        await processor._store_results(poster_id, sample_vision_result, venue_data, context_doc)
        
        # Verify execute was called
        async with mock_db_pool.acquire() as conn:
            assert conn.execute.called
    
    @pytest.mark.asyncio
    async def test_update_poster_status(self, mock_db_pool, mock_config):
        """Test updating poster status."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        poster_id = '123e4567-e89b-12d3-a456-426614174000'
        
        async with mock_db_pool.acquire() as conn:
            conn.execute = AsyncMock()
        
        await processor._update_poster_status(poster_id, 'pending_deep_enrichment')
        
        # Verify execute was called with correct status
        async with mock_db_pool.acquire() as conn:
            call_args = conn.execute.call_args
            assert 'pending_deep_enrichment' in str(call_args)
    
    @pytest.mark.asyncio
    async def test_process_full_pipeline(self, mock_db_pool, mock_config, sample_poster_metadata, sample_vision_result):
        """Test full pre-enrichment pipeline."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        # Create temporary image file
        with tempfile.NamedTemporaryFile(suffix='.jpg', delete=False) as tmp_file:
            tmp_file.write(b'fake image data')
            tmp_path = tmp_file.name
        
        try:
            # Update metadata with real file path
            sample_poster_metadata['file_path'] = tmp_path
            
            # Mock all the methods
            with patch.object(processor, '_load_poster_metadata', return_value=sample_poster_metadata), \
                 patch.object(processor, '_build_context_doc', return_value="Context doc"), \
                 patch.object(processor, '_run_vision_analysis', return_value=sample_vision_result), \
                 patch.object(processor, '_resolve_venue', return_value={'name': 'Tivoli Vredenburg'}), \
                 patch.object(processor, '_store_results'), \
                 patch.object(processor, '_update_poster_status'):
                
                result = await processor.process(sample_poster_metadata['poster_id'])
                
                assert result.success is True
                assert result.poster_id == sample_poster_metadata['poster_id']
                assert result.vision_result == sample_vision_result
                assert result.venue_data is not None
        
        finally:
            # Cleanup
            if os.path.exists(tmp_path):
                os.unlink(tmp_path)
    
    @pytest.mark.asyncio
    async def test_process_poster_not_found(self, mock_db_pool, mock_config):
        """Test processing non-existent poster."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        with patch.object(processor, '_load_poster_metadata', return_value=None):
            result = await processor.process('nonexistent-id')
            
            assert result.success is False
            assert result.error == "Poster not found"
    
    @pytest.mark.asyncio
    async def test_process_vision_analysis_fails(self, mock_db_pool, mock_config, sample_poster_metadata):
        """Test processing when vision analysis fails."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        with patch.object(processor, '_load_poster_metadata', return_value=sample_poster_metadata), \
             patch.object(processor, '_build_context_doc', return_value="Context doc"), \
             patch.object(processor, '_run_vision_analysis', return_value=None):
            
            result = await processor.process(sample_poster_metadata['poster_id'])
            
            assert result.success is False
            assert "Vision analysis failed" in result.error
