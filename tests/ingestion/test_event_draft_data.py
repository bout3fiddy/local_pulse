"""Unit tests for the EventDraftData Pydantic model."""

from datetime import datetime, timedelta, timezone

import pytest
from pydantic import ValidationError

from local_pulse.ingestion.core.event_draft_data import (
    DateRange,
    EmbedUrl,
    EventDraftData,
    Pricing,
)


def _start() -> datetime:
    return datetime(2026, 5, 21, 20, 0, tzinfo=timezone.utc)


def test_minimal_valid_payload() -> None:
    data = EventDraftData(
        title="Omar Souleyman",
        venue_name="Melkweg",
        event_datetime_ranges=[DateRange(start=_start())],
    )
    assert data.title == "Omar Souleyman"
    assert data.primary_start() == _start()
    assert data.all_starts() == [_start()]
    assert data.is_cancelled is False


def test_rejects_missing_title() -> None:
    with pytest.raises(ValidationError):
        EventDraftData(
            title="",
            venue_name="Melkweg",
        )


def test_rejects_missing_venue() -> None:
    with pytest.raises(ValidationError):
        EventDraftData(
            title="Show",
            venue_name="",
        )


def test_date_range_rejects_stop_before_start() -> None:
    start = _start()
    with pytest.raises(ValidationError):
        DateRange(start=start, stop=start - timedelta(hours=1))


def test_date_range_accepts_stop_equal_to_start() -> None:
    start = _start()
    span = DateRange(start=start, stop=start)
    assert span.stop == start


def test_embed_url_rejects_unknown_platform() -> None:
    with pytest.raises(ValidationError):
        EmbedUrl(url="https://twitter.com/foo", platform="twitter")  # type: ignore[arg-type]


def test_embed_url_accepts_known_platforms() -> None:
    for platform in ("spotify", "youtube", "soundcloud"):
        embed = EmbedUrl(url="https://example.com", platform=platform)  # type: ignore[arg-type]
        assert embed.platform == platform


def test_pricing_amount_must_be_non_negative() -> None:
    with pytest.raises(ValidationError):
        Pricing(amount=-1)


def test_event_type_normalized_to_lowercase() -> None:
    data = EventDraftData(
        title="Show",
        venue_name="Tivoli",
        event_type="  CONCERT  ",
    )
    assert data.event_type == "concert"


def test_safety_text_blob_concatenates_text_fields() -> None:
    data = EventDraftData(
        title="Title",
        venue_name="Venue",
        description="Hook paragraph",
        description_paragraphs=["First body para", "Second body para"],
        performers=["Artist A", "Artist B"],
        lineup_text="Special note",
        tags=["jazz", "fusion"],
        event_type="concert",
    )
    blob = data.safety_text_blob()
    for needle in (
        "Title",
        "Hook paragraph",
        "First body para",
        "Second body para",
        "Artist A",
        "Special note",
        "jazz",
        "concert",
    ):
        assert needle in blob


def test_performers_dedupe_case_insensitive() -> None:
    data = EventDraftData(
        title="Show",
        venue_name="Venue",
        performers=["Artist", "artist", "ARTIST", "Other"],
    )
    assert data.performers == ["Artist", "Other"]


def test_description_paragraphs_strip_and_drop_empty() -> None:
    data = EventDraftData(
        title="Show",
        venue_name="Venue",
        description_paragraphs=["  Para one  ", "", "Para two"],
    )
    assert data.description_paragraphs == ["Para one", "Para two"]
