"""Tests for frontend database accessors."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from apps.frontend.database import Database


@pytest.mark.asyncio
async def test_get_all_events_filters_city_and_genre() -> None:
    db = Database()
    db.pool = MagicMock()
    db._visual_test_mode = False

    event_queries = MagicMock()
    event_queries.fetch_event_rows = AsyncMock(return_value=[])
    db._event_queries = event_queries
    db._poster_repo = MagicMock()
    db._like_repo = MagicMock()
    db._profile_repo = MagicMock()
    db._consent_repo = MagicMock()
    db._search_telemetry_repo = MagicMock()

    await db.get_all_events(
        limit=3,
        offset=5,
        city=" Amsterdam ",
        event_type="Music",
        genre="Techno, Jazz ",
        venue=" Paradiso ",
    )

    kwargs = event_queries.fetch_event_rows.await_args.kwargs
    assert kwargs["limit"] == 3
    assert kwargs["offset"] == 5
    assert kwargs["city"] == "amsterdam"
    assert kwargs["event_type"] == "music"
    assert kwargs["venue"] == "paradiso"
    assert kwargs["genre_tags"] == ["techno", "jazz"]


@pytest.mark.asyncio
async def test_get_all_events_skips_missing_titles() -> None:
    db = Database()
    db.pool = MagicMock()
    db._visual_test_mode = False

    rows = [
        {"poster_id": "1", "file_path": "storage/posters/one.jpg", "search_blob": {}},
        {
            "poster_id": "2",
            "file_path": "storage/posters/two.jpg",
            "search_blob": {"title": "Valid Event", "venue_city": "Amsterdam"},
        },
    ]

    event_queries = MagicMock()
    event_queries.fetch_event_rows = AsyncMock(return_value=rows)
    db._event_queries = event_queries
    db._poster_repo = MagicMock()
    db._like_repo = MagicMock()
    db._profile_repo = MagicMock()
    db._consent_repo = MagicMock()
    db._search_telemetry_repo = MagicMock()

    events = await db.get_all_events()

    assert len(events) == 1
    assert events[0].poster_id == "2"


@pytest.mark.asyncio
async def test_get_event_by_slug_matches_exact_slug() -> None:
    db = Database()
    db.pool = MagicMock()
    db._visual_test_mode = False

    row = {
        "poster_id": "poster-1",
        "file_path": "storage/posters/one.jpg",
        "search_blob": {"title": "Cool Show", "venue_city": "Amsterdam"},
    }

    event_queries = MagicMock()
    event_queries.fetch_by_poster_prefix = AsyncMock(return_value=None)
    event_queries.fetch_slug_candidates = AsyncMock(return_value=[row])
    db._event_queries = event_queries
    db._poster_repo = MagicMock()
    db._like_repo = MagicMock()
    db._profile_repo = MagicMock()
    db._consent_repo = MagicMock()
    db._search_telemetry_repo = MagicMock()

    detail = MagicMock()
    db.get_event_detail = AsyncMock(return_value=detail)

    result = await db.get_event_by_slug("amsterdam", "cool-show")

    assert result == detail


@pytest.mark.asyncio
async def test_get_event_by_slug_handles_collision_suffix() -> None:
    db = Database()
    db.pool = MagicMock()
    db._visual_test_mode = False

    row = {
        "poster_id": "poster-2",
        "file_path": "storage/posters/two.jpg",
        "search_blob": {"title": "Cool Show", "venue_city": "Amsterdam"},
    }

    event_queries = MagicMock()
    event_queries.fetch_by_poster_prefix = AsyncMock(return_value=row)
    event_queries.fetch_slug_candidates = AsyncMock(return_value=[])
    db._event_queries = event_queries
    db._poster_repo = MagicMock()
    db._like_repo = MagicMock()
    db._profile_repo = MagicMock()
    db._consent_repo = MagicMock()
    db._search_telemetry_repo = MagicMock()

    detail = MagicMock()
    db.get_event_detail = AsyncMock(return_value=detail)

    result = await db.get_event_by_slug("amsterdam", "cool-show-abcdef12")

    assert result == detail


@pytest.mark.asyncio
async def test_get_event_by_slug_returns_none_when_not_found() -> None:
    db = Database()
    db.pool = MagicMock()
    db._visual_test_mode = False

    event_queries = MagicMock()
    event_queries.fetch_by_poster_prefix = AsyncMock(return_value=None)
    event_queries.fetch_slug_candidates = AsyncMock(return_value=[])
    db._event_queries = event_queries
    db._poster_repo = MagicMock()
    db._like_repo = MagicMock()
    db._profile_repo = MagicMock()
    db._consent_repo = MagicMock()
    db._search_telemetry_repo = MagicMock()

    result = await db.get_event_by_slug("utrecht", "missing-event")

    assert result is None


@pytest.mark.asyncio
async def test_get_all_events_filters_using_matches_date_bucket() -> None:
    db = Database()
    db.pool = MagicMock()
    db._visual_test_mode = False

    rows = [
        {
            "poster_id": "1",
            "file_path": "storage/posters/one.jpg",
            "search_blob": {"title": "Event One", "venue_city": "Amsterdam"},
        },
        {
            "poster_id": "2",
            "file_path": "storage/posters/two.jpg",
            "search_blob": {"title": "Event Two", "venue_city": "Amsterdam"},
        },
    ]

    event_queries = MagicMock()
    event_queries.fetch_event_rows = AsyncMock(return_value=rows)
    db._event_queries = event_queries
    db._poster_repo = MagicMock()
    db._like_repo = MagicMock()
    db._profile_repo = MagicMock()
    db._consent_repo = MagicMock()
    db._search_telemetry_repo = MagicMock()

    def _fake_match(event, _bucket, reference_time=None):  # noqa: ANN001
        return event.poster_id == "1"

    with patch("apps.frontend.database.matches_date_bucket", side_effect=_fake_match) as mock_match:
        events = await db.get_all_events(limit=10, date_bucket="today")

    assert [event.poster_id for event in events] == ["1"]
    assert mock_match.call_count == 2


@pytest.mark.asyncio
async def test_toggle_like_inserts_when_not_liked() -> None:
    db = Database()
    db.pool = MagicMock()
    db._visual_test_mode = False
    db._event_queries = MagicMock()
    db._poster_repo = MagicMock()
    db._profile_repo = MagicMock()
    db._consent_repo = MagicMock()
    db._search_telemetry_repo = MagicMock()

    like_repo = MagicMock()
    like_repo.toggle_like = AsyncMock(return_value=(True, {"poster_id": "p1"}))
    db._like_repo = like_repo

    liked, record = await db.toggle_like("user-1", "p1")

    assert liked is True
    assert record == {"poster_id": "p1"}


@pytest.mark.asyncio
async def test_toggle_like_deletes_when_liked() -> None:
    db = Database()
    db.pool = MagicMock()
    db._visual_test_mode = False
    db._event_queries = MagicMock()
    db._poster_repo = MagicMock()
    db._profile_repo = MagicMock()
    db._consent_repo = MagicMock()
    db._search_telemetry_repo = MagicMock()

    like_repo = MagicMock()
    like_repo.toggle_like = AsyncMock(return_value=(False, None))
    db._like_repo = like_repo

    liked, record = await db.toggle_like("user-2", "p2")

    assert liked is False
    assert record is None
