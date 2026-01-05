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
SEARCH_QUERY = "techno"
POSTER_ID = "poster-123"
VENUE_CITY = "Amsterdam"
CITY_FROM_GPLACES = "Rotterdam"
EVENT_TITLE_VALUE = "Event Title"
USER_EMAIL = "user@example.com"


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


def test_build_event_summary_from_row_skips_invalid_search_blob(db: Database) -> None:
    row = {"poster_id": POSTER_ID, "file_path": MOCK_FILE_PATH, "search_blob": ["invalid"]}

    assert db._build_event_summary_from_row(row) is None


def test_build_event_summary_from_row_skips_missing_title(db: Database) -> None:
    row = {"poster_id": POSTER_ID, "file_path": MOCK_FILE_PATH, "search_blob": {}}

    assert db._build_event_summary_from_row(row) is None


@pytest.mark.asyncio
async def test_search_events_returns_empty_in_visual_mode() -> None:
    database = Database()
    database._visual_test_mode = True

    results = await database.search_events(SEARCH_QUERY, limit=1)

    assert results == []


@pytest.mark.asyncio
async def test_search_events_builds_event_summaries(db: Database) -> None:
    row = {
        "poster_id": POSTER_ID,
        "file_path": MOCK_FILE_PATH,
        "search_blob": {"title": EVENT_TITLE_VALUE},
        "is_safe": True,
    }
    event_queries = db._event_queries
    event_queries.fetch_search_rows = AsyncMock(return_value=[row])

    results = await db.search_events(SEARCH_QUERY, limit=1)

    assert len(results) == 1
    assert results[0].poster_id == POSTER_ID


@pytest.mark.asyncio
async def test_get_event_detail_returns_none_when_missing(db: Database) -> None:
    event_queries = db._event_queries
    event_queries.fetch_poster_row = AsyncMock(return_value=None)

    result = await db.get_event_detail(POSTER_ID)

    assert result is None


@pytest.mark.asyncio
async def test_get_events_batch_returns_empty_for_no_ids(db: Database) -> None:
    result = await db.get_events_batch([])

    assert result == {}


@pytest.mark.asyncio
async def test_verify_poster_ownership_handles_missing_owner(db: Database) -> None:
    db._poster_repo.fetch_metadata = AsyncMock(return_value={"uploaded_by": None})

    result = await db.verify_poster_ownership(POSTER_ID, USER_EMAIL)

    assert result is False


@pytest.mark.asyncio
async def test_verify_poster_ownership_matches_case_insensitive(db: Database) -> None:
    db._poster_repo.fetch_metadata = AsyncMock(return_value={"uploaded_by": USER_EMAIL.upper()})

    result = await db.verify_poster_ownership(POSTER_ID, USER_EMAIL)

    assert result is True


def test_extract_city_from_row_uses_search_blob(db: Database) -> None:
    row = {"venue_google_places_text": None}
    search_blob = {"venue_city": VENUE_CITY}

    assert db._extract_city_from_row(row, search_blob) == VENUE_CITY


def test_extract_city_from_row_uses_google_places_components(db: Database) -> None:
    row = {
        "venue_google_places_text": {
            "addressComponents": [
                {"types": ["locality"], "longText": CITY_FROM_GPLACES},
            ]
        }
    }

    assert db._extract_city_from_row(row, None) == CITY_FROM_GPLACES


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
