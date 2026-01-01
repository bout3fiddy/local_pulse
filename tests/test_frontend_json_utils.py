"""Tests for frontend JSON utilities."""

from apps.frontend.utils.json_utils import parse_json_field


def test_parse_json_field_returns_none_on_invalid_json() -> None:
    assert parse_json_field("{invalid") is None


def test_parse_json_field_returns_dict_on_valid_json() -> None:
    assert parse_json_field('{"title": "Event"}') == {"title": "Event"}
