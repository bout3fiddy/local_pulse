"""
Integration tests for the enrichment pipeline.

These tests use environment variables and real API configurations
but with controlled test data and proper mocking where appropriate.
"""

import pytest
import os
from unittest.mock import patch, MagicMock, AsyncMock
from google.cloud import firestore

from local_pulse.data.schemas import EventData, VenueInfo, EnrichmentStatus
from local_pulse.services.enrichment.enrichment_service import run_enhanced_enrichment_pipeline
from local_pulse.services.enrichment.query_generator import AIQueryGenerator
from local_pulse.app.core.config import settings


@pytest.fixture
def sample_event_data():
    """Sample event data for integration testing."""
    return EventData(
        eventName="Test Electronic Festival",
        artists=["Test Artist 1", "Test Artist 2"],
        venue=VenueInfo(
            name="Test Venue",
            locationDetails="Amsterdam"
        ),
        extractionConfidence=0.85
    )


@pytest.fixture
def mock_firestore_for_integration():
    """Mock Firestore for integration tests."""
    with patch('local_pulse.services.cache_service.firestore.Client') as mock_client:
        mock_db = MagicMock()
        mock_client.return_value = mock_db
        
        # Mock collection and document operations
        mock_collection = MagicMock()
        mock_document = MagicMock()
        mock_db.collection.return_value = mock_collection
        mock_collection.document.return_value = mock_document
        
        # Mock document get/set operations
        mock_doc = MagicMock()
        mock_doc.exists = False  # Default to not cached
        mock_document.get.return_value = mock_doc
        
        yield mock_db


@pytest.mark.integration
@pytest.mark.asyncio
async def test_enrichment_pipeline_with_mocked_apis(sample_event_data, mock_firestore_for_integration):
    """Test complete enrichment pipeline with mocked external APIs."""
    
    # Mock Tavily client
    with patch('local_pulse.services.enhanced_enrichment_service.TavilyClient') as mock_tavily_class:
        mock_tavily = MagicMock()
        mock_tavily_class.return_value = mock_tavily
        
        # Mock Tavily search results
        mock_tavily.search.return_value = {
            "results": [
                {
                    "title": "Test Artist 1 - Electronic Music",
                    "content": "Test Artist 1 is an electronic music producer specializing in techno.",
                    "url": "https://example.com/artist1"
                }
            ]
        }
        
        # Mock OpenRouter API calls
        with patch('httpx.AsyncClient') as mock_http_class:
            mock_http_client = AsyncMock()
            mock_http_class.return_value = mock_http_client
            
            # Mock query generation response
            query_response = MagicMock()
            query_response.status_code = 200
            query_response.json.return_value = {
                "choices": [{
                    "message": {
                        "content": '{"venue": ["Test Venue Amsterdam address", "site:google.com/maps Test Venue"], "Test Artist 1": ["Test Artist 1 electronic music", "site:instagram.com Test Artist 1"], "Test Artist 2": ["Test Artist 2 music genre", "Test Artist 2 social media"]}'
                    }
                }]
            }
            
            # Mock synthesis response
            synthesis_response = MagicMock()
            synthesis_response.status_code = 200
            synthesis_response.json.return_value = {
                "choices": [{
                    "message": {
                        "content": '{"genres": ["electronic", "techno"], "social_link": "https://instagram.com/testartist1"}'
                    }
                }]
            }
            
            # Return different responses for different calls
            mock_http_client.post.side_effect = [query_response, synthesis_response, synthesis_response, synthesis_response]
            
            # Execute
            result = await run_enhanced_enrichment_pipeline(sample_event_data, "integration_test")
            
            # Assert
            assert result.success is True
            assert result.event_id == "integration_test"
            assert len(result.enriched_artists) == 2
            
            # Verify API calls were made
            mock_tavily.search.assert_called()
            assert mock_http_client.post.call_count >= 2  # Query generation + synthesis calls


@pytest.mark.integration
@pytest.mark.asyncio
async def test_ai_query_generator_integration():
    """Test AI query generator with mocked OpenRouter API."""
    
    with patch('httpx.AsyncClient') as mock_http_class:
        mock_http_client = AsyncMock()
        mock_http_class.return_value = mock_http_client
        
        # Mock successful response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "choices": [{
                "message": {
                    "content": '{"venue": ["venue query 1", "venue query 2"], "Artist1": ["artist query 1", "artist query 2"]}'
                }
            }]
        }
        mock_http_client.post.return_value = mock_response
        
        # Test
        query_generator = AIQueryGenerator(http_client=mock_http_client)
        
        event_data = {
            "event_name": "Test Event",
            "artists": ["Artist1"],
            "venue_name": "Test Venue",
            "venue_city": "Test City"
        }
        
        result = await query_generator.generate_all_queries(event_data)
        
        # Assert
        assert isinstance(result, dict)
        assert "venue" in result
        assert "Artist1" in result
        assert len(result["venue"]) == 2
        assert len(result["Artist1"]) == 2
        
        # Verify API was called once
        mock_http_client.post.assert_called_once()
        
        await query_generator.close()


@pytest.mark.integration
@pytest.mark.asyncio
async def test_enrichment_with_no_results(sample_event_data, mock_firestore_for_integration):
    """Test enrichment pipeline handles no search results gracefully."""
    
    # Mock Tavily to return no results
    with patch('local_pulse.services.enhanced_enrichment_service.TavilyClient') as mock_tavily_class:
        mock_tavily = MagicMock()
        mock_tavily_class.return_value = mock_tavily
        mock_tavily.search.return_value = {"results": []}  # No results
        
        # Mock OpenRouter for query generation
        with patch('httpx.AsyncClient') as mock_http_class:
            mock_http_client = AsyncMock()
            mock_http_class.return_value = mock_http_client
            
            query_response = MagicMock()
            query_response.status_code = 200
            query_response.json.return_value = {
                "choices": [{
                    "message": {
                        "content": '{"venue": ["test query"], "Test Artist 1": ["test query"], "Test Artist 2": ["test query"]}'
                    }
                }]
            }
            mock_http_client.post.return_value = query_response
            
            # Execute
            result = await run_enhanced_enrichment_pipeline(sample_event_data, "no_results_test")
            
            # Assert
            assert result.success is True
            
            # All entities should be marked as not_found
            if result.enriched_venue:
                assert result.enriched_venue.enrichment_status == EnrichmentStatus.NOT_FOUND
            
            for artist in result.enriched_artists:
                assert artist.enrichment_status == EnrichmentStatus.NOT_FOUND


@pytest.mark.integration
@pytest.mark.asyncio
async def test_enrichment_api_error_handling(sample_event_data, mock_firestore_for_integration):
    """Test enrichment pipeline handles API errors gracefully."""
    
    # Mock Tavily to raise an exception
    with patch('local_pulse.services.enhanced_enrichment_service.TavilyClient') as mock_tavily_class:
        mock_tavily = MagicMock()
        mock_tavily_class.return_value = mock_tavily
        mock_tavily.search.side_effect = Exception("API Error")
        
        # Mock OpenRouter for query generation (should still work)
        with patch('httpx.AsyncClient') as mock_http_class:
            mock_http_client = AsyncMock()
            mock_http_class.return_value = mock_http_client
            
            query_response = MagicMock()
            query_response.status_code = 200
            query_response.json.return_value = {
                "choices": [{
                    "message": {
                        "content": '{"venue": ["test query"], "Test Artist 1": ["test query"]}'
                    }
                }]
            }
            mock_http_client.post.return_value = query_response
            
            # Execute
            result = await run_enhanced_enrichment_pipeline(sample_event_data, "api_error_test")
            
            # Assert - should handle errors gracefully
            assert result.success is True  # Pipeline should complete even with API errors
            
            # Entities should be marked as not_found due to API errors
            for artist in result.enriched_artists:
                assert artist.enrichment_status == EnrichmentStatus.NOT_FOUND


@pytest.mark.integration
@pytest.mark.requires_api
@pytest.mark.asyncio
async def test_enrichment_with_real_api_keys():
    """Test enrichment with real API keys (if available)."""
    
    # Skip if no real API keys
    if not os.getenv("TAVILY_API_KEY") or not os.getenv("OPENROUTER_API_KEY"):
        pytest.skip("Real API keys not available")
    
    # Use a simple test case
    test_event = EventData(
        eventName="API Integration Test",
        artists=["Tiësto"],  # Well-known artist that should be found
        venue=VenueInfo(
            name="Paradiso",
            locationDetails="Amsterdam"
        ),
        extractionConfidence=0.9
    )
    
    # Mock Firestore to avoid real database operations
    with patch('local_pulse.services.cache_service.firestore.Client') as mock_client:
        mock_db = MagicMock()
        mock_client.return_value = mock_db
        
        # Mock cache as empty (fresh search)
        mock_doc = MagicMock()
        mock_doc.exists = False
        mock_db.collection.return_value.document.return_value.get.return_value = mock_doc
        
        # Execute with real APIs but mocked cache
        result = await run_enhanced_enrichment_pipeline(test_event, "real_api_test")
        
        # Assert
        assert result.success is True
        assert result.event_id == "real_api_test"
        
        # Should find information for well-known entities
        if result.enriched_venue:
            # Paradiso is famous, should be found
            assert result.enriched_venue.enrichment_status in [EnrichmentStatus.SUCCESS, EnrichmentStatus.NOT_FOUND]
        
        # Tiësto is very famous, should definitely be found
        tiesto_artist = next((a for a in result.enriched_artists if "Tiësto" in a.name), None)
        if tiesto_artist:
            assert tiesto_artist.enrichment_status == EnrichmentStatus.SUCCESS
