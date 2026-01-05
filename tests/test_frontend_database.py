"""Tests for frontend database accessors."""

from __future__ import annotations

import os
from types import SimpleNamespace
from typing import Any, Callable
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

TEST_SUPABASE_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("SUPABASE_DATABASE_URL", TEST_SUPABASE_DATABASE_URL)

from apps.frontend.database import Database

MOCK_FILE_PATH = "file.jpg"


@pytest.fixture
def db() -> Database:
    database = Database()
    database.pool = MagicMock()
    database._visual_test_mode = False
    database._event_queries = MagicMock()
    database._poster_repo = MagicMock()
    database._like_repo = MagicMock()
    database._profile_repo = MagicMock()
    database._consent_repo = MagicMock()
    database._search_telemetry_repo = MagicMock()
    return database


@pytest.fixture
def make_row() -> Callable[[str, str, str | None], dict[str, Any]]:
    def _make_row(poster_id: str, title: str, venue_city: str | None = None) -> dict[str, Any]:
        search_blob: dict[str, Any] = {"title": title}
        if venue_city is not None:
            search_blob["venue_city"] = venue_city
        return {
            "poster_id": poster_id,
            "file_path": f"storage/posters/{poster_id}.jpg",
            "search_blob": search_blob,
        }

    return _make_row


@pytest.mark.asyncio
async def test_get_all_events_filters_city_and_genre(db: Database) -> None:
    event_queries = db._event_queries
    event_queries.fetch_event_rows = AsyncMock(return_value=[])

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
async def test_get_all_events_skips_missing_titles(
    db: Database, make_row: Callable[[str, str, str | None], dict[str, Any]]
) -> None:
    rows = [
        {"poster_id": "1", "file_path": "storage/posters/one.jpg", "search_blob": {}},
        make_row("2", "Valid Event", "Amsterdam"),
    ]

    event_queries = db._event_queries
    event_queries.fetch_event_rows = AsyncMock(return_value=rows)

    events = await db.get_all_events()

    assert len(events) == 1
    assert events[0].poster_id == "2"


@pytest.mark.asyncio
async def test_get_event_by_slug_matches_exact_slug(
    db: Database, make_row: Callable[[str, str, str | None], dict[str, Any]]
) -> None:
    row = make_row("poster-1", "Cool Show", "Amsterdam")

    event_queries = db._event_queries
    event_queries.fetch_by_poster_prefix = AsyncMock(return_value=None)
    event_queries.fetch_slug_candidates = AsyncMock(return_value=[row])

    detail = MagicMock()
    db.get_event_detail = AsyncMock(return_value=detail)

    result = await db.get_event_by_slug("amsterdam", "cool-show")

    assert result == detail


@pytest.mark.asyncio
async def test_get_event_by_slug_handles_collision_suffix(
    db: Database, make_row: Callable[[str, str, str | None], dict[str, Any]]
) -> None:
    row = make_row("poster-2", "Cool Show", "Amsterdam")

    event_queries = db._event_queries
    event_queries.fetch_by_poster_prefix = AsyncMock(return_value=row)
    event_queries.fetch_slug_candidates = AsyncMock(return_value=[])

    detail = MagicMock()
    db.get_event_detail = AsyncMock(return_value=detail)

    result = await db.get_event_by_slug("amsterdam", "cool-show-abcdef12")

    assert result == detail


@pytest.mark.asyncio
async def test_get_event_by_slug_returns_none_when_not_found(db: Database) -> None:
    event_queries = db._event_queries
    event_queries.fetch_by_poster_prefix = AsyncMock(return_value=None)
    event_queries.fetch_slug_candidates = AsyncMock(return_value=[])

    result = await db.get_event_by_slug("utrecht", "missing-event")

    assert result is None


@pytest.mark.asyncio
async def test_get_all_events_filters_using_matches_date_bucket(
    db: Database, make_row: Callable[[str, str, str | None], dict[str, Any]]
) -> None:
    rows = [
        make_row("1", "Event One", "Amsterdam"),
        make_row("2", "Event Two", "Amsterdam"),
    ]

    event_queries = db._event_queries
    event_queries.fetch_event_rows = AsyncMock(return_value=rows)

    def _fake_match(
        event: Any, _bucket: str, reference_time: Any | None = None
    ) -> bool:
        return event.poster_id == "1"

    with patch("apps.frontend.database.matches_date_bucket", side_effect=_fake_match) as mock_match:
        events = await db.get_all_events(limit=10, date_bucket="today")

    assert [event.poster_id for event in events] == ["1"]
    assert mock_match.call_count == 2


@pytest.mark.asyncio
async def test_toggle_like_inserts_when_not_liked(db: Database) -> None:
    like_repo = MagicMock()
    like_repo.toggle_like = AsyncMock(return_value=(True, {"poster_id": "p1"}))
    db._like_repo = like_repo

    liked, record = await db.toggle_like("user-1", "p1")

    assert liked is True
    assert record == {"poster_id": "p1"}


@pytest.mark.asyncio
async def test_toggle_like_deletes_when_liked(db: Database) -> None:
    like_repo = MagicMock()
    like_repo.toggle_like = AsyncMock(return_value=(False, None))
    db._like_repo = like_repo

    liked, record = await db.toggle_like("user-2", "p2")

    assert liked is False
    assert record is None


@pytest.mark.asyncio
async def test_connect_skips_when_visual_mode() -> None:
    database = Database()
    database._visual_test_mode = True

    with patch("apps.frontend.database.asyncpg.create_pool", new=AsyncMock()) as mock_pool:
        await database.connect()

    mock_pool.assert_not_awaited()


@pytest.mark.asyncio
async def test_connect_requires_database_url() -> None:
    database = Database()
    database._visual_test_mode = False

    missing_settings = SimpleNamespace(database_url=None)

    with patch("apps.frontend.database.settings", missing_settings):
        with pytest.raises(ValueError, match="SUPABASE_DATABASE_URL"):
            await database.connect()


def test_get_poster_url_returns_empty_on_error(db: Database) -> None:
    with patch(
        "apps.frontend.database.build_poster_url",
        side_effect=RuntimeError("bad"),
    ):
        result = db.get_poster_url(MOCK_FILE_PATH)

    assert result == ""


@pytest.mark.asyncio
async def test_get_filter_options_returns_mock_in_visual_mode() -> None:
    database = Database()
    database._visual_test_mode = True

    options = await database.get_filter_options()

    assert "Tokyo" in options.cities


@pytest.mark.asyncio
async def test_get_all_events_returns_mock_in_visual_mode() -> None:
    database = Database()
    database._visual_test_mode = True

    events = await database.get_all_events()

    assert events
