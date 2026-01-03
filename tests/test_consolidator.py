"""
Tests for EnrichmentConsolidator class.

Tests the strategy-driven LLM consolidation of multi-provider enrichment results.
"""

import json
import re
from collections.abc import Awaitable
from typing import Any, cast
from unittest.mock import AsyncMock, Mock

import pytest

from apps.enrichment.enrichment.consolidator import EnrichmentConsolidator
from apps.enrichment.enrichment.consolidation_prompt_template import (
    BATCH_PROMPT_TEMPLATE,
    SINGLE_ENTITY_PROMPT_TEMPLATE,
)
from apps.enrichment.enrichment.response_parser import ResponseParseError

EXPECTED_CONFIDENCE_RELEVANT = 0.92
EXPECTED_CALL_COUNT_WITH_FALLBACK = 2

# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def mock_openrouter_client() -> Mock:
    """Create a mock OpenRouter client."""
    mock = Mock()
    mock.generate_text_async = AsyncMock(return_value="")
    return mock


@pytest.fixture
def mock_response_parser() -> Mock:
    """Create a mock response parser."""
    return Mock()


@pytest.fixture
def consolidator(
    mock_openrouter_client: Mock, mock_response_parser: Mock
) -> EnrichmentConsolidator:
    """Create an EnrichmentConsolidator with mocked dependencies."""
    return EnrichmentConsolidator(
        openrouter_client=mock_openrouter_client,
        response_parser=mock_response_parser,
    )


@pytest.fixture
def sample_vision_context() -> dict[str, Any]:
    """Sample vision context from vision analysis."""
    return {
        "overall_theme": "Underground electronic music event",
        "event_type": "music",
        "atmosphere_tags": ["energetic", "dark", "underground"],
        "genre_hints": ["techno", "house"],
        "movement_tags": ["rave culture"],
        "art_style_tags": ["minimalist"],
    }


@pytest.fixture
def sample_raw_enrichment() -> dict[str, Any]:
    """Sample raw enrichment results from providers."""
    return {
        "spotify": {
            "artist_name": "Test Artist",
            "url": "https://open.spotify.com/artist/123",
            "genres": ["techno", "electronic"],
            "followers": 50000,
            "popularity": 65,
            "top_tracks": [{"name": "Track One", "url": "https://open.spotify.com/track/1"}],
        },
        "web_search": {
            "results": [
                {
                    "title": "Test Artist - Official Site",
                    "url": "https://testartist.com",
                    "snippet": "Test Artist is a Berlin-based techno DJ.",
                }
            ]
        },
        "google_places": None,
    }


@pytest.fixture
def sample_entity() -> dict[str, Any]:
    """Sample entity with enrichment data."""
    return {
        "name": "Test Artist",
        "entity_type": "performer",
        "confidence": 0.95,
        "insights": "Headlining performer",
        "raw_enrichment_results": {
            "spotify": {
                "artist_name": "Test Artist",
                "url": "https://open.spotify.com/artist/123",
                "genres": ["techno"],
                "followers": 50000,
            },
            "web_search": {"results": []},
        },
    }


@pytest.fixture
def relevant_consolidation_result() -> dict[str, Any]:
    """Sample successful consolidation result."""
    return {
        "is_relevant": True,
        "confidence": 0.92,
        "consolidated_description": "Test Artist is a Berlin-based techno DJ known for dark, driving rhythms.",
        "key_facts": ["Berlin-based", "techno DJ", "50k followers on Spotify"],
        "filtered_data": {
            "spotify": {
                "url": "https://open.spotify.com/artist/123",
                "genres": ["techno", "electronic"],
                "followers": 50000,
            },
            "social_media": {"website": "https://testartist.com"},
        },
        "rejection_reason": None,
        "domain_match": "music",
    }


@pytest.fixture
def irrelevant_consolidation_result() -> dict[str, Any]:
    """Sample rejected consolidation result (wrong domain)."""
    return {
        "is_relevant": False,
        "confidence": 0.3,
        "consolidated_description": "",
        "key_facts": [],
        "filtered_data": {},
        "rejection_reason": "Data is about a chemical compound, not a music performer",
        "domain_match": "wrong_domain",
    }


# =============================================================================
# consolidate_enrichment Tests
# =============================================================================


async def test_consolidate_enrichment_returns_relevant_entity(
    consolidator: EnrichmentConsolidator,
    mock_openrouter_client: Mock,
    mock_response_parser: Mock,
    sample_vision_context: dict[str, Any],
    sample_raw_enrichment: dict[str, Any],
    relevant_consolidation_result: dict[str, Any],
) -> None:
    """Test that consolidate_enrichment returns properly structured relevant entity."""
    # Arrange
    mock_openrouter_client.generate_text_async.return_value = json.dumps(
        relevant_consolidation_result
    )
    mock_response_parser.parse_consolidation_response.return_value = relevant_consolidation_result

    # Act
    result = await cast(
        Awaitable[dict[str, Any]],
        consolidator.consolidate_enrichment(
            entity_name="Test Artist",
            entity_type="performer",
            entity_confidence=0.95,
            vision_context=sample_vision_context,
            raw_enrichment_results={},
            poster_text="TEST",
            context_document="",
        ),
    )

    # Assert
    assert result["is_relevant"] is True
    assert result["confidence"] == EXPECTED_CONFIDENCE_RELEVANT
    assert "consolidated_description" in result
    assert result["domain_match"] == "music"
    mock_openrouter_client.generate_text_async.assert_called_once()


async def test_consolidate_enrichment_rejects_wrong_domain(
    consolidator: EnrichmentConsolidator,
    mock_openrouter_client: Mock,
    mock_response_parser: Mock,
    sample_vision_context: dict[str, Any],
    irrelevant_consolidation_result: dict[str, Any],
) -> None:
    """Test that consolidate_enrichment correctly rejects wrong-domain data."""
    # Arrange
    wrong_domain_enrichment: dict[str, Any] = {
        "spotify": None,
        "web_search": {
            "results": [
                {
                    "title": "PFAS - Polyfluoroalkyl Substances",
                    "url": "https://epa.gov/pfas",
                    "snippet": "PFAS are synthetic chemicals used in manufacturing.",
                }
            ]
        },
        "google_places": None,
    }
    mock_openrouter_client.generate_text_async.return_value = json.dumps(
        irrelevant_consolidation_result
    )
    mock_response_parser.parse_consolidation_response.return_value = irrelevant_consolidation_result

    # Act
    result = await cast(
        Awaitable[dict[str, Any]],
        consolidator.consolidate_enrichment(
            entity_name="PFAS",
            entity_type="performer",
            entity_confidence=0.7,
            vision_context=sample_vision_context,
            raw_enrichment_results=wrong_domain_enrichment,
            poster_text="PFAS LIVE AT CLUB",
            context_document="",
        ),
    )

    # Assert
    assert result["is_relevant"] is False
    assert result["domain_match"] == "wrong_domain"
    assert "chemical" in str(result["rejection_reason"]).lower()


async def test_consolidate_enrichment_validates_spotify_name_match(
    consolidator: EnrichmentConsolidator,
    mock_openrouter_client: Mock,
    mock_response_parser: Mock,
    sample_vision_context: dict[str, Any],
) -> None:
    """Test that consolidate_enrichment rejects mismatched Spotify artist names."""
    # Arrange
    mismatched_enrichment = {
        "spotify": {
            "artist_name": "Completely Different Artist",
            "url": "https://open.spotify.com/artist/wrong",
            "genres": ["pop"],
            "followers": 1000000,
        },
        "web_search": {"results": []},
        "google_places": None,
    }
    spotify_rejected_result = {
        "is_relevant": True,
        "confidence": 0.75,
        "consolidated_description": "Local underground DJ.",
        "key_facts": ["Underground DJ"],
        "filtered_data": {
            "spotify": None,  # Spotify data excluded due to name mismatch
            "social_media": {},
        },
        "rejection_reason": None,
        "domain_match": "music",
    }
    mock_openrouter_client.generate_text_async.return_value = json.dumps(spotify_rejected_result)
    mock_response_parser.parse_consolidation_response.return_value = spotify_rejected_result

    # Act
    result = await cast(
        Awaitable[dict[str, Any]],
        consolidator.consolidate_enrichment(
            entity_name="Local DJ",
            entity_type="performer",
            entity_confidence=0.85,
            vision_context=sample_vision_context,
            raw_enrichment_results=mismatched_enrichment,
            poster_text="LOCAL DJ",
            context_document="",
        ),
    )

    # Assert
    assert result["is_relevant"] is True  # Entity can still be relevant
    assert result["filtered_data"]["spotify"] is None  # But Spotify should be excluded


# =============================================================================
# consolidate_and_screen_batch Tests
# =============================================================================


async def test_consolidate_and_screen_batch_filters_irrelevant(
    consolidator: EnrichmentConsolidator,
    mock_openrouter_client: Mock,
    mock_response_parser: Mock,
    sample_vision_context: dict[str, Any],
) -> None:
    """Test that batch consolidation filters out irrelevant entities."""
    # Arrange
    entities = [
        {
            "name": "Valid Artist",
            "entity_type": "performer",
            "confidence": 0.95,
            "raw_enrichment_results": {"spotify": {"genres": ["techno"]}},
        },
        {
            "name": "Invalid Entity",
            "entity_type": "performer",
            "confidence": 0.5,
            "raw_enrichment_results": {"spotify": None},
        },
    ]
    events = [{"title": "Test Event", "description": "A music event", "location": "Berlin"}]

    batch_response = [
        {
            "index": 0,
            "is_relevant": True,
            "confidence": 0.9,
            "consolidated_description": "Valid Artist description",
            "key_facts": ["fact1"],
            "filtered_data": {},
            "domain_match": "music",
        },
        {
            "index": 1,
            "is_relevant": False,
            "confidence": 0.2,
            "consolidated_description": "",
            "key_facts": [],
            "filtered_data": {},
            "rejection_reason": "Not a musical entity",
            "domain_match": "wrong_domain",
        },
    ]

    mock_openrouter_client.generate_text_async.return_value = json.dumps(batch_response)

    # Mock parse_batch_consolidation_response to return merged entities
    def mock_parse_batch(
        response: str, original_entities: list[dict[str, Any]]
    ) -> list[dict[str, Any]]:
        parsed = json.loads(response)
        result: list[dict[str, Any]] = []
        for item in parsed:
            idx = item.get("index")
            if idx is not None and 0 <= idx < len(original_entities):
                merged = {**original_entities[idx], **item}
                result.append(merged)
        return result

    mock_response_parser.parse_batch_consolidation_response.side_effect = mock_parse_batch

    # Act
    result = await cast(
        Awaitable[list[dict[str, Any]]],
        consolidator.consolidate_and_screen_batch(
            entities=entities,
            vision_context=sample_vision_context,
            events=events,
            poster_text="MUSIC FESTIVAL",
            context_document="",
        ),
    )

    # Assert
    assert len(result) == 1  # Only the relevant entity
    assert result[0]["name"] == "Valid Artist"
    assert result[0]["is_relevant"] is True


async def test_consolidate_and_screen_batch_empty_entities(
    consolidator: EnrichmentConsolidator,
    sample_vision_context: dict[str, Any],
) -> None:
    """Test that batch consolidation returns empty list for empty input."""
    # Act
    result = await cast(
        Awaitable[list[dict[str, Any]]],
        consolidator.consolidate_and_screen_batch(
            entities=[],
            vision_context=sample_vision_context,
            events=[],
            poster_text="",
            context_document="",
        ),
    )

    # Assert
    assert result == []


# =============================================================================
# Fallback and Error Handling Tests
# =============================================================================


async def test_consolidate_fallback_on_llm_failure(
    consolidator: EnrichmentConsolidator,
    mock_openrouter_client: Mock,
    sample_vision_context: dict[str, Any],
    sample_raw_enrichment: dict[str, Any],
) -> None:
    """Test that consolidation falls back gracefully when LLM call fails."""
    mock_openrouter_client.generate_text_async.side_effect = Exception("API timeout")

    # Act
    result = await cast(
        Awaitable[dict[str, Any]],
        consolidator.consolidate_enrichment(
            entity_name="Test Artist",
            entity_type="performer",
            entity_confidence=0.95,
            vision_context=sample_vision_context,
            raw_enrichment_results=sample_raw_enrichment,
            poster_text="TEST",
            context_document="",
        ),
    )

    # Assert - should return error fallback structure
    assert result["is_relevant"] is False
    assert result["confidence"] == 0.0
    assert "API timeout" in result["rejection_reason"]
    assert result["domain_match"] == "error"


async def test_consolidate_fallback_on_parse_error(
    consolidator: EnrichmentConsolidator,
    mock_openrouter_client: Mock,
    mock_response_parser: Mock,
    sample_vision_context: dict[str, Any],
    sample_raw_enrichment: dict[str, Any],
) -> None:
    """Test that consolidation falls back when response parsing fails."""
    # Arrange
    mock_openrouter_client.generate_text_async.return_value = "invalid response"
    mock_response_parser.parse_consolidation_response.side_effect = ResponseParseError(
        "No JSON found"
    )

    # Act
    result = await cast(
        Awaitable[dict[str, Any]],
        consolidator.consolidate_enrichment(
            entity_name="Test Artist",
            entity_type="performer",
            entity_confidence=0.95,
            vision_context=sample_vision_context,
            raw_enrichment_results=sample_raw_enrichment,
            poster_text="TEST",
            context_document="",
        ),
    )

    # Assert
    assert result["is_relevant"] is False
    assert "No JSON found" in result["rejection_reason"]


def test_error_fallback_returns_not_relevant(
    consolidator: EnrichmentConsolidator,
) -> None:
    """Test that _error_fallback returns properly structured not-relevant result."""
    # Act
    result = consolidator._error_fallback(
        _entity_name="Test Entity",
        _raw_results={},
        error_msg="Test error message",
    )

    # Assert
    assert result == {
        "is_relevant": False,
        "confidence": 0.0,
        "consolidated_description": "",
        "key_facts": [],
        "filtered_data": {},
        "rejection_reason": "Consolidation failed: Test error message",
        "domain_match": "error",
    }


# =============================================================================
# Batch Fallback Tests
# =============================================================================


async def test_batch_consolidation_falls_back_to_individual_on_error(
    consolidator: EnrichmentConsolidator,
    mock_openrouter_client: Mock,
    mock_response_parser: Mock,
    sample_vision_context: dict[str, Any],
) -> None:
    """Test that batch consolidation falls back to individual processing on error."""
    # Arrange
    entities = [
        {
            "name": "Artist One",
            "entity_type": "performer",
            "confidence": 0.9,
            "raw_enrichment_results": {"spotify": {"genres": ["techno"]}},
        },
    ]
    events = [{"title": "Event", "description": "Desc", "location": "Berlin"}]

    # First call (batch) fails, second call (individual fallback) succeeds
    call_count = [0]

    def generate_text_async_side_effect(*_args: object, **_kwargs: object) -> str:
        call_count[0] += 1
        if call_count[0] == 1:
            raise Exception("Batch processing failed")
        # Individual fallback call
        return json.dumps(
            {
                "is_relevant": True,
                "confidence": 0.85,
                "consolidated_description": "Artist One description",
                "key_facts": [],
                "filtered_data": {},
                "domain_match": "music",
            }
        )

    mock_openrouter_client.generate_text_async.side_effect = generate_text_async_side_effect

    # Setup parser for individual fallback
    mock_response_parser.parse_consolidation_response.return_value = {
        "is_relevant": True,
        "confidence": 0.85,
        "consolidated_description": "Artist One description",
        "key_facts": [],
        "filtered_data": {},
        "domain_match": "music",
    }

    # Act
    result = await cast(
        Awaitable[list[dict[str, Any]]],
        consolidator.consolidate_and_screen_batch(
            entities=entities,
            vision_context=sample_vision_context,
            events=events,
            poster_text="TEST",
            context_document="",
        ),
    )

    assert len(result) == 1
    assert result[0]["is_relevant"] is True
    assert call_count[0] == EXPECTED_CALL_COUNT_WITH_FALLBACK


# =============================================================================
# Edge Cases
# =============================================================================


async def test_consolidate_enrichment_with_empty_raw_results(
    consolidator: EnrichmentConsolidator,
    mock_openrouter_client: Mock,
    mock_response_parser: Mock,
    sample_vision_context: dict[str, Any],
) -> None:
    """Test consolidation handles empty enrichment results gracefully."""
    # Arrange
    empty_result = {
        "is_relevant": False,
        "confidence": 0.1,
        "consolidated_description": "",
        "key_facts": [],
        "filtered_data": {},
        "rejection_reason": "No enrichment data available",
        "domain_match": "unknown",
    }
    mock_openrouter_client.generate_text_async.return_value = json.dumps(empty_result)
    mock_response_parser.parse_consolidation_response.return_value = empty_result

    # Act
    result = await cast(
        Awaitable[dict[str, Any]],
        consolidator.consolidate_enrichment(
            entity_name="Test Artist",
            entity_type="performer",
            entity_confidence=0.95,
            vision_context=sample_vision_context,
            raw_enrichment_results={},
            poster_text="TEST",
            context_document="",
        ),
    )

    # Assert
    assert result["is_relevant"] is False
    assert result["filtered_data"] == {}


async def test_consolidate_enrichment_with_minimal_vision_context(
    consolidator: EnrichmentConsolidator,
    mock_openrouter_client: Mock,
    mock_response_parser: Mock,
    relevant_consolidation_result: dict[str, Any],
) -> None:
    """Test consolidation works with minimal vision context."""
    # Arrange
    minimal_context = {}  # Empty context
    mock_openrouter_client.generate_text_async.return_value = json.dumps(
        relevant_consolidation_result
    )
    mock_response_parser.parse_consolidation_response.return_value = relevant_consolidation_result

    # Act
    result = await cast(
        Awaitable[dict[str, Any]],
        consolidator.consolidate_enrichment(
            entity_name="Artist",
            entity_type="performer",
            entity_confidence=0.9,
            vision_context=minimal_context,
            raw_enrichment_results={"spotify": {"genres": ["rock"]}},
            poster_text="",
            context_document="",
        ),
    )

    # Assert
    assert result["is_relevant"] is True
    mock_openrouter_client.generate_text_async.assert_called_once()


# =============================================================================
# Prompt Template Parity Tests
# =============================================================================


def _extract_json_example_from_template(template: str) -> dict[str, Any] | list[Any]:
    """Extract the JSON example from a prompt template.

    Finds the last JSON block in the template (the example response format).
    """
    # Find all JSON-like blocks (starting with { or [)
    # Look for the filtered_data example specifically
    json_pattern = r'(\{[^{}]*"filtered_data"[^{}]*\{[\s\S]*?\}\s*\})'
    matches = re.findall(json_pattern, template, re.MULTILINE)

    if not matches:
        # Try to find array format for batch template
        array_pattern = r'\[\s*\{[\s\S]*?"filtered_data"[\s\S]*?\}\s*\]'
        matches = re.findall(array_pattern, template, re.MULTILINE)

    if not matches:
        raise ValueError("Could not find JSON example in template")

    # Get the last match (the example response)
    json_str = matches[-1]

    # Clean up for parsing - replace true/false with Python booleans
    json_str = json_str.replace("true/false", "true")
    json_str = json_str.replace("0.0-1.0", "0.5")

    return json.loads(json_str)


def _get_filtered_data_fields(template: str) -> dict[str, set[str]]:
    """Extract the fields from filtered_data in a template's JSON example.

    Returns a dict mapping section name to set of field names.
    e.g., {"spotify": {"url", "genres", "followers"}, "social_media": {"website"}}
    """
    # Use regex to extract the filtered_data section more reliably
    # This handles the JSON-like structure in the prompt

    fields: dict[str, set[str]] = {}

    # Extract spotify fields
    spotify_pattern = r'"spotify":\s*\{([^}]+)\}'
    spotify_match = re.search(spotify_pattern, template)
    if spotify_match:
        spotify_content = spotify_match.group(1)
        # Extract field names (keys before colons)
        field_names = re.findall(r'"(\w+)":', spotify_content)
        fields["spotify"] = set(field_names)

    # Extract social_media fields
    social_pattern = r'"social_media":\s*\{([^}]+)\}'
    social_match = re.search(social_pattern, template)
    if social_match:
        social_content = social_match.group(1)
        field_names = re.findall(r'"(\w+)":', social_content)
        fields["social_media"] = set(field_names)

    # Extract google_places fields
    places_pattern = r'"google_places":\s*\{([^}]+)\}'
    places_match = re.search(places_pattern, template)
    if places_match:
        places_content = places_match.group(1)
        field_names = re.findall(r'"(\w+)":', places_content)
        fields["google_places"] = set(field_names)

    return fields


class TestPromptTemplateParity:
    """Tests to ensure SINGLE and BATCH prompt templates have consistent field examples.

    This test class verifies the fix for the bug where BATCH_PROMPT_TEMPLATE
    had a minimal filtered_data example that caused LLMs to return incomplete
    enrichment data compared to SINGLE_ENTITY_PROMPT_TEMPLATE.
    """

    def test_batch_template_has_spotify_genres(self) -> None:
        """Batch template example includes spotify.genres field."""
        fields = _get_filtered_data_fields(BATCH_PROMPT_TEMPLATE)
        assert "spotify" in fields, "Batch template missing spotify section"
        assert "genres" in fields["spotify"], (
            "Batch template missing spotify.genres - LLM may not return genre data"
        )

    def test_batch_template_has_spotify_followers(self) -> None:
        """Batch template example includes spotify.followers field."""
        fields = _get_filtered_data_fields(BATCH_PROMPT_TEMPLATE)
        assert "followers" in fields["spotify"], (
            "Batch template missing spotify.followers - LLM may not return follower count"
        )

    def test_batch_template_has_spotify_top_tracks(self) -> None:
        """Batch template example includes spotify.top_tracks field."""
        fields = _get_filtered_data_fields(BATCH_PROMPT_TEMPLATE)
        assert "top_tracks" in fields["spotify"], (
            "Batch template missing spotify.top_tracks - LLM may not return track data"
        )

    def test_batch_template_has_social_media_instagram(self) -> None:
        """Batch template example includes social_media.instagram field."""
        fields = _get_filtered_data_fields(BATCH_PROMPT_TEMPLATE)
        assert "social_media" in fields, "Batch template missing social_media section"
        assert "instagram" in fields["social_media"], (
            "Batch template missing social_media.instagram - LLM may not return Instagram URL"
        )

    def test_batch_template_has_social_media_facebook(self) -> None:
        """Batch template example includes social_media.facebook field."""
        fields = _get_filtered_data_fields(BATCH_PROMPT_TEMPLATE)
        assert "facebook" in fields["social_media"], (
            "Batch template missing social_media.facebook - LLM may not return Facebook URL"
        )

    def test_batch_template_has_google_places_section(self) -> None:
        """Batch template example includes google_places section."""
        fields = _get_filtered_data_fields(BATCH_PROMPT_TEMPLATE)
        assert "google_places" in fields, (
            "Batch template missing google_places section - LLM may not return venue data"
        )

    def test_batch_template_has_google_places_core_fields(self) -> None:
        """Batch template example includes core google_places fields."""
        fields = _get_filtered_data_fields(BATCH_PROMPT_TEMPLATE)
        expected_fields = {"name", "address", "website", "rating"}
        missing = expected_fields - fields.get("google_places", set())
        assert not missing, f"Batch template missing google_places fields: {missing}"

    def test_templates_have_matching_spotify_fields(self) -> None:
        """Single and Batch templates have the same spotify fields in examples.

        This is the key parity test - ensures batch processing returns the same
        enrichment data structure as single-entity processing.
        """
        single_fields = _get_filtered_data_fields(SINGLE_ENTITY_PROMPT_TEMPLATE)
        batch_fields = _get_filtered_data_fields(BATCH_PROMPT_TEMPLATE)

        single_spotify = single_fields.get("spotify", set())
        batch_spotify = batch_fields.get("spotify", set())

        # Batch should have at least the fields that single has
        missing_in_batch = single_spotify - batch_spotify
        assert not missing_in_batch, (
            f"Batch template missing spotify fields that single template has: {missing_in_batch}. "
            "This causes incomplete enrichment data in batch processing."
        )

    def test_templates_have_matching_social_media_fields(self) -> None:
        """Single and Batch templates have the same social_media fields in examples."""
        single_fields = _get_filtered_data_fields(SINGLE_ENTITY_PROMPT_TEMPLATE)
        batch_fields = _get_filtered_data_fields(BATCH_PROMPT_TEMPLATE)

        single_social = single_fields.get("social_media", set())
        batch_social = batch_fields.get("social_media", set())

        missing_in_batch = single_social - batch_social
        assert not missing_in_batch, (
            f"Batch template missing social_media fields: {missing_in_batch}"
        )

    def test_templates_have_matching_google_places_fields(self) -> None:
        """Single and Batch templates have the same google_places fields in examples."""
        single_fields = _get_filtered_data_fields(SINGLE_ENTITY_PROMPT_TEMPLATE)
        batch_fields = _get_filtered_data_fields(BATCH_PROMPT_TEMPLATE)

        single_places = single_fields.get("google_places", set())
        batch_places = batch_fields.get("google_places", set())

        missing_in_batch = single_places - batch_places
        assert not missing_in_batch, (
            f"Batch template missing google_places fields: {missing_in_batch}"
        )
