from __future__ import annotations

from apps.agentic_gateway.util.jsonio import parse_optional_string_list


def test_parse_optional_string_list_empty_string() -> None:
    assert parse_optional_string_list("") is None
    assert parse_optional_string_list("   ") is None


def test_parse_optional_string_list_csv() -> None:
    assert parse_optional_string_list("a, b,,c") == ["a", "b", "c"]
