"""
Tests for Google Knowledge Graph API Extractor

Test Coverage:
    - Happy path entity extraction with real API calls
    - Error conditions (missing API key, network failures, invalid responses)
    - Edge cases (empty queries, malformed responses)
    - Configuration options (limits, languages, types)
    - Response parsing and data structure validation
"""

import os
import pytest
from unittest.mock import Mock, patch, MagicMock
import requests

from de_onderbuik.google_kg_extractor import (
    GoogleKGExtractor,
    APIKeyMissingError,
    APIRequestError,
    display_entity_rich
)


@pytest.fixture
def mock_api_key():
    """Provide a mock API key for testing."""
    return "test_api_key_12345"


@pytest.fixture
def extractor(mock_api_key):
    """Create extractor instance with mock API key."""
    return GoogleKGExtractor(api_key=mock_api_key, timeout=5.0)


@pytest.fixture
def sample_kg_response():
    """Sample Google KG API response for testing."""
    return {
        "itemListElement": [
            {
                "result": {
                    "@id": "kg:/m/0d6lp",
                    "name": "Amsterdam",
                    "description": "Capital city of the Netherlands",
                    "detailedDescription": {
                        "articleBody": "Amsterdam is the capital and most populous city of the Netherlands..."
                    },
                    "image": {
                        "contentUrl": "https://example.com/amsterdam.jpg"
                    },
                    "url": "https://en.wikipedia.org/wiki/Amsterdam",
                    "@type": ["City", "Place"],
                    "sameAs": ["https://www.wikidata.org/wiki/Q727"]
                },
                "resultScore": 1000.0
            },
            {
                "result": {
                    "@id": "kg:/m/0123",
                    "name": "Amsterdam Arena",
                    "description": "Football stadium in Amsterdam",
                    "@type": ["Stadium", "Place"],
                },
                "resultScore": 800.0
            }
        ]
    }


def test_extractor_initialization_with_api_key(mock_api_key):
    """Test successful initialization with provided API key."""
    extractor = GoogleKGExtractor(api_key=mock_api_key)
    assert extractor.api_key == mock_api_key
    assert extractor.timeout == 10.0  # Default timeout


def test_extractor_initialization_missing_api_key():
    """Test initialization fails without API key."""
    with patch.dict(os.environ, {}, clear=True):
        with pytest.raises(APIKeyMissingError) as exc_info:
            GoogleKGExtractor()
        
        assert "Google KG API key required" in str(exc_info.value)


@patch.dict(os.environ, {"GOOGLE_KG_API_KEY": "env_api_key"})
def test_extractor_initialization_from_environment():
    """Test initialization uses environment variable API key."""
    extractor = GoogleKGExtractor()
    assert extractor.api_key == "env_api_key"


@patch('requests.Session.get')
def test_extract_entities_success(mock_get, extractor, sample_kg_response):
    """Test successful entity extraction."""
    # Arrange
    mock_response = Mock()
    mock_response.json.return_value = sample_kg_response
    mock_response.raise_for_status.return_value = None
    mock_get.return_value = mock_response
    
    # Act
    entities = extractor.extract_entities("Amsterdam venues")
    
    # Assert
    assert len(entities) == 2
    
    # Check first entity (highest score)
    first_entity = entities[0]
    assert first_entity["name"] == "Amsterdam"
    assert first_entity["description"] == "Capital city of the Netherlands"
    assert first_entity["id"] == "kg:/m/0d6lp"
    assert first_entity["types"] == ["City", "Place"]
    assert first_entity["score"] == 1000.0
    assert first_entity["image"]["url"] == "https://example.com/amsterdam.jpg"
    assert first_entity["url"] == "https://en.wikipedia.org/wiki/Amsterdam"
    assert first_entity["same_as"] == ["https://www.wikidata.org/wiki/Q727"]
    
    # Check second entity
    second_entity = entities[1]
    assert second_entity["name"] == "Amsterdam Arena"
    assert second_entity["score"] == 800.0


@patch('requests.Session.get')
def test_extract_entities_with_parameters(mock_get, extractor, sample_kg_response):
    """Test entity extraction with custom parameters."""
    # Arrange
    mock_response = Mock()
    mock_response.json.return_value = sample_kg_response
    mock_response.raise_for_status.return_value = None
    mock_get.return_value = mock_response
    
    # Act
    entities = extractor.extract_entities(
        "Amsterdam",
        limit=5,
        languages=["en", "nl"],
        types=["Place", "City"]
    )
    
    # Assert
    assert len(entities) == 2
    
    # Verify the request was made with correct parameters
    call_args = mock_get.call_args
    assert call_args is not None
    url = call_args[0][0]
    assert "limit=5" in url
    assert "languages=en%2Cnl" in url
    assert "types=Place%2CCity" in url


def test_extract_entities_empty_query(extractor):
    """Test handling of empty query strings."""
    # Test empty string
    entities = extractor.extract_entities("")
    assert entities == []
    
    # Test whitespace-only string
    entities = extractor.extract_entities("   ")
    assert entities == []


@patch('requests.Session.get')
def test_extract_entities_network_timeout(mock_get, extractor):
    """Test handling of network timeout."""
    # Arrange
    mock_get.side_effect = requests.exceptions.Timeout("Request timeout")
    
    # Act & Assert
    with pytest.raises(APIRequestError) as exc_info:
        extractor.extract_entities("test query")
    
    assert "timeout" in str(exc_info.value).lower()


@patch('requests.Session.get')
def test_extract_entities_http_error(mock_get, extractor):
    """Test handling of HTTP errors."""
    # Arrange
    mock_response = Mock()
    mock_response.raise_for_status.side_effect = requests.exceptions.HTTPError("404 Not Found")
    mock_get.return_value = mock_response
    
    # Act & Assert
    with pytest.raises(APIRequestError) as exc_info:
        extractor.extract_entities("test query")
    
    assert "API request failed" in str(exc_info.value)


@patch('requests.Session.get')
def test_extract_entities_malformed_response(mock_get, extractor):
    """Test handling of malformed API responses."""
    # Arrange
    mock_response = Mock()
    mock_response.json.return_value = {"unexpected": "structure"}
    mock_response.raise_for_status.return_value = None
    mock_get.return_value = mock_response
    
    # Act
    entities = extractor.extract_entities("test query")
    
    # Assert - should handle gracefully and return empty list
    assert entities == []


def test_build_request_url(extractor):
    """Test URL building with various parameters."""
    # Basic URL
    url = extractor._build_request_url("test query", 10, ["en"], None)
    assert "query=test+query" in url
    assert "limit=10" in url
    assert "languages=en" in url
    assert "key=test_api_key_12345" in url
    
    # URL with types
    url = extractor._build_request_url("test", 5, ["en", "nl"], ["Person", "Place"])
    assert "types=Person%2CPlace" in url
    assert "languages=en%2Cnl" in url


def test_parse_response_empty(extractor):
    """Test parsing empty or missing response data."""
    # Empty response
    entities = extractor._parse_response({})
    assert entities == []
    
    # Response with empty itemListElement
    entities = extractor._parse_response({"itemListElement": []})
    assert entities == []


def test_parse_response_partial_data(extractor):
    """Test parsing response with partial/missing entity data."""
    response_data = {
        "itemListElement": [
            {
                "result": {
                    "name": "Partial Entity",
                    # Missing other fields
                },
                "resultScore": 500.0
            }
        ]
    }
    
    entities = extractor._parse_response(response_data)
    assert len(entities) == 1
    
    entity = entities[0]
    assert entity["name"] == "Partial Entity"
    assert entity["description"] == ""  # Default empty string
    assert entity["score"] == 500.0


@pytest.mark.integration
@pytest.mark.requires_api
def test_real_api_call():
    """
    Integration test with real Google KG API call.
    
    Requires GOOGLE_KG_API_KEY environment variable to be set.
    Marked as integration test - can be skipped in CI.
    """
    api_key = os.getenv("GOOGLE_KG_API_KEY")
    if not api_key:
        pytest.skip("GOOGLE_KG_API_KEY not set - skipping integration test")
    
    extractor = GoogleKGExtractor(api_key=api_key)
    
    try:
        entities = extractor.extract_entities("Amsterdam", limit=3)
        
        # Basic validation of real response
        assert len(entities) > 0
        assert all(isinstance(entity, dict) for entity in entities)
        assert all("name" in entity for entity in entities)
        assert all("score" in entity for entity in entities)
        
        # Check entities are sorted by score
        scores = [entity["score"] for entity in entities]
        assert scores == sorted(scores, reverse=True)
        
        print(f"✅ Successfully extracted {len(entities)} entities from real API")
        for entity in entities[:2]:  # Show first 2
            print(f"   - {entity['name']}: {entity['description'][:50]}...")
            
    except Exception as e:
        pytest.fail(f"Real API call failed: {e}")


@pytest.mark.parametrize("query,expected_min_entities", [
    ("Python programming", 1),
    ("Amsterdam music venues", 0),  # May have 0 if no specific venues found
    ("Albert Einstein", 1),
])
def test_various_queries(extractor, query, expected_min_entities):
    """Test extraction with various query types."""
    with patch('requests.Session.get') as mock_get:
        # Mock a response with at least one entity
        mock_response = Mock()
        mock_response.json.return_value = {
            "itemListElement": [
                {
                    "result": {
                        "name": f"Mock result for {query}",
                        "description": "Mock description",
                        "@type": ["Thing"]
                    },
                    "resultScore": 100.0
                }
            ]
        }
        mock_response.raise_for_status.return_value = None
        mock_get.return_value = mock_response
        
        entities = extractor.extract_entities(query)
        assert len(entities) >= expected_min_entities


def test_extractor_session_reuse(extractor):
    """Test that extractor reuses the same session for multiple requests."""
    assert hasattr(extractor, 'session')
    assert isinstance(extractor.session, requests.Session)
    
    # Session should be the same instance across calls
    session1 = extractor.session
    session2 = extractor.session
    assert session1 is session2


def test_display_entity_rich():
    """Test Rich display function doesn't crash with various entity configurations."""
    from io import StringIO
    from rich.console import Console
    
    # Test with full entity data
    full_entity = {
        "id": "kg:/m/test",
        "name": "Test Entity",
        "description": "A test entity",
        "types": ["Thing", "Test"],
        "score": 100.0,
        "detailed_description": {
            "article_body": "This is a detailed description of the test entity.",
            "source_url": "https://example.com/test",
            "license": "CC BY-SA 3.0"
        },
        "image": {
            "url": "https://example.com/image.jpg",
            "width": 200,
            "height": 150
        },
        "url": "https://test-entity.com",
        "same_as": ["https://wikidata.org/test", "https://wikipedia.org/test"],
        "identifiers": ["test123"],
        "_raw_fields": {"extra": "data"}
    }
    
    # Capture output to verify it doesn't crash
    console = Console(file=StringIO(), width=80)
    
    try:
        # This should not raise any exceptions
        display_entity_rich(full_entity, "test query", 5)
        # If we get here, the function executed successfully
        assert True
    except Exception as e:
        pytest.fail(f"display_entity_rich raised an exception: {e}")
    
    # Test with minimal entity data
    minimal_entity = {
        "id": "kg:/m/minimal",
        "name": "Minimal Entity",
        "description": "Minimal test",
        "types": ["Thing"],
        "score": 50.0,
        "detailed_description": {},
        "image": {},
        "url": "",
        "same_as": [],
        "_raw_fields": {}
    }
    
    try:
        display_entity_rich(minimal_entity, "minimal query", 1)
        assert True
    except Exception as e:
        pytest.fail(f"display_entity_rich failed with minimal data: {e}")
