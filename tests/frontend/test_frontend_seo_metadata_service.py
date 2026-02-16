"""Tests for frontend SEO metadata helpers."""

from __future__ import annotations

import os
from datetime import datetime, timezone

TEST_SUPABASE_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("SUPABASE_DATABASE_URL", TEST_SUPABASE_DATABASE_URL)

from apps.frontend.models import Event, EventDetail, Poster
from apps.frontend.services.seo_metadata_service import build_event_page_metadata


def _build_event_detail(*, performers: list[str] | None) -> EventDetail:
    return EventDetail(
        poster=Poster(
            poster_id="poster-1",
            file_path="posters/one.jpg",
            status="compiled",
            poster_text="Poster text",
        ),
        event=Event(
            event_id="event-1",
            title="Test Event",
            description="Test description",
            event_datetime=datetime(2026, 1, 1, 20, 0, tzinfo=timezone.utc),
            location="Amsterdam, Netherlands",
            performers=performers,
        ),
        performers=[],
        venue=None,
        poster_url="https://cdn.test/poster.jpg",
        poster_media=[],
    )


def test_build_event_page_metadata_filters_blank_performer_names() -> None:
    metadata = build_event_page_metadata(
        _build_event_detail(performers=[" ", "\t", "  Artist One  ", "Artist Two"])
    )

    assert metadata["performers"] == ["Artist One", "Artist Two"]
