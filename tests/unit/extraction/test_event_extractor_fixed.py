"""
Unit Tests for Fixed Event Extractor

Purpose:
    Tests the EventExtractor component in isolation with proper field mapping
    and error handling functionality.

Test Coverage:
    - Field mapping compatibility between old and new formats
    - Pattern fallback functionality
    - Error recovery mechanisms
    - OpenRouter provider integration

Critical Test Cases:
    - test_field_mapping_ensures_compatibility
    - test_pattern_fallback_works_without_llm
    - test_error_recovery_provides_minimal_result
    - test_search_strings_generation

Navigation Guide:
    1. Mock fixtures for dependencies
    2. Test successful extraction paths
    3. Test fallback and error conditions
    4. Test field mapping compatibility
"""

import json
import pytest
from unittest.mock import AsyncMock, Mock, patch

from de_onderbuik_v4.core.extraction.event_extractor import EventExtractor, EventSchema
from de_onderbuik_v4.core.contracts.extraction import ExtractionMode, ExtractionStatus
from de_onderbuik_v4.core.providers.openrouter_provider import ModelUnavailableError


@pytest.fixture
def mock_openrouter_response():
    """Mock successful OpenRouter API response."""
    return {
        "content": json.dumps({
            "event_name": "Jazz Night at Blue Note",
            "venue_name": "Blue Note",
            "venue_address": "131 W 3rd St, New York, NY",
            "date": "2024-03-22",
            "time": "21:00",
            "price": 25.0,
            "artists": ["Miles Davis Tribute Band"],
            "genre": "Jazz",
            "description": "An evening of classic jazz"
        }),
        "model": "google/gemini-2.5-flash-lite",
        "usage": {"total_tokens": 150},
        "raw_response": {}
    }


class TestEventExtractor:
    """Test EventExtractor functionality."""

    @pytest.mark.asyncio
    async def test_field_mapping_ensures_compatibility(self, mock_openrouter_response):
        """
        CRITICAL TEST: Ensures ExtractionResult has both direct fields 
        AND event_data dict for compatibility.
        """
        with patch('de_onderbuik_v4.core.extraction.event_extractor.OpenRouterProvider') as mock_provider:
            # Setup mock
            mock_instance = Mock()
            mock_instance.call_llm = AsyncMock(return_value=mock_openrouter_response)
            mock_provider.return_value = mock_instance

            extractor = EventExtractor()
            
            content = "Jazz Night at Blue Note, March 22, 21:00, €25"
            result = await extractor.extract(
                content=content,
                mode=ExtractionMode.TEXT_SEMANTIC
            )

            # Test 1: Direct fields populated (backward compatibility)
            assert result.event_name == "Jazz Night at Blue Note"
            assert result.venue_name == "Blue Note"
            assert result.date == "2024-03-22"
            assert result.time == "21:00"
            assert result.description == "An evening of classic jazz"

            # Test 2: event_data dict populated (new format)
            assert result.event_data["event_name"] == "Jazz Night at Blue Note"
            assert result.event_data["venue_name"] == "Blue Note"
            assert result.event_data["date"] == "2024-03-22"
            assert result.event_data["time"] == "21:00"
            assert result.event_data["price"] == 25.0
            assert result.event_data["artists"] == ["Miles Davis Tribute Band"]
            assert result.event_data["genre"] == "Jazz"

            # Test 3: Cross-compatibility (both should match)
            assert result.event_name == result.event_data["event_name"]
            assert result.venue_name == result.event_data["venue_name"]
            assert result.date == result.event_data["date"]
            assert result.time == result.event_data["time"]

            # Test 4: Narrative generated for search
            assert result.narrative is not None
            assert "Jazz Night at Blue Note" in result.narrative
            assert "Blue Note" in result.narrative

            # Test 5: Search strings generated for enrichment
            assert result.search_strings is not None
            assert "venue" in result.search_strings
            assert "event" in result.search_strings
            assert "entity" in result.search_strings

    @pytest.mark.asyncio
    async def test_pattern_fallback_works_without_llm(self):
        """Test pattern extraction when LLM is unavailable."""
        with patch('de_onderbuik_v4.core.extraction.event_extractor.OpenRouterProvider') as mock_provider:
            # Mock LLM unavailability
            mock_instance = Mock()
            mock_instance.call_llm = AsyncMock(side_effect=ModelUnavailableError("Model down"))
            mock_provider.return_value = mock_instance

            extractor = EventExtractor()
            
            content = "Concert at Paradiso on March 22, €30"
            result = await extractor.extract(
                content=content,
                mode=ExtractionMode.TEXT_SEMANTIC
            )

            # Should use pattern fallback
            assert result.model_used == "pattern_fallback"
            assert result.confidence == 0.5  # Lower confidence
            assert result.estimated_cost_usd == 0.0  # Free fallback
            assert result.status == ExtractionStatus.PARTIAL_SUCCESS

            # Should extract basic information
            assert result.event_name is not None
            assert result.event_data["event_name"] is not None

    @pytest.mark.asyncio
    async def test_error_recovery_provides_minimal_result(self):
        """Test error recovery when everything fails."""
        with patch('de_onderbuik_v4.core.extraction.event_extractor.OpenRouterProvider') as mock_provider:
            # Mock complete failure
            mock_instance = Mock()
            mock_instance.call_llm = AsyncMock(side_effect=Exception("Complete failure"))
            mock_provider.return_value = mock_instance

            extractor = EventExtractor()
            
            content = "Some event content"
            result = await extractor.extract(
                content=content,
                mode=ExtractionMode.TEXT_SEMANTIC
            )

            # Should still return a result
            assert result is not None
            assert result.model_used == "pattern_fallback"
            assert result.confidence <= 0.5
            
            # Should have minimal data
            assert result.event_name is not None
            assert result.event_data is not None

    @pytest.mark.asyncio
    async def test_search_strings_generation(self, mock_openrouter_response):
        """Test search string generation for enrichment."""
        with patch('de_onderbuik_v4.core.extraction.event_extractor.OpenRouterProvider') as mock_provider:
            mock_instance = Mock()
            mock_instance.call_llm = AsyncMock(return_value=mock_openrouter_response)
            mock_provider.return_value = mock_instance

            extractor = EventExtractor()
            
            content = "Jazz Night at Blue Note"
            result = await extractor.extract(
                content=content,
                mode=ExtractionMode.TEXT_SEMANTIC
            )

            # Should generate search strings
            search_strings = result.search_strings
            assert search_strings is not None

            # Venue search strings
            assert "venue" in search_strings
            assert search_strings["venue"]["primary"] == "Blue Note"
            assert len(search_strings["venue"]["alternates"]) <= 2

            # Event search strings
            assert "event" in search_strings
            assert search_strings["event"]["primary"] == "Jazz Night at Blue Note"

            # Entity search strings
            assert "entity" in search_strings
            assert search_strings["entity"]["primary"] is not None

    @pytest.mark.asyncio
    async def test_malformed_json_recovery(self):
        """Test recovery from malformed LLM JSON response."""
        with patch('de_onderbuik_v4.core.extraction.event_extractor.OpenRouterProvider') as mock_provider:
            # Mock malformed JSON response
            mock_instance = Mock()
            mock_instance.call_llm = AsyncMock(return_value={
                "content": '{"event_name": "Test Event", "invalid": json}',  # Malformed JSON
                "model": "test_model",
                "usage": {"total_tokens": 50}
            })
            mock_provider.return_value = mock_instance

            extractor = EventExtractor()
            
            content = "Test event"
            result = await extractor.extract(
                content=content,
                mode=ExtractionMode.TEXT_SEMANTIC
            )

            # Should recover gracefully
            assert result is not None
            assert result.event_name is not None
            assert result.event_data is not None

    def test_price_parsing(self):
        """Test price parsing functionality."""
        extractor = EventExtractor()

        # Test valid prices
        assert extractor._parse_price("€25") == 25.0
        assert extractor._parse_price("$30.50") == 30.5
        assert extractor._parse_price("25,50") == 25.5

        # Test invalid prices
        assert extractor._parse_price("free") is None
        assert extractor._parse_price("") is None
        assert extractor._parse_price(None) is None

    def test_keyword_extraction_for_search_strings(self):
        """Test search string generation logic."""
        extractor = EventExtractor()

        # Test with full event data
        event_data = EventSchema(
            event_name="Jazz Night",
            venue_name="Blue Note",
            artists=["Miles Davis Band", "John Coltrane Tribute"]
        )

        search_strings = extractor._generate_search_strings(event_data)

        assert search_strings["venue"]["primary"] == "Blue Note"
        assert search_strings["event"]["primary"] == "Jazz Night"
        assert search_strings["entity"]["primary"] == "Miles Davis Band"

        # Should limit alternates to 2
        assert len(search_strings["venue"]["alternates"]) <= 2
        assert len(search_strings["event"]["alternates"]) <= 2

    @pytest.mark.asyncio
    async def test_health_check(self):
        """Test health check functionality."""
        with patch('de_onderbuik_v4.core.extraction.event_extractor.OpenRouterProvider') as mock_provider:
            mock_instance = Mock()
            mock_instance.get_stats = Mock(return_value={
                "circuit_breaker_state": "closed",
                "total_cost_usd": 0.05
            })
            mock_provider.return_value = mock_instance

            extractor = EventExtractor()
            health = await extractor.health_check()

            assert health["event_extractor"] == "healthy"
            assert health["provider"] == "healthy"
            assert "total_cost_usd" in health

    @pytest.mark.asyncio
    async def test_vision_mode_selection(self, mock_openrouter_response):
        """Test that vision mode selects correct model type."""
        with patch('de_onderbuik_v4.core.extraction.event_extractor.OpenRouterProvider') as mock_provider:
            mock_instance = Mock()
            mock_instance.call_llm = AsyncMock(return_value=mock_openrouter_response)
            mock_provider.return_value = mock_instance

            extractor = EventExtractor()
            
            # Test vision mode
            await extractor.extract(
                content="base64_image_data",
                mode=ExtractionMode.POSTER_VISION
            )

            # Should call with vision model
            call_args = mock_instance.call_llm.call_args
            assert call_args[1]["model_type"] == "vision"

            # Test text mode
            await extractor.extract(
                content="text content",
                mode=ExtractionMode.TEXT_SEMANTIC
            )

            # Should call with text model
            call_args = mock_instance.call_llm.call_args
            assert call_args[1]["model_type"] == "text"
