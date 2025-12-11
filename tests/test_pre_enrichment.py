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

from apps.enrichment.pre_enrichment import PreEnrichmentProcessor, PreEnrichmentResult, normalize_event_date_to_next_occurrence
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
        'user_provided_urls': ['https://example.com/user'],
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
        assert metadata['user_provided_urls'] == sample_poster_metadata['user_provided_urls']
    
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
        
        poster_text = "Event at Tivoli Vredenburg"
        venue = processor._find_venue_entity(
            sample_vision_result['entities'],
            poster_text=poster_text
        )
        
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
        
        venue = processor._find_venue_entity(entities, poster_text="")
        
        assert venue is None
    
    def test_find_venue_entity_sorts_by_importance(self, mock_db_pool, mock_config):
        """Test venue finding sorts by importance_score."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        entities = [
            {
                'name': 'Low Priority Venue',
                'entity_type': 'venue',
                'importance_score': 0.3
            },
            {
                'name': 'High Priority Venue',
                'entity_type': 'venue',
                'importance_score': 0.9
            }
        ]
        
        poster_text = "Event at High Priority Venue"
        venue = processor._find_venue_entity(entities, poster_text=poster_text)
        
        assert venue is not None
        assert venue['name'] == 'High Priority Venue'
        assert venue['importance_score'] == 0.9
    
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
    
    def test_validate_venue_prominence_title_area(self, mock_db_pool, mock_config):
        """Test venue validation when venue appears in title area."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        poster_text = """TAALCAFE
DE SERING
COME TO PRACTISE YOUR DUTCH
IF YOU WANT TO COME AS A DUTCH TEACHER,
YOU GET FREE DINNER AND DRINKS AT THE VOLKSKEUKENN"""
        
        venue_entity = {
            'name': 'De Sering',
            'entity_type': 'venue',
            'importance_score': 0.9
        }
        
        all_venues = [
            venue_entity,
            {
                'name': 'Volkskeuken',
                'entity_type': 'venue',
                'importance_score': 0.2
            }
        ]
        
        validated = processor._validate_venue_prominence(
            venue_entity, poster_text, all_venues
        )
        
        assert validated is not None
        assert validated['name'] == 'De Sering'
    
    def test_validate_venue_prominence_fallback(self, mock_db_pool, mock_config):
        """Test venue validation falls back to alternative when primary not in title area."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        poster_text = """TAALCAFE
DE SERING
COME TO PRACTISE YOUR DUTCH
IF YOU WANT TO COME AS A DUTCH TEACHER,
YOU GET FREE DINNER AND DRINKS AT THE VOLKSKEUKENN"""
        
        # Primary venue (Volkskeuken) not in title area
        primary_venue = {
            'name': 'Volkskeuken',
            'entity_type': 'venue',
            'importance_score': 0.5  # Lower than De Sering
        }
        
        all_venues = [
            primary_venue,
            {
                'name': 'De Sering',
                'entity_type': 'venue',
                'importance_score': 0.9  # Higher score AND in title area
            }
        ]
        
        validated = processor._validate_venue_prominence(
            primary_venue, poster_text, all_venues
        )
        
        # Should return De Sering (in title area with higher score)
        assert validated is not None
        assert validated['name'] == 'De Sering'
        assert validated['importance_score'] == 0.9
    
    def test_extract_cities_from_text(self, mock_db_pool, mock_config):
        """Test city extraction from poster text."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        poster_text = "Event at De Sering in Amsterdam. Come join us!"
        cities = processor._extract_cities_from_text(poster_text)
        
        assert 'Amsterdam' in cities
    
    def test_extract_city_from_place(self, mock_db_pool, mock_config):
        """Test city extraction from Google Places result."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        # New API format
        place_result_new = {
            'addressComponents': [
                {'types': ['locality'], 'longText': 'Amsterdam'}
            ]
        }
        city = processor._extract_city_from_place(place_result_new)
        assert city == 'Amsterdam'
        
        # Old API format
        place_result_old = {
            'address_components': [
                {'types': ['locality'], 'long_name': 'Utrecht'}
            ]
        }
        city = processor._extract_city_from_place(place_result_old)
        assert city == 'Utrecht'
        
        # From formatted address
        place_result_address = {
            'formattedAddress': 'Vredenburgplein 1, 3511 WC Utrecht, Netherlands'
        }
        city = processor._extract_city_from_place(place_result_address)
        assert city == 'Utrecht'
    
    @pytest.mark.asyncio
    async def test_validate_google_places_result_city_mismatch(self, mock_db_pool, mock_config):
        """Test Google Places validation detects city mismatch."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        venue_entity = {
            'name': 'De Sering',
            'entity_type': 'venue'
        }
        
        # Poster mentions Amsterdam, but Places returns Den Haag
        poster_text = "Event at De Sering in Amsterdam"
        place_result = {
            'name': 'Volkskeuken',
            'addressComponents': [
                {'types': ['locality'], 'longText': 'Den Haag'}
            ]
        }
        
        is_valid = await processor._validate_google_places_result(
            venue_entity, place_result, poster_text, None
        )
        
        # Should fail validation due to city mismatch
        assert is_valid is False
    
    @pytest.mark.asyncio
    async def test_validate_google_places_result_city_match(self, mock_db_pool, mock_config):
        """Test Google Places validation passes when cities match."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        venue_entity = {
            'name': 'De Sering',
            'entity_type': 'venue'
        }
        
        # Poster mentions Amsterdam, Places returns Amsterdam
        poster_text = "Event at De Sering in Amsterdam"
        place_result = {
            'name': 'De Sering',
            'addressComponents': [
                {'types': ['locality'], 'longText': 'Amsterdam'}
            ]
        }
        
        is_valid = await processor._validate_google_places_result(
            venue_entity, place_result, poster_text, None
        )
        
        # Should pass validation
        assert is_valid is True
    
    @pytest.mark.asyncio
    async def test_resolve_venue_with_fallback(self, mock_db_pool, mock_config):
        """Test venue resolution with fallback to alternatives."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        poster_text = """TAALCAFE
DE SERING
COME TO PRACTISE YOUR DUTCH
IF YOU WANT TO COME AS A DUTCH TEACHER,
YOU GET FREE DINNER AND DRINKS AT THE VOLKSKEUKENN"""
        
        all_venues = [
            {
                'name': 'Volkskeuken',
                'entity_type': 'venue',
                'importance_score': 0.5
            },
            {
                'name': 'De Sering',
                'entity_type': 'venue',
                'importance_score': 0.9
            }
        ]
        
        # Mock Google Places to return Den Haag for Volkskeuken (wrong city)
        # and Amsterdam for De Sering (correct city)
        async def mock_resolve_venue(venue_entity, location_hint, **kwargs):
            if venue_entity['name'] == 'Volkskeuken':
                return {
                    'name': 'Volkskeuken',
                    'addressComponents': [
                        {'types': ['locality'], 'longText': 'Den Haag'}
                    ]
                }
            elif venue_entity['name'] == 'De Sering':
                return {
                    'name': 'De Sering',
                    'addressComponents': [
                        {'types': ['locality'], 'longText': 'Amsterdam'}
                    ]
                }
            return None
        
        processor._resolve_venue = AsyncMock(side_effect=mock_resolve_venue)
        
        result = await processor._resolve_venue_with_fallback(
            all_venues, None, poster_text, 'test-poster-id', 'test-run-id', 'test-stage'
        )
        
        # Should return De Sering (higher importance_score and passes validation)
        assert result is not None
        assert result['name'] == 'De Sering'
        # Verify it tried Volkskeuken first but fell back
        assert processor._resolve_venue.call_count == 2
    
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
    
    def test_extract_venue_from_fallbacks_instagram_handle(self, mock_db_pool, mock_config):
        """Test fallback venue extraction from Instagram handle."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        poster_text = "ey friends! Mark December 19th in your calendar and swing by our Christmas market at @kapitaalutrecht :-)"
        user_urls = ["https://kapitaalutrecht.nl/info"]
        location_hint = "Utrecht"
        
        venue_entity = processor._extract_venue_from_fallbacks(
            poster_text=poster_text,
            user_urls=user_urls,
            website_url=None,
            location_hint=location_hint
        )
        
        assert venue_entity is not None
        assert venue_entity['name'] == "Kapitaal Utrecht"
        assert venue_entity['entity_type'] == 'venue'
        assert venue_entity['confidence'] == 0.7
    
    def test_extract_venue_from_fallbacks_url_only(self, mock_db_pool, mock_config):
        """Test fallback venue extraction from URL domain."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        poster_text = "Come to our event!"
        user_urls = ["https://kapitaalutrecht.nl/info"]
        location_hint = "Utrecht"
        
        venue_entity = processor._extract_venue_from_fallbacks(
            poster_text=poster_text,
            user_urls=user_urls,
            website_url=None,
            location_hint=location_hint
        )
        
        assert venue_entity is not None
        assert "Kapitaal" in venue_entity['name']
        assert venue_entity['entity_type'] == 'venue'
    
    def test_extract_venue_from_fallbacks_qr_url(self, mock_db_pool, mock_config):
        """Test fallback venue extraction from QR-detected URL."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        poster_text = "Event details"
        website_url = "https://www.vogelfreiutrecht.nl/event"
        location_hint = "Utrecht"
        
        venue_entity = processor._extract_venue_from_fallbacks(
            poster_text=poster_text,
            user_urls=None,
            website_url=website_url,
            location_hint=location_hint
        )
        
        assert venue_entity is not None
        assert "Vogelfrei" in venue_entity['name']
        assert venue_entity['entity_type'] == 'venue'
    
    def test_extract_venue_from_fallbacks_handle_with_city(self, mock_db_pool, mock_config):
        """Test fallback extraction when handle contains city name."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        poster_text = "Join us @vogelfrei_utrecht for an amazing night!"
        location_hint = None
        
        venue_entity = processor._extract_venue_from_fallbacks(
            poster_text=poster_text,
            user_urls=None,
            website_url=None,
            location_hint=location_hint
        )
        
        assert venue_entity is not None
        assert "Vogelfrei" in venue_entity['name']
        assert "Utrecht" in venue_entity['name']
    
    def test_extract_venue_from_fallbacks_no_match(self, mock_db_pool, mock_config):
        """Test fallback extraction returns None when no venue found."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        poster_text = "Just some text without venues"
        location_hint = None
        
        venue_entity = processor._extract_venue_from_fallbacks(
            poster_text=poster_text,
            user_urls=None,
            website_url=None,
            location_hint=location_hint
        )
        
        assert venue_entity is None
    
    def test_extract_venue_from_fallbacks_handle_matches_url(self, mock_db_pool, mock_config):
        """Test fallback when Instagram handle matches URL domain (strong signal)."""
        processor = PreEnrichmentProcessor(mock_db_pool, mock_config)
        
        poster_text = "Event at @kapitaalutrecht"
        user_urls = ["https://kapitaalutrecht.nl/info"]
        location_hint = "Utrecht"
        
        venue_entity = processor._extract_venue_from_fallbacks(
            poster_text=poster_text,
            user_urls=user_urls,
            website_url=None,
            location_hint=location_hint
        )
        
        assert venue_entity is not None
        assert venue_entity['name'] == "Kapitaal Utrecht"
        # Should have higher confidence when handle matches URL
        assert 'kapitaal' in venue_entity['name'].lower()


class TestNormalizeEventDateToNextOccurrence:
    """
    Test suite for normalize_event_date_to_next_occurrence function.
    
    This function finds the NEXT occurrence of a given month+day from a reference date.
    It handles LLM year inference errors cleanly.
    """
    
    def test_date_still_coming_this_year(self):
        """
        Test: Dec 19 when reference is Dec 10, 2025 → Dec 19, 2025.
        
        The event date is still ahead in the same year.
        """
        from datetime import datetime, date
        from zoneinfo import ZoneInfo
        
        amsterdam_tz = ZoneInfo('Europe/Amsterdam')
        reference = date(2025, 12, 10)  # Dec 10, 2025
        
        # Input: Dec 19 with any year (e.g., 2026 from LLM)
        input_dt = datetime(2026, 12, 19, 14, 0, 0, tzinfo=amsterdam_tz)
        
        result = normalize_event_date_to_next_occurrence(input_dt, reference)
        
        # Should be Dec 19, 2025 (this year, still coming)
        assert result.year == 2025
        assert result.month == 12
        assert result.day == 19
        assert result.hour == 14  # Time preserved
    
    def test_date_already_passed_this_year(self):
        """
        Test: Dec 5 when reference is Dec 10, 2025 → Dec 5, 2026.
        
        The event date has already passed this year, so next occurrence is next year.
        """
        from datetime import datetime, date
        from zoneinfo import ZoneInfo
        
        amsterdam_tz = ZoneInfo('Europe/Amsterdam')
        reference = date(2025, 12, 10)  # Dec 10, 2025
        
        # Input: Dec 5 with any year (e.g., 2025 from LLM)
        input_dt = datetime(2025, 12, 5, 20, 30, 0, tzinfo=amsterdam_tz)
        
        result = normalize_event_date_to_next_occurrence(input_dt, reference)
        
        # Should be Dec 5, 2026 (next year, because Dec 5 already passed)
        assert result.year == 2026
        assert result.month == 12
        assert result.day == 5
        assert result.hour == 20  # Time preserved
    
    def test_january_in_december_context(self):
        """
        Test: Jan 2 when reference is Dec 10, 2025 → Jan 2, 2026.
        
        January is after December, so next occurrence is next year.
        """
        from datetime import datetime, date
        from zoneinfo import ZoneInfo
        
        amsterdam_tz = ZoneInfo('Europe/Amsterdam')
        reference = date(2025, 12, 10)  # Dec 10, 2025
        
        # Input: Jan 2 with any year (e.g., 2025 or 2026 from LLM)
        input_dt = datetime(2025, 1, 2, 19, 0, 0, tzinfo=amsterdam_tz)
        
        result = normalize_event_date_to_next_occurrence(input_dt, reference)
        
        # Should be Jan 2, 2026 (Jan 2, 2025 already passed)
        assert result.year == 2026
        assert result.month == 1
        assert result.day == 2
    
    def test_date_is_today(self):
        """
        Test: Dec 10 when reference is Dec 10, 2025 → Dec 10, 2025 (today).
        
        Events happening today should stay as today.
        """
        from datetime import datetime, date
        from zoneinfo import ZoneInfo
        
        amsterdam_tz = ZoneInfo('Europe/Amsterdam')
        reference = date(2025, 12, 10)  # Dec 10, 2025
        
        # Input: Dec 10 with any year
        input_dt = datetime(2026, 12, 10, 18, 0, 0, tzinfo=amsterdam_tz)
        
        result = normalize_event_date_to_next_occurrence(input_dt, reference)
        
        # Should be Dec 10, 2025 (today)
        assert result.year == 2025
        assert result.month == 12
        assert result.day == 10
    
    def test_february_29_on_non_leap_year(self):
        """
        Test: Feb 29 when target year is not a leap year → Feb 28.
        
        Gracefully handle leap year edge case.
        """
        from datetime import datetime, date
        from zoneinfo import ZoneInfo
        
        amsterdam_tz = ZoneInfo('Europe/Amsterdam')
        reference = date(2025, 1, 15)  # Jan 15, 2025 (not a leap year)
        
        # Input: Feb 29 from a leap year
        input_dt = datetime(2024, 2, 29, 12, 0, 0, tzinfo=amsterdam_tz)
        
        result = normalize_event_date_to_next_occurrence(input_dt, reference)
        
        # Should be Feb 28, 2025 (Feb 29 doesn't exist in 2025)
        assert result.year == 2025
        assert result.month == 2
        assert result.day == 28
    
    def test_utc_input_normalized_to_amsterdam(self):
        """
        Test: UTC datetime is properly normalized to Amsterdam timezone.
        """
        from datetime import datetime, timezone
        from zoneinfo import ZoneInfo
        
        amsterdam_tz = ZoneInfo('Europe/Amsterdam')
        reference = date(2025, 12, 10)
        
        # Input: Dec 19 in UTC
        input_dt = datetime(2026, 12, 19, 14, 0, 0, tzinfo=timezone.utc)
        
        result = normalize_event_date_to_next_occurrence(input_dt, reference)
        
        # Should be Dec 19, 2025 with Amsterdam timezone
        assert result.year == 2025
        assert result.month == 12
        assert result.day == 19
        assert result.tzinfo == amsterdam_tz
    
    def test_naive_datetime_treated_as_utc(self):
        """
        Test: Naive datetime (no timezone) is treated as UTC.
        """
        from datetime import datetime, date
        from zoneinfo import ZoneInfo
        
        reference = date(2025, 12, 10)
        
        # Input: Dec 19 without timezone
        input_dt = datetime(2026, 12, 19, 14, 0, 0)  # Naive
        
        result = normalize_event_date_to_next_occurrence(input_dt, reference)
        
        # Should still work and produce Dec 19, 2025
        assert result.year == 2025
        assert result.month == 12
        assert result.day == 19
    
    def test_year_far_in_future_corrected(self):
        """
        Test: LLM outputs Dec 19, 2030 → corrected to Dec 19, 2025.
        
        Even if LLM picks a wildly wrong year, we find the next occurrence.
        """
        from datetime import datetime, date
        from zoneinfo import ZoneInfo
        
        amsterdam_tz = ZoneInfo('Europe/Amsterdam')
        reference = date(2025, 12, 10)
        
        # Input: Dec 19, 2030 (LLM picked wrong year)
        input_dt = datetime(2030, 12, 19, 14, 0, 0, tzinfo=amsterdam_tz)
        
        result = normalize_event_date_to_next_occurrence(input_dt, reference)
        
        # Should be Dec 19, 2025 (next occurrence from reference)
        assert result.year == 2025
        assert result.month == 12
        assert result.day == 19
    
    def test_mid_year_scenario(self):
        """
        Test: June 15 when reference is March 10, 2025 → June 15, 2025.
        Test: Feb 20 when reference is March 10, 2025 → Feb 20, 2026.
        """
        from datetime import datetime, date
        from zoneinfo import ZoneInfo
        
        amsterdam_tz = ZoneInfo('Europe/Amsterdam')
        reference = date(2025, 3, 10)  # March 10, 2025
        
        # June is still coming
        input_june = datetime(2024, 6, 15, 20, 0, 0, tzinfo=amsterdam_tz)
        result_june = normalize_event_date_to_next_occurrence(input_june, reference)
        assert result_june.year == 2025
        assert result_june.month == 6
        assert result_june.day == 15
        
        # February already passed
        input_feb = datetime(2025, 2, 20, 19, 0, 0, tzinfo=amsterdam_tz)
        result_feb = normalize_event_date_to_next_occurrence(input_feb, reference)
        assert result_feb.year == 2026
        assert result_feb.month == 2
        assert result_feb.day == 20
