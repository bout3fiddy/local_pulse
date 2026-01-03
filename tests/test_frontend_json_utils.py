"""Tests for frontend JSON utilities."""

from apps.frontend.utils.json_utils import flatten_url_list, parse_json_field

VALID_TITLE_JSON = '{"title": "Event"}'
EMPTY_DICT_JSON = "{}"
NULL_JSON = "null"
EMPTY_LIST_JSON = "[]"
NESTED_URL_LIST = [["https://example.com/a"], ["https://example.com/b"]]
FLAT_URL_LIST = ["https://example.com/a", "https://example.com/b"]


def test_parse_json_field_returns_none_on_invalid_json() -> None:
    assert parse_json_field("{invalid") is None


def test_parse_json_field_returns_dict_on_valid_json() -> None:
    assert parse_json_field(VALID_TITLE_JSON) == {"title": "Event"}


def test_parse_json_field_returns_none_for_empty_dict_string() -> None:
    assert parse_json_field(EMPTY_DICT_JSON) is None


def test_parse_json_field_returns_none_for_null_string() -> None:
    assert parse_json_field(NULL_JSON) is None


def test_parse_json_field_returns_none_for_empty_list_string() -> None:
    assert parse_json_field(EMPTY_LIST_JSON) is None


def test_parse_json_field_returns_none_for_empty_dict_values() -> None:
    assert parse_json_field({"title": ""}) is None


def test_parse_json_field_returns_input_dict_when_values_present() -> None:
    assert parse_json_field({"title": "Event"}) == {"title": "Event"}


def test_parse_json_field_returns_none_for_empty_list() -> None:
    assert parse_json_field([]) is None


def test_parse_json_field_returns_list_when_list_present() -> None:
    assert parse_json_field(["a", "b"]) == ["a", "b"]


def test_flatten_url_list_returns_none_for_empty_value() -> None:
    assert flatten_url_list(None) is None


def test_flatten_url_list_flattens_nested_lists() -> None:
    assert flatten_url_list(NESTED_URL_LIST) == FLAT_URL_LIST


def test_flatten_url_list_returns_flat_list_for_simple_list() -> None:
    assert flatten_url_list(FLAT_URL_LIST) == FLAT_URL_LIST


def test_flatten_url_list_parses_json_list_string() -> None:
    assert flatten_url_list(FLAT_URL_LIST) == FLAT_URL_LIST
    assert flatten_url_list('["https://example.com/a"]') == ["https://example.com/a"]


def test_flatten_url_list_returns_none_for_non_list_json() -> None:
    assert flatten_url_list('{"url": "https://example.com"}') is None
