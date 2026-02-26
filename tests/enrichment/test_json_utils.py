"""
Tests for JSON utility functions.

These utilities are used for LLM prompt serialization and safe JSON parsing.
"""


from local_pulse.pipeline.enrichment.utils.json_utils import (
    safe_json_loads,
    serialize_for_prompt,
    truncate_text,
)


class TestSerializeForPrompt:
    """Tests for serialize_for_prompt function."""

    def test_serialize_for_prompt_valid_dict(self) -> None:
        """Test dict serialization with proper indent formatting."""
        data = {"name": "Test Event", "date": "2025-01-15"}
        result = serialize_for_prompt(data)

        # Should be valid JSON with indent=2
        assert '"name": "Test Event"' in result
        assert '"date": "2025-01-15"' in result
        # Verify indentation
        assert "  " in result  # 2-space indent

    def test_serialize_for_prompt_empty_returns_no_data(self) -> None:
        """Verify 'No data found' is returned for None or empty data."""
        # None input
        assert serialize_for_prompt(None) == "No data found"

        # Empty dict
        assert serialize_for_prompt({}) == "No data found"

        # Empty list
        assert serialize_for_prompt([]) == "No data found"

        # Empty string
        assert serialize_for_prompt("") == "No data found"

    def test_serialize_for_prompt_nested_structure(self) -> None:
        """Test complex nested data serialization."""
        data = {
            "event": {
                "name": "Music Festival",
                "performers": [
                    {"name": "Artist A", "genre": "Rock"},
                    {"name": "Artist B", "genre": "Jazz"},
                ],
            },
            "venue": {"name": "Concert Hall", "capacity": 5000},
        }

        result = serialize_for_prompt(data)

        # Verify nested content is present
        assert "Music Festival" in result
        assert "Artist A" in result
        assert "Artist B" in result
        assert "Concert Hall" in result
        assert "5000" in result

    def test_serialize_for_prompt_custom_indent(self) -> None:
        """Test custom indentation level."""
        data = {"key": "value"}
        result = serialize_for_prompt(data, indent=4)

        # Should have 4-space indentation
        assert "    " in result

    def test_serialize_for_prompt_list_input(self) -> None:
        """Test serialization of non-empty list."""
        data = [{"id": 1}, {"id": 2}]
        result = serialize_for_prompt(data)

        assert '"id": 1' in result
        assert '"id": 2' in result

    def test_serialize_for_prompt_primitive_values(self) -> None:
        """Test serialization of primitive values."""
        # Non-empty string is serialized
        assert serialize_for_prompt("hello") == '"hello"'

        # Integer is serialized
        assert serialize_for_prompt(42) == "42"

        # Zero is falsy, should return "No data found"
        assert serialize_for_prompt(0) == "No data found"


class TestTruncateText:
    """Tests for truncate_text function."""

    def test_truncate_text_within_limit(self) -> None:
        """Text under limit should remain unchanged."""
        text = "Short text"
        result = truncate_text(text, max_chars=100)
        assert result == text

    def test_truncate_text_exceeds_limit(self) -> None:
        """Text over limit should be truncated to exact max_chars."""
        text = "This is a longer text that exceeds the limit"
        max_chars = 10
        result = truncate_text(text, max_chars=max_chars)

        assert result == "This is a "
        assert len(result) == max_chars

    def test_truncate_text_none_returns_empty(self) -> None:
        """None input should return empty string."""
        result = truncate_text(None, max_chars=100)
        assert result == ""

    def test_truncate_text_empty_string(self) -> None:
        """Empty string input should return empty string."""
        result = truncate_text("", max_chars=100)
        assert result == ""

    def test_truncate_text_exact_limit(self) -> None:
        """Text exactly at limit should remain unchanged."""
        text = "Exact"
        result = truncate_text(text, max_chars=5)
        assert result == text
        assert len(result) == 5

    def test_truncate_text_unicode(self) -> None:
        """Unicode text should be truncated correctly by character count."""
        text = "Café München"  # 12 characters
        result = truncate_text(text, max_chars=4)
        assert result == "Café"
        assert len(result) == 4


class TestSafeJsonLoads:
    """Tests for safe_json_loads function."""

    def test_safe_json_loads_valid_json_dict(self) -> None:
        """Parse valid JSON dict successfully."""
        json_str = '{"name": "Test", "value": 123}'
        result = safe_json_loads(json_str)

        assert result == {"name": "Test", "value": 123}

    def test_safe_json_loads_valid_json_list(self) -> None:
        """Parse valid JSON list successfully."""
        json_str = '[1, 2, 3, "four"]'
        result = safe_json_loads(json_str)

        assert result == [1, 2, 3, "four"]

    def test_safe_json_loads_invalid_returns_none(self) -> None:
        """Malformed JSON should return None, not raise exception."""
        invalid_json = '{"name": "Test", value: 123}'  # Missing quotes around value
        result = safe_json_loads(invalid_json)
        assert result is None

    def test_safe_json_loads_incomplete_json(self) -> None:
        """Incomplete JSON should return None."""
        incomplete = '{"name": "Test"'  # Missing closing brace
        result = safe_json_loads(incomplete)
        assert result is None

    def test_safe_json_loads_empty_string(self) -> None:
        """Empty string should return None."""
        result = safe_json_loads("")
        assert result is None

    def test_safe_json_loads_plain_text(self) -> None:
        """Plain text (not JSON) should return None."""
        result = safe_json_loads("This is not JSON")
        assert result is None

    def test_safe_json_loads_repairs_single_quotes(self) -> None:
        """Python-style dicts with single quotes should be repaired."""
        repaired = "{'name': 'Test', 'value': 123}"
        result = safe_json_loads(repaired)

        assert result == {"name": "Test", "value": 123}

    def test_safe_json_loads_repairs_python_bools(self) -> None:
        """Python-style booleans should be repaired via literal eval."""
        repaired = "{'flag': True, 'missing': None}"
        result = safe_json_loads(repaired)

        assert result == {"flag": True, "missing": None}

    def test_safe_json_loads_nested_structure(self) -> None:
        """Parse complex nested JSON successfully."""
        json_str = '{"event": {"name": "Test", "dates": ["2025-01-15", "2025-01-16"]}}'
        result = safe_json_loads(json_str)

        assert result is not None
        assert isinstance(result, dict)
        event = result["event"]
        assert isinstance(event, dict)
        assert event["name"] == "Test"
        assert len(event["dates"]) == 2

    def test_safe_json_loads_valid_primitives(self) -> None:
        """JSON primitive values (string, number, bool, null) can be parsed."""
        # These are valid JSON but don't match dict | list return type
        # The function returns dict | list | None, so primitives return correctly
        # but type checker would complain - testing actual behavior
        assert safe_json_loads('"hello"') == "hello"
        assert safe_json_loads("123") == 123
        assert safe_json_loads("true") is True
        assert safe_json_loads("null") is None
