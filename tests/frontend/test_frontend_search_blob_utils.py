"""Tests for frontend search blob utilities."""

from datetime import datetime
from types import SimpleNamespace
from zoneinfo import ZoneInfo

import pytest

from local_pulse.public_runtime.utils import search_blob as search_blob_utils

UTC = ZoneInfo("UTC")


def test_deduplicate_datetimes_by_date_keeps_earliest() -> None:
    dt1 = datetime(2024, 1, 1, 12, 0, tzinfo=UTC)
    dt2 = datetime(2024, 1, 1, 9, 0, tzinfo=UTC)
    dt3 = datetime(2024, 1, 2, 10, 0, tzinfo=UTC)

    result = search_blob_utils.deduplicate_datetimes_by_date([dt1, dt2, None, dt3])

    assert result == [dt2, dt3]


def test_deduplicate_datetimes_by_date_handles_object_with_fields() -> None:
    obj = SimpleNamespace(year=2024, month=1, day=3)
    result = search_blob_utils.deduplicate_datetimes_by_date([obj])

    assert result == [obj]


def test_safe_int_converts_inputs() -> None:
    assert search_blob_utils.safe_int(None, default=5) == 5
    assert search_blob_utils.safe_int(3) == 3
    assert search_blob_utils.safe_int(3.9) == 3
    assert search_blob_utils.safe_int(" 4 ") == 4
    assert search_blob_utils.safe_int("3.7") == 3
    assert search_blob_utils.safe_int("", default=2) == 2
    assert search_blob_utils.safe_int("abc", default=7) == 7
    assert search_blob_utils.safe_int({}, default=9) == 9


def test_get_search_blob_list_filters_values() -> None:
    blob = {"tags": ["one", "", None, 3, "two"]}
    assert search_blob_utils.get_search_blob_list(blob, "tags") == ["one", "two"]


def test_extract_event_type_returns_string() -> None:
    blob = {"event_type": "concert"}
    assert search_blob_utils.extract_event_type(blob) == "concert"


def test_extract_event_type_returns_none_when_missing() -> None:
    assert search_blob_utils.extract_event_type({}) is None


def test_extract_event_type_returns_none_for_empty_string() -> None:
    blob = {"event_type": ""}
    assert search_blob_utils.extract_event_type(blob) is None


def test_extract_event_type_returns_none_for_non_string() -> None:
    blob = {"event_type": 42}
    assert search_blob_utils.extract_event_type(blob) is None


def test_extract_event_type_ignores_type_tags() -> None:
    """type_tags fallback was removed; only event_type is used."""
    blob = {"type_tags": ["festival"]}
    assert search_blob_utils.extract_event_type(blob) is None


def test_extract_tags_prefers_tags_key() -> None:
    blob = {"tags": ["late", "night"], "vibe_tags": ["warm"]}
    assert search_blob_utils.extract_tags(blob) == ["late", "night"]


def test_extract_tags_falls_back_to_category_keys() -> None:
    blob = {"vibe_tags": ["warm"], "mood_tags": ["warm", "chill"]}
    assert search_blob_utils.extract_tags(blob) == ["warm", "chill"]


def test_extract_tags_returns_empty_when_nothing() -> None:
    assert search_blob_utils.extract_tags({}) == []


def test_extract_tags_backward_compat_alias() -> None:
    """extract_atmosphere_tags still works as a backward-compat alias."""
    blob = {"tags": ["electronic"]}
    assert search_blob_utils.extract_atmosphere_tags(blob) == ["electronic"]


def test_extract_search_blob_fields_normalizes_artists() -> None:
    blob = {"title": "Show", "artists": ["A", "B"], "tags": ["rock"]}
    fields = search_blob_utils.extract_search_blob_fields(blob)

    assert fields["title"] == "Show"
    assert fields["performers"] == ["A", "B"]
    assert fields["tags"] == ["rock"]


def test_extract_search_blob_fields_falls_back_to_participants() -> None:
    blob = {"title": "Talk", "participants": ["Speaker A", "Host B"]}
    fields = search_blob_utils.extract_search_blob_fields(blob)

    assert fields["performers"] == ["Speaker A", "Host B"]


def test_parse_event_datetime_handles_zulu(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(search_blob_utils.settings, "default_timezone", "UTC", raising=False)
    search_blob_utils.get_default_tz.cache_clear()

    result = search_blob_utils.parse_event_datetime({"event_datetime": "2024-01-01T10:00:00Z"})

    assert result is not None
    assert result.tzinfo is not None


def test_parse_event_datetime_returns_none_for_invalid() -> None:
    assert search_blob_utils.parse_event_datetime({"event_datetime": "bad"}) is None


def test_parse_event_datetimes_deduplicates_and_sorts(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(search_blob_utils.settings, "default_timezone", "UTC", raising=False)
    search_blob_utils.get_default_tz.cache_clear()

    blob = {
        "event_datetimes": [
            "2024-01-02T10:00:00+00:00",
            "2024-01-02T08:00:00+00:00",
            "2024-01-03T09:00:00+00:00",
        ]
    }

    result = search_blob_utils.parse_event_datetimes(blob)

    assert result is not None
    assert len(result) == 2
    assert result[0].date().isoformat() == "2024-01-02"
    assert result[1].date().isoformat() == "2024-01-03"


def test_parse_event_datetimes_handles_zulu_suffix(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(search_blob_utils.settings, "default_timezone", "UTC", raising=False)
    search_blob_utils.get_default_tz.cache_clear()

    blob = {
        "event_datetimes": [
            "2024-01-02T10:00:00Z",
            "2024-01-03T09:00:00Z",
        ]
    }

    result = search_blob_utils.parse_event_datetimes(blob)

    assert result is not None
    assert [value.isoformat() for value in result] == [
        "2024-01-02T10:00:00+00:00",
        "2024-01-03T09:00:00+00:00",
    ]


def test_parse_event_datetimes_returns_none_for_non_list() -> None:
    assert search_blob_utils.parse_event_datetimes({"event_datetimes": "2024-01-02T10:00:00Z"}) is None


def test_parse_event_datetimes_returns_none_when_empty() -> None:
    assert search_blob_utils.parse_event_datetimes({"event_datetimes": []}) is None
