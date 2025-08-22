"""
Unit tests for the enhanced enrichment service.

Tests the language-agnostic enrichment with comprehensive mocking.
"""

import pytest
import json
from unittest.mock import MagicMock, AsyncMock, patch

from local_pulse.services.enrichment.enrichment_service import (
    EnhancedEnrichmentService, run_enhanced_enrichment_pipeline
)
from local_pulse.data.schemas import (
    CachedVenue, CachedArtist, EnrichmentStatus, EventData, VenueInfo
)


@pytest.fixture
def mock_tavily_client():
    """Mock Tavily client."""
    return MagicMock()


@pytest.fixture
def mock_http_client():
    """Mock HTTP client."""
    return AsyncMock()


@pytest.fixture
def mock_cache_service():
    """Mock cache service."""
    return AsyncMock()


@pytest.fixture
def mock_query_generator():
    """Mock AI query generator."""
    mock_gen = AsyncMock()
    mock_gen.generate_all_queries.return_value = {
        "venue": ["venue query 1", "venue query 2"],
        "Test Artist": ["artist query 1", "artist query 2"]
    }
    return mock_gen


@pytest.fixture
def enhanced_service(mock_tavily_client, mock_http_client, mock_query_generator):
    """Enhanced enrichment service with all dependencies mocked."""
    with patch('local_pulse.services.enhanced_enrichment_service.get_cache_service') as mock_get_cache:
        mock_cache = AsyncMock()
        mock_get_cache.return_value = mock_cache
        
        service = EnhancedEnrichmentService(
            tavily_client=mock_tavily_client,
            http_client=mock_http_client
        )
        service.cache_service = mock_cache
        service.query_generator = mock_query_generator
        return service


@pytest.mark.unit
@pytest.mark.asyncio
async def test_enhanced_service_initialization(enhanced_service):
    """Test enhanced service initializes correctly."""
    assert enhanced_service.tavily_client is not None
    assert enhanced_service.http_client is not None
    assert enhanced_service.cache_service is not None
    assert enhanced_service.query_generator is not None


@pytest.mark.unit
@pytest.mark.asyncio
async def test_enrich_artist_with_queries_success(enhanced_service, mock_tavily_client, mock_http_client):
    """Test artist enrichment with pre-generated queries."""
    # Setup
    enhanced_service.cache_service.get_cached_artist.return_value = None
    
    # Mock Tavily search results
    mock_tavily_client.search.return_value = {
        "results": [
            {
                "title": "Test Artist - Electronic Music",
                "content": "Test Artist is an electronic music producer.",
                "url": "https://example.com/artist"
            }
        ]
    }
    
    # Mock OpenRouter synthesis response
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "choices": [{
            "message": {
                "content": '{"genres": ["electronic", "techno"], "social_link": "https://instagram.com/testartist"}'
            }
        }]
    }
    mock_http_client.post.return_value = mock_response
    
    queries = ["test query 1", "test query 2"]
    
    # Execute
    result = await enhanced_service._enrich_artist_with_queries("Test Artist", queries)
    
    # Assert
    assert isinstance(result, CachedArtist)
    assert result.name == "Test Artist"
    assert result.enrichment_status == EnrichmentStatus.SUCCESS
    assert result.genres == ["electronic", "techno"]
    assert result.social_link == "https://instagram.com/testartist"
    
    # Verify cache was called
    enhanced_service.cache_service.cache_artist.assert_called_once()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_enrich_venue_with_queries_success(enhanced_service, mock_tavily_client, mock_http_client):
    """Test venue enrichment with pre-generated queries."""
    # Setup
    enhanced_service.cache_service.get_cached_venue.return_value = None
    
    # Mock Tavily search results
    mock_tavily_client.search.return_value = {
        "results": [
            {
                "title": "Test Venue Amsterdam",
                "content": "Test Venue is located at Test Street 123, Amsterdam.",
                "url": "https://example.com/venue"
            }
        ]
    }
    
    # Mock OpenRouter synthesis response
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "choices": [{
            "message": {
                "content": '{"address": "Test Street 123, Amsterdam", "googleMapsUrl": "https://maps.google.com/test"}'
            }
        }]
    }
    mock_http_client.post.return_value = mock_response
    
    queries = ["venue query 1", "venue query 2"]
    
    # Execute
    result = await enhanced_service._enrich_venue_with_queries("Test Venue", "Amsterdam", queries)
    
    # Assert
    assert isinstance(result, CachedVenue)
    assert result.name == "Test Venue"
    assert result.city == "Amsterdam"
    assert result.enrichment_status == EnrichmentStatus.SUCCESS
    assert result.address == "Test Street 123, Amsterdam"
    assert result.googleMapsUrl == "https://maps.google.com/test"
    
    # Verify cache was called
    enhanced_service.cache_service.cache_venue.assert_called_once()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_enrich_with_cached_result(enhanced_service):
    """Test that cached results are used when available."""
    # Setup cached artist
    cached_artist = CachedArtist(
        name="Cached Artist",
        enrichment_status=EnrichmentStatus.SUCCESS,
        genres=["cached genre"],
        social_link="https://cached.link"
    )
    enhanced_service.cache_service.get_cached_artist.return_value = cached_artist
    
    # Execute
    result = await enhanced_service._enrich_artist_with_queries("Cached Artist", ["query"])
    
    # Assert
    assert result == cached_artist
    assert result.enrichment_status == EnrichmentStatus.SUCCESS
    
    # Verify no API calls were made (cache hit)
    enhanced_service.cache_service.get_cached_artist.assert_called_once()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_enrich_with_no_search_results(enhanced_service, mock_tavily_client):
    """Test handling of no search results."""
    # Setup
    enhanced_service.cache_service.get_cached_artist.return_value = None
    mock_tavily_client.search.return_value = {"results": []}  # No results
    
    queries = ["test query"]
    
    # Execute
    result = await enhanced_service._enrich_artist_with_queries("Unknown Artist", queries)
    
    # Assert
    assert isinstance(result, CachedArtist)
    assert result.name == "Unknown Artist"
    assert result.enrichment_status == EnrichmentStatus.NOT_FOUND
    assert result.genres is None
    assert result.social_link is None
    
    # Verify cache was updated
    enhanced_service.cache_service.cache_artist.assert_called_once()


@pytest.mark.unit
def test_extract_json_from_response(enhanced_service):
    """Test JSON extraction from LLM responses with extra text."""
    
    # Test clean JSON
    clean_json = '{"genres": ["electronic"], "social_link": "https://example.com"}'
    result = enhanced_service._extract_json_from_response(clean_json)
    assert result == {"genres": ["electronic"], "social_link": "https://example.com"}
    
    # Test JSON with extra text
    json_with_text = '''{"genres": ["electronic"], "social_link": "https://example.com"}

Note: This is additional explanatory text that should be ignored.'''
    result = enhanced_service._extract_json_from_response(json_with_text)
    assert result == {"genres": ["electronic"], "social_link": "https://example.com"}
    
    # Test invalid JSON
    invalid_json = "This is not JSON at all"
    result = enhanced_service._extract_json_from_response(invalid_json)
    assert result is None


@pytest.mark.unit
def test_json_extraction_robustness():
    """Test robust JSON extraction from various LLM response formats."""
    
    # Create service with mocked dependencies to avoid Firestore initialization
    with patch('local_pulse.services.enhanced_enrichment_service.get_cache_service'):
        with patch('local_pulse.services.enhanced_enrichment_service.TavilyClient'):
            service = EnhancedEnrichmentService()
            
            test_cases = [
                # Clean JSON
                ('{"genres": ["electronic"], "social_link": "test"}', {"genres": ["electronic"], "social_link": "test"}),
                
                # JSON with extra text
                ('{"genres": ["rock"], "social_link": null}\n\nNote: Additional explanation here.', {"genres": ["rock"], "social_link": None}),
                
                # JSON in the middle of text
                ('Here is the result: {"genres": ["pop"], "social_link": "link"} as requested.', {"genres": ["pop"], "social_link": "link"}),
                
                # Invalid JSON
                ('This is not JSON at all', None),
                
                # Empty response
                ('', None)
            ]
            
            for response_text, expected in test_cases:
                result = service._extract_json_from_response(response_text)
                assert result == expected, f"Failed for: {response_text[:50]}..."


@pytest.mark.unit
@pytest.mark.asyncio
async def test_search_with_multiple_queries(enhanced_service, mock_tavily_client):
    """Test search aggregation across multiple queries."""
    
    # Mock different results for different queries
    search_results = [
        {"results": [{"title": "Result 1", "url": "url1", "content": "content1"}]},
        {"results": [{"title": "Result 2", "url": "url2", "content": "content2"}]},
        {"results": [{"title": "Result 1", "url": "url1", "content": "content1"}]}  # Duplicate
    ]
    
    mock_tavily_client.search.side_effect = search_results
    
    queries = ["query1", "query2", "query3"]
    
    # Execute
    result = await enhanced_service._search_with_multiple_queries(queries)
    
    # Assert
    assert "results" in result
    assert len(result["results"]) == 2  # Duplicates should be removed
    
    # Verify all queries were tried
    assert mock_tavily_client.search.call_count == 3


@pytest.mark.unit
@pytest.mark.asyncio
async def test_enrichment_error_handling(enhanced_service, mock_tavily_client):
    """Test error handling in enrichment process."""
    
    # Setup
    enhanced_service.cache_service.get_cached_artist.return_value = None
    mock_tavily_client.search.side_effect = Exception("API Error")
    
    queries = ["test query"]
    
    # Execute
    result = await enhanced_service._enrich_artist_with_queries("Error Artist", queries)
    
    # Assert
    assert isinstance(result, CachedArtist)
    assert result.name == "Error Artist"
    assert result.enrichment_status == EnrichmentStatus.NOT_FOUND
    
    # Verify cache was still updated
    enhanced_service.cache_service.cache_artist.assert_called_once()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_run_enhanced_enrichment_pipeline():
    """Test the complete enhanced enrichment pipeline function."""
    
    sample_event = EventData(
        eventName="Test Event",
        artists=["Artist1", "Artist2"],
        venue=VenueInfo(name="Test Venue", locationDetails="Test City")
    )
    
    with patch('local_pulse.services.enhanced_enrichment_service.EnhancedEnrichmentService') as mock_service_class:
        mock_service = AsyncMock()
        mock_service_class.return_value = mock_service
        
        # Mock query generator
        mock_service.query_generator.generate_all_queries.return_value = {
            "venue": ["venue query"],
            "Artist1": ["artist1 query"],
            "Artist2": ["artist2 query"]
        }
        
        # Mock enrichment results
        mock_venue = CachedVenue(name="Test Venue", city="Test City", enrichment_status=EnrichmentStatus.SUCCESS)
        mock_artist1 = CachedArtist(name="Artist1", enrichment_status=EnrichmentStatus.SUCCESS)
        mock_artist2 = CachedArtist(name="Artist2", enrichment_status=EnrichmentStatus.NOT_FOUND)
        
        mock_service._enrich_venue_with_queries.return_value = mock_venue
        mock_service._enrich_artist_with_queries.side_effect = [mock_artist1, mock_artist2]
        
        # Execute
        result = await run_enhanced_enrichment_pipeline(sample_event, "test_event")
        
        # Assert
        assert result.success is True
        assert result.event_id == "test_event"
        assert result.enriched_venue == mock_venue
        assert len(result.enriched_artists) == 2
        
        # Verify service calls
        mock_service.query_generator.generate_all_queries.assert_called_once()
        mock_service._enrich_venue_with_queries.assert_called_once()
        assert mock_service._enrich_artist_with_queries.call_count == 2
        mock_service.close.assert_called_once()
