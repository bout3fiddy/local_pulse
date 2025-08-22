"""
Unit tests for the AI query generator service.

Tests the language-agnostic query generation functionality.
"""

import pytest
import json
from unittest.mock import AsyncMock, MagicMock

from local_pulse.services.enrichment.query_generator import AIQueryGenerator


@pytest.fixture
def mock_http_client():
    """Mock HTTP client for OpenRouter API calls."""
    return AsyncMock()


@pytest.fixture
def ai_query_generator(mock_http_client):
    """AI query generator instance with mocked HTTP client."""
    return AIQueryGenerator(http_client=mock_http_client)


@pytest.fixture
def sample_openrouter_response():
    """Sample OpenRouter response for query generation."""
    return {
        "choices": [
            {
                "message": {
                    "content": json.dumps({
                        "venue": [
                            "VOGELFREI UTRECHT adres locatie",
                            "site:google.com/maps VOGELFREI Utrecht",
                            "VOGELFREI Utrecht venue address"
                        ],
                        "BOTERBOTER": [
                            "BOTERBOTER muziek Nederland genre",
                            "site:instagram.com BOTERBOTER",
                            "BOTERBOTER electronic artist"
                        ]
                    })
                }
            }
        ]
    }


@pytest.mark.unit
@pytest.mark.asyncio
async def test_generate_all_queries_success(ai_query_generator, mock_http_client, sample_openrouter_response):
    """Test successful generation of all queries in one API call."""
    # Setup
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = sample_openrouter_response
    mock_http_client.post.return_value = mock_response
    
    event_data = {
        "event_name": "Test Event",
        "artists": ["BOTERBOTER"],
        "venue_name": "VOGELFREI UTRECHT",
        "venue_city": "Utrecht"
    }
    
    # Execute
    result = await ai_query_generator.generate_all_queries(event_data)
    
    # Assert
    assert isinstance(result, dict)
    assert "venue" in result
    assert "BOTERBOTER" in result
    assert len(result["venue"]) == 3
    assert len(result["BOTERBOTER"]) == 3
    
    # Verify API was called once
    mock_http_client.post.assert_called_once()
    
    # Check query content
    venue_queries = result["venue"]
    assert any("VOGELFREI" in query for query in venue_queries)
    assert any("Utrecht" in query for query in venue_queries)
    
    artist_queries = result["BOTERBOTER"]
    assert any("BOTERBOTER" in query for query in artist_queries)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_generate_all_queries_api_error(ai_query_generator, mock_http_client):
    """Test fallback when API call fails."""
    # Setup
    mock_response = MagicMock()
    mock_response.status_code = 500
    mock_response.text = "Internal Server Error"
    mock_http_client.post.return_value = mock_response
    
    event_data = {
        "event_name": "Test Event",
        "artists": ["Test Artist"],
        "venue_name": "Test Venue",
        "venue_city": "Test City"
    }
    
    # Execute
    result = await ai_query_generator.generate_all_queries(event_data)
    
    # Assert fallback queries are returned
    assert isinstance(result, dict)
    assert "venue" in result
    assert "Test Artist" in result
    
    # Verify fallback queries contain expected elements
    venue_queries = result["venue"]
    assert any("Test Venue" in query for query in venue_queries)
    
    artist_queries = result["Test Artist"]
    assert any("Test Artist" in query for query in artist_queries)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_generate_all_queries_invalid_json(ai_query_generator, mock_http_client):
    """Test handling of invalid JSON response."""
    # Setup
    mock_response = MagicMock()
    mock_response.status_code = 200
    mock_response.json.return_value = {
        "choices": [
            {
                "message": {
                    "content": "Invalid JSON response"
                }
            }
        ]
    }
    mock_http_client.post.return_value = mock_response
    
    event_data = {
        "event_name": "Test Event",
        "artists": ["Test Artist"],
        "venue_name": "Test Venue",
        "venue_city": "Test City"
    }
    
    # Execute
    result = await ai_query_generator.generate_all_queries(event_data)
    
    # Assert fallback is used
    assert isinstance(result, dict)
    assert "venue" in result
    assert "Test Artist" in result


@pytest.mark.unit
@pytest.mark.asyncio
async def test_fallback_all_queries(ai_query_generator):
    """Test the fallback query generation."""
    event_data = {
        "event_name": "Test Event",
        "artists": ["Artist1", "Artist2"],
        "venue_name": "Test Venue",
        "venue_city": "Test City"
    }
    
    # Execute
    result = ai_query_generator._fallback_all_queries(event_data)
    
    # Assert
    assert isinstance(result, dict)
    assert "venue" in result
    assert "Artist1" in result
    assert "Artist2" in result
    
    # Check venue queries
    venue_queries = result["venue"]
    assert len(venue_queries) > 0
    assert any("Test Venue" in query for query in venue_queries)
    assert any("Test City" in query for query in venue_queries)
    
    # Check artist queries
    artist1_queries = result["Artist1"]
    assert len(artist1_queries) > 0
    assert any("Artist1" in query for query in artist1_queries)


@pytest.mark.unit
@pytest.mark.asyncio
async def test_empty_event_data(ai_query_generator):
    """Test handling of empty event data."""
    event_data = {
        "event_name": "",
        "artists": [],
        "venue_name": "",
        "venue_city": ""
    }
    
    # Execute
    result = ai_query_generator._fallback_all_queries(event_data)
    
    # Assert
    assert isinstance(result, dict)
    # Should handle empty data gracefully
    assert len(result) == 0  # No entities to query
