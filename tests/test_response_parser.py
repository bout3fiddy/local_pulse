"""
Test Suite for ResponseParser.

Tests JSON extraction from various LLM response formats including:
- Markdown code fences (```json ... ```)
- Plain JSON responses
- Mixed text with embedded JSON
- Edge cases: malformed JSON, empty responses

Example Usage:
    poetry run pytest tests/test_response_parser.py -v
"""

import pytest

from apps.enrichment.enrichment.response_parser import (
    ResponseParseError,
    ResponseParser,
)


@pytest.fixture
def parser() -> ResponseParser:
    """Create ResponseParser instance."""
    return ResponseParser()


class TestCleanMarkdownFences:
    """Tests for markdown fence removal."""

    def test_removes_json_code_fence(self, parser: ResponseParser) -> None:
        """Should remove ```json ... ``` fences."""
        response = '```json\n{"key": "value"}\n```'
        result = parser.clean_markdown_fences(response)
        assert result == '{"key": "value"}'

    def test_removes_plain_code_fence(self, parser: ResponseParser) -> None:
        """Should remove ``` ... ``` fences without language specifier."""
        response = '```\n{"key": "value"}\n```'
        result = parser.clean_markdown_fences(response)
        assert result == '{"key": "value"}'

    def test_preserves_json_without_fences(self, parser: ResponseParser) -> None:
        """Should preserve JSON that has no code fences."""
        response = '{"key": "value"}'
        result = parser.clean_markdown_fences(response)
        assert result == '{"key": "value"}'

    def test_strips_whitespace(self, parser: ResponseParser) -> None:
        """Should strip leading/trailing whitespace."""
        response = '  \n{"key": "value"}\n  '
        result = parser.clean_markdown_fences(response)
        assert result == '{"key": "value"}'

    def test_multiline_json_in_fence(self, parser: ResponseParser) -> None:
        """Should handle multiline JSON in code fences."""
        response = '''```json
{
    "key": "value",
    "nested": {
        "inner": 123
    }
}
```'''
        result = parser.clean_markdown_fences(response)
        assert '"key": "value"' in result
        assert '"inner": 123' in result

    def test_short_response_not_modified(self, parser: ResponseParser) -> None:
        """Responses with fewer than 3 lines should not be modified."""
        response = '```\n```'  # Only 2 lines
        result = parser.clean_markdown_fences(response)
        # Should not strip since there's no actual content
        assert result == '```\n```'


class TestExtractJsonObject:
    """Tests for JSON object extraction."""

    def test_extracts_simple_object(self, parser: ResponseParser) -> None:
        """Should extract simple JSON object."""
        text = '{"is_relevant": true, "confidence": 0.95}'
        result = parser.extract_json_object(text)
        assert result is not None
        assert result["is_relevant"] is True
        assert result["confidence"] == 0.95

    def test_extracts_object_from_mixed_text(self, parser: ResponseParser) -> None:
        """Should extract JSON object from surrounding text."""
        text = 'Here is the analysis: {"is_relevant": true} That was my answer.'
        result = parser.extract_json_object(text)
        assert result is not None
        assert result["is_relevant"] is True

    def test_extracts_nested_object(self, parser: ResponseParser) -> None:
        """Should extract nested JSON object."""
        text = '''{"outer": {"inner": "value"}, "list": [1, 2, 3]}'''
        result = parser.extract_json_object(text)
        assert result is not None
        assert result["outer"]["inner"] == "value"
        assert result["list"] == [1, 2, 3]

    def test_returns_none_for_no_json(self, parser: ResponseParser) -> None:
        """Should return None when no JSON object found."""
        text = "This is just plain text with no JSON."
        result = parser.extract_json_object(text)
        assert result is None

    def test_returns_none_for_malformed_json(self, parser: ResponseParser) -> None:
        """Should return None for malformed JSON."""
        text = '{"key": "value", missing_quote: true}'
        result = parser.extract_json_object(text)
        assert result is None

    def test_extracts_object_with_special_characters(self, parser: ResponseParser) -> None:
        """Should handle JSON with special characters in strings."""
        text = '{"description": "A band from \\"The City\\" with special chars: é, ñ"}'
        result = parser.extract_json_object(text)
        assert result is not None
        assert "The City" in result["description"]


class TestExtractJsonArray:
    """Tests for JSON array extraction."""

    def test_extracts_simple_array(self, parser: ResponseParser) -> None:
        """Should extract simple JSON array."""
        text = '[{"index": 0, "is_relevant": true}, {"index": 1, "is_relevant": false}]'
        result = parser.extract_json_array(text)
        assert result is not None
        assert len(result) == 2
        assert result[0]["is_relevant"] is True
        assert result[1]["is_relevant"] is False

    def test_extracts_array_from_mixed_text(self, parser: ResponseParser) -> None:
        """Should extract JSON array from surrounding text."""
        text = 'The results are: [{"name": "entity1"}, {"name": "entity2"}] End of results.'
        result = parser.extract_json_array(text)
        assert result is not None
        assert len(result) == 2
        assert result[0]["name"] == "entity1"

    def test_returns_none_for_no_array(self, parser: ResponseParser) -> None:
        """Should return None when no JSON array found."""
        text = '{"key": "value"}'  # Object, not array
        result = parser.extract_json_array(text)
        assert result is None

    def test_returns_none_for_malformed_array(self, parser: ResponseParser) -> None:
        """Should return None for malformed JSON array."""
        text = '[{"key": "value"}, {missing bracket'
        result = parser.extract_json_array(text)
        assert result is None


class TestParseConsolidationResponse:
    """Tests for single entity consolidation response parsing."""

    def test_parses_valid_response(self, parser: ResponseParser) -> None:
        """Should parse valid consolidation response."""
        response = '''```json
{
    "is_relevant": true,
    "confidence": 0.85,
    "consolidated_description": "A punk rock band from Amsterdam.",
    "key_facts": ["Founded in 2010", "Three albums"],
    "filtered_data": {"spotify": {"url": "https://spotify.com/artist/123"}},
    "domain_match": "music"
}
```'''
        result = parser.parse_consolidation_response(response, "Test Entity")
        assert result["is_relevant"] is True
        assert result["confidence"] == 0.85
        assert "punk rock" in result["consolidated_description"]

    def test_raises_error_for_no_json(self, parser: ResponseParser) -> None:
        """Should raise ResponseParseError when no JSON found."""
        response = "This is not a valid JSON response at all."
        with pytest.raises(ResponseParseError, match="No JSON found"):
            parser.parse_consolidation_response(response, "Test Entity")

    def test_handles_response_without_fences(self, parser: ResponseParser) -> None:
        """Should parse response without code fences."""
        response = '{"is_relevant": false, "rejection_reason": "Wrong domain"}'
        result = parser.parse_consolidation_response(response, "Test Entity")
        assert result["is_relevant"] is False


class TestParseBatchConsolidationResponse:
    """Tests for batch consolidation response parsing."""

    def test_parses_batch_response(self, parser: ResponseParser) -> None:
        """Should parse batch consolidation response and merge with originals."""
        response = '''```json
[
    {"index": 0, "is_relevant": true, "confidence": 0.9},
    {"index": 1, "is_relevant": false, "rejection_reason": "Wrong domain"}
]
```'''
        original_entities = [
            {"name": "Entity A", "entity_type": "performer"},
            {"name": "Entity B", "entity_type": "venue"},
        ]
        result = parser.parse_batch_consolidation_response(response, original_entities)

        assert len(result) == 2
        # Check merge: original fields preserved
        assert result[0]["name"] == "Entity A"
        assert result[0]["entity_type"] == "performer"
        # Check merge: new fields added
        assert result[0]["is_relevant"] is True
        assert result[0]["confidence"] == 0.9
        # Check second entity
        assert result[1]["name"] == "Entity B"
        assert result[1]["is_relevant"] is False

    def test_raises_error_for_no_array(self, parser: ResponseParser) -> None:
        """Should raise ResponseParseError when no JSON array found."""
        response = '{"single": "object"}'  # Object instead of array
        with pytest.raises(ResponseParseError, match="No JSON array found"):
            parser.parse_batch_consolidation_response(response, [])

    def test_handles_invalid_indices(self, parser: ResponseParser) -> None:
        """Should skip entities with invalid indices."""
        response = '[{"index": 0, "is_relevant": true}, {"index": 99, "is_relevant": true}]'
        original_entities = [{"name": "Entity A"}]
        result = parser.parse_batch_consolidation_response(response, original_entities)

        # Only index 0 is valid
        assert len(result) == 1
        assert result[0]["name"] == "Entity A"

    def test_handles_missing_index(self, parser: ResponseParser) -> None:
        """Should skip entities without index field."""
        response = '[{"is_relevant": true}]'  # No index field
        original_entities = [{"name": "Entity A"}]
        result = parser.parse_batch_consolidation_response(response, original_entities)

        # Entity without valid index is skipped
        assert len(result) == 0


class TestParseVisionResponse:
    """Tests for vision analysis response parsing."""

    def test_parses_json_in_code_block(self, parser: ResponseParser) -> None:
        """Should parse JSON from ```json ... ``` code block."""
        response = '''```json
{
    "entities": [{"name": "Artist", "entity_type": "performer"}],
    "events": [{"title": "Concert"}],
    "poster_text": "Live Music Tonight"
}
```'''
        result = parser.parse_vision_response(response)
        assert len(result["entities"]) == 1
        assert result["entities"][0]["name"] == "Artist"
        assert result["events"][0]["title"] == "Concert"

    def test_parses_json_in_plain_code_block(self, parser: ResponseParser) -> None:
        """Should parse JSON from ``` ... ``` code block without json specifier."""
        response = '''```
{
    "entities": [],
    "events": [{"title": "Workshop"}]
}
```'''
        result = parser.parse_vision_response(response)
        assert result["events"][0]["title"] == "Workshop"

    def test_parses_raw_json(self, parser: ResponseParser) -> None:
        """Should parse raw JSON without code blocks."""
        response = '{"entities": [], "events": [], "poster_text": "Test"}'
        result = parser.parse_vision_response(response)
        assert result["poster_text"] == "Test"

    def test_parses_json_with_preamble_text(self, parser: ResponseParser) -> None:
        """Should extract JSON from response with LLM preamble text."""
        response = '''Here is my analysis of the poster:

```json
{
    "entities": [{"name": "DJ Set", "entity_type": "performer"}],
    "events": [{"title": "Club Night", "date": "2024-12-31"}]
}
```

This is a typical club event poster.'''
        result = parser.parse_vision_response(response)
        assert result["entities"][0]["name"] == "DJ Set"
        assert result["events"][0]["date"] == "2024-12-31"

    def test_raises_error_for_no_json(self, parser: ResponseParser) -> None:
        """Should raise ResponseParseError when no JSON found."""
        response = "I cannot analyze this image as it does not appear to be an event poster."
        with pytest.raises(ResponseParseError, match="No JSON found"):
            parser.parse_vision_response(response)

    def test_raises_error_for_malformed_json(self, parser: ResponseParser) -> None:
        """Should raise ResponseParseError for invalid JSON."""
        # Malformed JSON with complete braces but invalid content
        response = '```json\n{"entities": [1,2,], "invalid": true,}\n```'
        with pytest.raises(ResponseParseError, match="Invalid JSON"):
            parser.parse_vision_response(response)

    def test_handles_nested_json_structure(self, parser: ResponseParser) -> None:
        """Should handle complex nested vision response."""
        response = '''```json
{
    "entities": [
        {
            "name": "The Band",
            "entity_type": "performer",
            "confidence": 0.95,
            "insights": "Headlining act"
        }
    ],
    "events": [
        {
            "title": "Summer Festival",
            "date": "2024-07-15",
            "location": "City Park",
            "price": {"amount": 25.00, "currency": "EUR"}
        }
    ],
    "vision_context": {
        "overall_theme": "Music festival",
        "event_type": "music_festival",
        "atmosphere_tags": ["outdoor", "summer", "lively"]
    }
}
```'''
        result = parser.parse_vision_response(response)
        assert result["entities"][0]["confidence"] == 0.95
        assert result["events"][0]["price"]["amount"] == 25.00
        assert "outdoor" in result["vision_context"]["atmosphere_tags"]


class TestRealWorldLLMResponses:
    """Tests using realistic LLM response formats encountered in production."""

    def test_llm_response_with_preamble(self, parser: ResponseParser) -> None:
        """Should extract JSON from response with LLM preamble text."""
        response = '''Based on my analysis of the enrichment data, here is the consolidated result:

```json
{
    "is_relevant": true,
    "confidence": 0.92,
    "consolidated_description": "An electronic music duo known for ambient techno.",
    "key_facts": ["Active since 2015", "Released on Kompakt Records"],
    "filtered_data": {
        "spotify": {"url": "https://open.spotify.com/artist/abc123", "genres": ["techno", "ambient"]}
    },
    "domain_match": "music"
}
```

I hope this helps with your enrichment process!'''

        result = parser.parse_consolidation_response(response, "Test Artist")
        assert result["is_relevant"] is True
        assert result["confidence"] == 0.92
        assert "ambient techno" in result["consolidated_description"]

    def test_llm_response_with_unicode(self, parser: ResponseParser) -> None:
        """Should handle responses with unicode characters."""
        response = '''```json
{
    "is_relevant": true,
    "consolidated_description": "Café de la Música - a venue in São Paulo known for música brasileira."
}
```'''
        result = parser.parse_consolidation_response(response, "Café de la Música")
        assert result["is_relevant"] is True
        assert "São Paulo" in result["consolidated_description"]

    def test_batch_response_with_empty_entities(self, parser: ResponseParser) -> None:
        """Should handle batch response where some entities are filtered out."""
        response = '''```json
[
    {
        "index": 0,
        "is_relevant": true,
        "confidence": 0.88,
        "consolidated_description": "A jazz trio from Rotterdam.",
        "filtered_data": {}
    },
    {
        "index": 1,
        "is_relevant": false,
        "rejection_reason": "This appears to be a chemical compound, not a musical entity."
    }
]
```'''
        original_entities = [
            {"name": "Jazz Trio", "entity_type": "performer"},
            {"name": "Chemical Name", "entity_type": "performer"},
        ]
        result = parser.parse_batch_consolidation_response(response, original_entities)

        assert len(result) == 2
        assert result[0]["is_relevant"] is True
        assert result[1]["is_relevant"] is False
        assert "chemical" in result[1]["rejection_reason"].lower()
