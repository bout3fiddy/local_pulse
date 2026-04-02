"""
Test Suite for ResponseParser.

Tests JSON extraction from various LLM response formats including:
- Markdown code fences (```json ... ```)
- Plain JSON responses
- Mixed text with embedded JSON
- Edge cases: malformed JSON, empty responses

Example Usage:
    uv run pytest tests/test_response_parser.py -v
"""

import pytest

from local_pulse.pipeline.enrichment.enrichment.response_parser import (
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
        response = """```json
{
    "key": "value",
    "nested": {
        "inner": 123
    }
}
```"""
        result = parser.clean_markdown_fences(response)
        assert '"key": "value"' in result
        assert '"inner": 123' in result

    def test_short_response_not_modified(self, parser: ResponseParser) -> None:
        """Responses with fewer than 3 lines should not be modified."""
        response = "```\n```"  # Only 2 lines
        result = parser.clean_markdown_fences(response)
        # Should not strip since there's no actual content
        assert result == "```\n```"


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

    def test_prefers_fenced_object_when_noise_contains_braces(self, parser: ResponseParser) -> None:
        """Should parse fenced JSON object even when surrounding text contains invalid braces."""
        text = """Preamble with invalid braces {not_json}
```json
{"is_relevant": true, "confidence": 0.88}
```
Trailing commentary."""
        result = parser.extract_json_object(text)
        assert result is not None
        assert result["is_relevant"] is True
        assert result["confidence"] == 0.88

    def test_extracts_nested_object(self, parser: ResponseParser) -> None:
        """Should extract nested JSON object."""
        text = """{"outer": {"inner": "value"}, "list": [1, 2, 3]}"""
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

    def test_prefers_fenced_array_when_noise_contains_brackets(self, parser: ResponseParser) -> None:
        """Should parse fenced JSON array even when surrounding text contains invalid brackets."""
        text = """Preamble with invalid brackets [not_json]
```json
[{"name": "entity1"}, {"name": "entity2"}]
```
Trailing commentary."""
        result = parser.extract_json_array(text)
        assert result is not None
        assert len(result) == 2
        assert result[0]["name"] == "entity1"
        assert result[1]["name"] == "entity2"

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



class TestParseVisionResponse:
    """Tests for vision analysis response parsing."""

    def test_parses_json_in_code_block(self, parser: ResponseParser) -> None:
        """Should parse JSON from ```json ... ``` code block."""
        response = """```json
{
    "entities": [{"name": "Artist", "entity_type": "performer"}],
    "events": [{"title": "Concert"}],
    "poster_text": "Live Music Tonight"
}
```"""
        result = parser.parse_organizer_agent_response(response)
        assert len(result["entities"]) == 1
        assert result["entities"][0]["name"] == "Artist"
        assert result["events"][0]["title"] == "Concert"

    def test_parses_json_in_plain_code_block(self, parser: ResponseParser) -> None:
        """Should parse JSON from ``` ... ``` code block without json specifier."""
        response = """```
{
    "entities": [],
    "events": [{"title": "Workshop"}]
}
```"""
        result = parser.parse_organizer_agent_response(response)
        assert result["events"][0]["title"] == "Workshop"

    def test_parses_raw_json(self, parser: ResponseParser) -> None:
        """Should parse raw JSON without code blocks."""
        response = '{"entities": [], "events": [], "poster_text": "Test"}'
        result = parser.parse_organizer_agent_response(response)
        assert result["poster_text"] == "Test"

    def test_vision_response_auto_repairs_shapes(self, parser: ResponseParser) -> None:
        """Should normalize vision payload to expected shapes."""
        response = '{"poster_text": 123, "events": {"title": "Show"}}'
        result = parser.parse_organizer_agent_response(response)
        assert result["poster_text"] == "123"
        assert isinstance(result["events"], list)
        assert result["events"][0]["title"] == "Show"
        assert isinstance(result["vision_context"], dict)

    def test_parses_json_with_preamble_text(self, parser: ResponseParser) -> None:
        """Should extract JSON from response with LLM preamble text."""
        response = """Here is my analysis of the poster:

```json
{
    "entities": [{"name": "DJ Set", "entity_type": "performer"}],
    "events": [{"title": "Club Night", "date": "2024-12-31"}]
}
```

This is a typical club event poster."""
        result = parser.parse_organizer_agent_response(response)
        assert result["entities"][0]["name"] == "DJ Set"
        assert result["events"][0]["date"] == "2024-12-31"

    def test_raises_error_for_no_json(self, parser: ResponseParser) -> None:
        """Should raise ResponseParseError when no JSON found."""
        response = "I cannot analyze this image as it does not appear to be an event poster."
        with pytest.raises(ResponseParseError, match="No JSON found"):
            parser.parse_organizer_agent_response(response)

    def test_raises_error_for_malformed_json(self, parser: ResponseParser) -> None:
        """Should raise ResponseParseError for invalid JSON."""
        # Malformed JSON with complete braces but invalid content
        response = '```json\n{"entities": [1,2,], "invalid": true,}\n```'
        with pytest.raises(ResponseParseError, match="Invalid JSON"):
            parser.parse_organizer_agent_response(response)

    def test_handles_nested_json_structure(self, parser: ResponseParser) -> None:
        """Should handle complex nested vision response."""
        response = """```json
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
```"""
        result = parser.parse_organizer_agent_response(response)
        assert result["entities"][0]["confidence"] == 0.95
        assert result["events"][0]["price"]["amount"] == 25.00
        assert "outdoor" in result["vision_context"]["atmosphere_tags"]


class TestRealWorldLLMResponses:
    """Tests using realistic LLM response formats encountered in production."""

    def test_extract_json_no_json_plain_text(self, parser: ResponseParser) -> None:
        """Should return None when response contains no JSON (plain text)."""
        text = "This is a completely normal sentence with no JSON whatsoever."
        result = parser.extract_json_object(text)
        assert result is None

    def test_extract_json_no_json_only_brackets(self, parser: ResponseParser) -> None:
        """Should return None when response has only square brackets (array, not object)."""
        text = "Here are the results: [1, 2, 3] - just numbers."
        result = parser.extract_json_object(text)
        # extract_json_object looks for {}, not []
        assert result is None

    def test_extract_json_malformed_missing_closing_brace(self, parser: ResponseParser) -> None:
        """Should return None for JSON missing closing brace."""
        text = '{"key": "value", "nested": {"inner": "data"'
        result = parser.extract_json_object(text)
        assert result is None

    def test_extract_json_repairs_trailing_comma(self, parser: ResponseParser) -> None:
        """Trailing commas should be repaired via safe parsing."""
        text = '{"key": "value", "items": [1, 2, 3,],}'
        result = parser.extract_json_object(text)
        assert result is not None
        assert result["key"] == "value"

    def test_extract_json_malformed_unquoted_key(self, parser: ResponseParser) -> None:
        """Should return None for JSON with unquoted keys."""
        text = '{key: "value", other: 123}'
        result = parser.extract_json_object(text)
        assert result is None

    def test_extract_json_multiple_objects_greedy_match_fails(self, parser: ResponseParser) -> None:
        """Greedy regex matches from first { to last }, creating invalid JSON."""
        text = 'First: {"id": 1} Second: {"id": 2}'
        result = parser.extract_json_object(text)
        assert result is None

    def test_extract_json_embedded_in_prose_beginning(self, parser: ResponseParser) -> None:
        """Should extract JSON embedded at beginning of prose."""
        text = '{"status": "success", "count": 42} The analysis shows positive results.'
        result = parser.extract_json_object(text)
        assert result is not None
        assert result["status"] == "success"
        assert result["count"] == 42

    def test_extract_json_embedded_in_prose_middle(self, parser: ResponseParser) -> None:
        """Should extract JSON embedded in middle of prose."""
        text = 'After careful analysis, the result is: {"confidence": 0.95, "match": true} which indicates high certainty.'
        result = parser.extract_json_object(text)
        assert result is not None
        assert result["confidence"] == 0.95
        assert result["match"] is True

    def test_extract_json_embedded_in_prose_end(self, parser: ResponseParser) -> None:
        """Should extract JSON embedded at end of prose."""
        text = 'Based on my analysis of the data, I conclude: {"verdict": "approved", "score": 87}'
        result = parser.extract_json_object(text)
        assert result is not None
        assert result["verdict"] == "approved"
        assert result["score"] == 87

    def test_extract_json_array_no_json_plain_text(self, parser: ResponseParser) -> None:
        """Should return None when no JSON array in plain text."""
        text = "This text has no arrays or JSON content at all."
        result = parser.extract_json_array(text)
        assert result is None

    def test_extract_json_array_only_object(self, parser: ResponseParser) -> None:
        """Should return None when text contains object but no array."""
        text = '{"key": "value", "number": 123}'
        result = parser.extract_json_array(text)
        # extract_json_array looks for [], not {}
        assert result is None

    def test_extract_json_array_malformed_unclosed(self, parser: ResponseParser) -> None:
        """Should return None for malformed array with unclosed bracket."""
        text = '[{"id": 1}, {"id": 2}'
        result = parser.extract_json_array(text)
        assert result is None

    def test_extract_json_array_multiple_greedy_match_fails(self, parser: ResponseParser) -> None:
        """Greedy regex matches from first [ to last ], creating invalid JSON."""
        text = 'First: [{"a": 1}] Second: [{"b": 2}]'
        result = parser.extract_json_array(text)
        assert result is None

    def test_extract_json_array_embedded_in_prose(self, parser: ResponseParser) -> None:
        """Should extract JSON array embedded in prose."""
        text = 'The entities found are: [{"name": "Artist", "type": "performer"}] along with venue data.'
        result = parser.extract_json_array(text)
        assert result is not None
        assert len(result) == 1
        assert result[0]["name"] == "Artist"
