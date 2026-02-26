"""Tests for frontend JSON object coercion helpers."""

from __future__ import annotations

from unittest.mock import MagicMock

from local_pulse.public_runtime.utils.json_object_coercion import coerce_json_object


def test_coerce_json_object_returns_existing_dict() -> None:
    payload = {"title": "Event"}
    assert coerce_json_object(payload, field_name="search_blob") == payload


def test_coerce_json_object_parses_json_dict_string() -> None:
    result = coerce_json_object('{"title":"Event"}', field_name="search_blob")
    assert result == {"title": "Event"}


def test_coerce_json_object_returns_none_for_non_dict_json() -> None:
    assert coerce_json_object('["a"]', field_name="search_blob") is None


def test_coerce_json_object_logs_warning_on_invalid_json() -> None:
    logger = MagicMock()
    result = coerce_json_object(
        "{invalid",
        field_name="search_blob",
        record_id="poster-1",
        logger=logger,
    )

    assert result is None
    logger.warning.assert_called_once()
