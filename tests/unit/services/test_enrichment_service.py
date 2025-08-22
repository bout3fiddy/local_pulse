"""
Unit tests for the enrichment service.

Tests the Research -> Synthesis logic with mocked Tavily and OpenRouter clients.
"""

import pytest
import json
from unittest.mock import MagicMock, AsyncMock, patch
from datetime import datetime

from local_pulse.services.enrichment.enrichment_service import EnhancedEnrichmentService, run_enhanced_enrichment_pipeline
from local_pulse.data.schemas import (
    CachedVenue, CachedArtist, EnrichmentStatus, EventData, VenueInfo
)


@pytest.fixture
def mock_tavily_client():
    """Mock Tavily client for testing."""
    mock_client = MagicMock()
    return mock_client


@pytest.fixture
def mock_http_client():
    """Mock HTTP client for OpenRouter API calls."""
    mock_client = AsyncMock()
    return mock_client


@pytest.fixture
def mock_cache_service():
    """Mock cache service."""
    mock_service = AsyncMock()
    return mock_service


@pytest.fixture
def enrichment_service(mock_tavily_client, mock_http_client):
    """Enrichment service instance with mocked clients."""
    with patch('local_pulse.services.enrichment_service.get_cache_service') as mock_get_cache:
        mock_cache = AsyncMock()
        mock_get_cache.return_value = mock_cache
        
        service = EnrichmentService(
            tavily_client=mock_tavily_client,
            http_client=mock_http_client
        )
        service.cache_service = mock_cache
        return service


@pytest.fixture
def sample_tavily_venue_response():
    """Sample Tavily response for venue search."""
    return {
        "results": [
            {
                "title": "Test Venue Amsterdam - Address and Location",
                "content": "Test Venue Amsterdam is located at Test Street 123, Amsterdam, Netherlands. Visit us for great events!",
                "url": "https://example.com/venue"
            }
        ]
    }


@pytest.fixture
def sample_tavily_artist_response():
    """Sample Tavily response for artist search."""
    return {
        "results": [
            {
                "title": "Test Artist - Electronic Music Producer",
                "content": "Test Artist is an electronic music producer specializing in techno and house music. Follow on Instagram @testartist",
                "url": "https://example.com/artist"
            }
        ]
    }


@pytest.fixture
def sample_openrouter_venue_response():
    """Sample OpenRouter response for venue synthesis."""
    return {
        "choices": [
            {
                "message": {
                    "content": json.dumps({
                        "address": "Test Street 123, Amsterdam, Netherlands",
                        "googleMapsUrl": "https://maps.google.com/test"
                    })
                }
            }
        ]
    }


@pytest.fixture
def sample_openrouter_artist_response():
    """Sample OpenRouter response for artist synthesis."""
    return {
        "choices": [
            {
                "message": {
                    "content": json.dumps({
                        "genres": ["electronic", "techno"],
                        "social_link": "https://instagram.com/testartist"
                    })
                }
            }
        ]
    }


@pytest.mark.unit
@pytest.mark.asyncio
async def test_enrich_venue_success(enrichment_service, mock_tavily_client, mock_http_client, 
                                   sample_tavily_venue_response, sample_openrouter_venue_response):
    """Test successful venue enrichment."""
    # Setup
    enrichment_service.cache_service.get_cached_venue.return_value = None
    mock_tavily_client.search.return_value = sample_tavily_venue_response
    
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = sample_openrouter_venue_response
    mock_http_client.post.return_value = mock_response
    
    # Execute
    result = await enrichment_service.enrich_venue("Test Venue", "Amsterdam")
    
    # Assert
    assert isinstance(result, CachedVenue)
    assert result.name == "Test Venue"
    assert result.city == "Amsterdam"
    assert result.enrichment_status == EnrichmentStatus.SUCCESS
    assert result.address == "Test Street 123, Amsterdam, Netherlands"
    assert result.googleMapsUrl == "https://maps.google.com/test"
    
    # Verify API calls
    mock_tavily_client.search.assert_called_once()
    mock_http_client.post.assert_called_once()
    enrichment_service.cache_service.cache_venue.assert_called_once()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_enrich_venue_no_search_results(enrichment_service, mock_tavily_client):
    """Test venue enrichment with no search results (no-signal case)."""
    # Setup
    enrichment_service.cache_service.get_cached_venue.return_value = None
    mock_tavily_client.search.return_value = {"results": []}
    
    # Execute
    result = await enrichment_service.enrich_venue("Nonexistent Venue", "Unknown City")
    
    # Assert
    assert isinstance(result, CachedVenue)
    assert result.name == "Nonexistent Venue"
    assert result.city == "Unknown City"
    assert result.enrichment_status == EnrichmentStatus.NOT_FOUND
    assert result.address is None
    assert result.googleMapsUrl is None
    
    # Verify cache was updated
    enrichment_service.cache_service.cache_venue.assert_called_once()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_enrich_venue_cached_result(enrichment_service):
    """Test venue enrichment with cached result."""
    # Setup
    cached_venue = CachedVenue(
        name="Cached Venue",
        city="Amsterdam",
        enrichment_status=EnrichmentStatus.SUCCESS,
        address="Cached Street 456",
        googleMapsUrl="https://maps.google.com/cached"
    )
    enrichment_service.cache_service.get_cached_venue.return_value = cached_venue
    
    # Execute
    result = await enrichment_service.enrich_venue("Cached Venue", "Amsterdam")
    
    # Assert
    assert result == cached_venue
    assert result.enrichment_status == EnrichmentStatus.SUCCESS
    
    # Verify no API calls were made
    enrichment_service.cache_service.get_cached_venue.assert_called_once()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_enrich_artist_success(enrichment_service, mock_tavily_client, mock_http_client,
                                    sample_tavily_artist_response, sample_openrouter_artist_response):
    """Test successful artist enrichment."""
    # Setup
    enrichment_service.cache_service.get_cached_artist.return_value = None
    mock_tavily_client.search.return_value = sample_tavily_artist_response
    
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = sample_openrouter_artist_response
    mock_http_client.post.return_value = mock_response
    
    # Execute
    result = await enrichment_service.enrich_artist("Test Artist")
    
    # Assert
    assert isinstance(result, CachedArtist)
    assert result.name == "Test Artist"
    assert result.enrichment_status == EnrichmentStatus.SUCCESS
    assert result.genres == ["electronic", "techno"]
    assert result.social_link == "https://instagram.com/testartist"
    
    # Verify API calls
    mock_tavily_client.search.assert_called_once()
    mock_http_client.post.assert_called_once()
    enrichment_service.cache_service.cache_artist.assert_called_once()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_enrich_artist_no_search_results(enrichment_service, mock_tavily_client):
    """Test artist enrichment with no search results (no-signal case)."""
    # Setup
    enrichment_service.cache_service.get_cached_artist.return_value = None
    mock_tavily_client.search.return_value = {"results": []}
    
    # Execute
    result = await enrichment_service.enrich_artist("Unknown Artist")
    
    # Assert
    assert isinstance(result, CachedArtist)
    assert result.name == "Unknown Artist"
    assert result.enrichment_status == EnrichmentStatus.NOT_FOUND
    assert result.genres is None
    assert result.social_link is None
    
    # Verify cache was updated
    enrichment_service.cache_service.cache_artist.assert_called_once()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_enrich_artist_low_signal_data(enrichment_service, mock_tavily_client, mock_http_client):
    """Test artist enrichment with low-signal data from LLM."""
    # Setup
    enrichment_service.cache_service.get_cached_artist.return_value = None
    mock_tavily_client.search.return_value = {
        "results": [
            {
                "title": "Plastic surgery information",
                "content": "Information about plastic surgery procedures, not related to music.",
                "url": "https://example.com/plastic-surgery"
            }
        ]
    }
    
    # Mock LLM returning null data (low-signal)
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": json.dumps({
                        "genres": None,
                        "social_link": None
                    })
                }
            }
        ]
    }
    mock_http_client.post.return_value = mock_response
    
    # Execute
    result = await enrichment_service.enrich_artist("PLASTIC PERSOON")
    
    # Assert
    assert isinstance(result, CachedArtist)
    assert result.name == "PLASTIC PERSOON"
    assert result.enrichment_status == EnrichmentStatus.NOT_FOUND
    assert result.genres is None
    assert result.social_link is None
    
    # Verify cache was updated with NOT_FOUND status
    enrichment_service.cache_service.cache_artist.assert_called_once()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_openrouter_api_error(enrichment_service, mock_tavily_client, mock_http_client):
    """Test handling of OpenRouter API errors."""
    # Setup
    enrichment_service.cache_service.get_cached_artist.return_value = None
    mock_tavily_client.search.return_value = {
        "results": [{"title": "Test", "content": "Test content", "url": "test.com"}]
    }
    
    # Mock API error
    mock_response = MagicMock()
    mock_response.status_code = 500
    mock_response.text = "Internal Server Error"
    mock_http_client.post.return_value = mock_response
    
    # Execute
    result = await enrichment_service.enrich_artist("Test Artist")
    
    # Assert
    assert result.enrichment_status == EnrichmentStatus.NOT_FOUND
    
    # Verify cache was updated
    enrichment_service.cache_service.cache_artist.assert_called_once()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_run_enrichment_pipeline():
    """Test the complete enrichment pipeline function."""
    # Setup event data
    event_data = EventData(
        eventName="Test Event",
        artists=["Test Artist 1", "Test Artist 2"],
        venue=VenueInfo(
            name="Test Venue",
            locationDetails="Amsterdam"
        )
    )
    
    with patch('local_pulse.services.enrichment_service.EnrichmentService') as mock_service_class:
        mock_service = AsyncMock()
        mock_service_class.return_value = mock_service
        
        # Mock enrichment results
        mock_venue = CachedVenue(
            name="Test Venue",
            city="Amsterdam",
            enrichment_status=EnrichmentStatus.SUCCESS
        )
        mock_artist1 = CachedArtist(
            name="Test Artist 1",
            enrichment_status=EnrichmentStatus.SUCCESS
        )
        mock_artist2 = CachedArtist(
            name="Test Artist 2",
            enrichment_status=EnrichmentStatus.NOT_FOUND
        )
        
        mock_service.enrich_venue.return_value = mock_venue
        mock_service.enrich_artist.side_effect = [mock_artist1, mock_artist2]
        
        # Execute
        result = await run_enrichment_pipeline(event_data, "test_event_id")
        
        # Assert
        assert result.success is True
        assert result.event_id == "test_event_id"
        assert result.enriched_venue == mock_venue
        assert len(result.enriched_artists) == 2
        assert result.enriched_artists[0] == mock_artist1
        assert result.enriched_artists[1] == mock_artist2
        
        # Verify service calls
        mock_service.enrich_venue.assert_called_once_with("Test Venue", "Amsterdam")
        assert mock_service.enrich_artist.call_count == 2
        mock_service.close.assert_called_once()


@pytest.mark.unit
@pytest.mark.asyncio
async def test_run_enrichment_pipeline_error():
    """Test enrichment pipeline error handling."""
    # Setup event data
    event_data = EventData(
        eventName="Test Event",
        artists=["Test Artist"],
        venue=VenueInfo(name="Test Venue", locationDetails="Amsterdam")
    )
    
    with patch('local_pulse.services.enrichment_service.EnrichmentService') as mock_service_class:
        mock_service = AsyncMock()
        mock_service_class.return_value = mock_service
        
        # Mock service error
        mock_service.enrich_venue.side_effect = Exception("Test error")
        
        # Execute
        result = await run_enrichment_pipeline(event_data, "test_event_id")
        
        # Assert
        assert result.success is False
        assert result.event_id == "test_event_id"
        assert result.error_message == "Test error"
        
        # Verify close was still called
        mock_service.close.assert_called_once()
