"""Tests for frontend database accessors."""


import os
from collections.abc import Callable
from datetime import datetime, timedelta
from types import SimpleNamespace
from typing import Any
from unittest.mock import AsyncMock, MagicMock, patch

TEST_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

import pytest

import local_pulse.public_runtime.database as database_module
import local_pulse.public_runtime.services.search_service as search_service_module
from local_pulse.public_runtime.database import Database
from local_pulse.public_runtime.repositories.profile_repository import _UNSET
from local_pulse.public_runtime.utils.event_expiration import EXPIRED_EVENT_GRACE_DAYS
from local_pulse.shared.status_constants import DRAFT_STATUS_READY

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
    event_queries = MagicMock()
    event_queries.fetch_filter_rows = AsyncMock(return_value=[])
    database._event_queries = event_queries
    database._poster_repo = MagicMock()
    poster_media_repo = MagicMock()
    poster_media_repo.fetch_for_posters = AsyncMock(return_value=[])
    poster_media_repo.fetch_for_poster = AsyncMock(return_value=[])
    database._poster_media_repo = poster_media_repo
    database._like_repo = MagicMock()
    database._profile_repo = MagicMock()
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


def test_initialize_repositories_sets_instances() -> None:
    database = Database()
    pool = MagicMock()
    database.pool = pool

    database._initialize_repositories()

    assert database._event_queries is not None
    assert database._poster_repo is not None
    assert database._poster_media_repo is not None
    assert database._like_repo is not None
    assert database._profile_repo is not None


def test_ensure_repositories_initializes_missing() -> None:
    database = Database()
    database.pool = MagicMock()
    database._event_queries = None
    database._poster_repo = None
    database._poster_media_repo = None
    database._like_repo = None
    database._profile_repo = None
    called = {"initialized": False}

    def _initialize() -> None:
        called["initialized"] = True

    database._initialize_repositories = _initialize  # type: ignore[assignment]

    database._ensure_repositories()

    assert called["initialized"] is True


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
async def test_get_all_events_clears_empty_genre_tags(db: Database) -> None:
    event_queries = db._event_queries
    event_queries.fetch_event_rows = AsyncMock(return_value=[])

    await db.get_all_events(genre=" , ")

    kwargs = event_queries.fetch_event_rows.await_args.kwargs
    assert kwargs["genre_tags"] is None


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
async def test_get_event_by_slug_accepts_city_mismatch_when_uuid_slug_matches(
    db: Database, make_row: Callable[[str, str, str | None], dict[str, Any]]
) -> None:
    poster_id = "123e4567-e89b-12d3-a456-426614174000"
    row = make_row(poster_id, "Cool Show", "Amsterdam")

    event_queries = db._event_queries
    event_queries.fetch_by_poster_prefix = AsyncMock(return_value=row)
    event_queries.fetch_slug_candidates = AsyncMock(return_value=[])

    detail = MagicMock()
    db.get_event_detail = AsyncMock(return_value=detail)

    result = await db.get_event_by_slug("lijnbaansgracht", f"cool-show--{poster_id}")

    assert result == detail
    event_queries.fetch_slug_candidates.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_event_by_slug_accepts_html_escaped_title_when_uuid_slug_matches(
    db: Database, make_row: Callable[[str, str, str | None], dict[str, Any]]
) -> None:
    poster_id = "0e07b489-4943-43e9-93e5-f7c3bbb42f53"
    row = make_row(poster_id, "WEERD (4 YEARS) / Wes &amp; Vasco at NAR", "Utrecht")

    event_queries = db._event_queries
    event_queries.fetch_by_poster_prefix = AsyncMock(return_value=row)
    event_queries.fetch_slug_candidates = AsyncMock(return_value=[])

    detail = MagicMock()
    db.get_event_detail = AsyncMock(return_value=detail)

    result = await db.get_event_by_slug(
        "utrecht",
        "weerd-4-years-wes-vasco-at-nar--0e07b489-4943-43e9-93e5-f7c3bbb42f53",
    )

    assert result == detail
    event_queries.fetch_slug_candidates.assert_not_awaited()


@pytest.mark.asyncio
async def test_get_event_by_slug_rejects_legacy_city_prefixed_uuid_slug_without_city(
    db: Database, make_row: Callable[[str, str, str | None], dict[str, Any]]
) -> None:
    poster_id = "123e4567-e89b-12d3-a456-426614174000"
    row = make_row(poster_id, "Cool Show", "Amsterdam")

    event_queries = db._event_queries
    event_queries.fetch_by_poster_prefix = AsyncMock(return_value=row)
    event_queries.fetch_slug_candidates = AsyncMock(return_value=[])

    detail = MagicMock()
    db.get_event_detail = AsyncMock(return_value=detail)

    result = await db.get_event_by_slug("", f"amsterdam-cool-show--{poster_id}")

    assert result is None
    db.get_event_detail.assert_not_called()
    event_queries.fetch_slug_candidates.assert_awaited_once()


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
async def test_create_like_returns_record(db: Database) -> None:
    db._like_repo.create_like = AsyncMock(return_value={"id": "like-1"})

    result = await db.create_like("user-1", "poster-1")

    assert result == {"id": "like-1"}


@pytest.mark.asyncio
async def test_delete_like_returns_true(db: Database) -> None:
    db._like_repo.delete_like = AsyncMock(return_value=True)

    result = await db.delete_like("user-1", "poster-1")

    assert result is True


@pytest.mark.asyncio
async def test_get_poster_like_count_returns_value(db: Database) -> None:
    db._like_repo.fetch_like_count = AsyncMock(return_value=4)

    result = await db.get_poster_like_count("poster-1")

    assert result == 4


@pytest.mark.asyncio
async def test_get_sitemap_events_uses_latest_known_event_occurrence(
    db: Database,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    fixed_now = datetime(2026, 3, 9, 12, 0, tzinfo=database_module.datetime_timezone.utc)

    class FixedDateTime(datetime):
        @classmethod
        def now(cls, tz=None):  # type: ignore[override]
            if tz is None:
                return fixed_now.replace(tzinfo=None)
            return fixed_now.astimezone(tz)

    monkeypatch.setattr(database_module, "datetime", FixedDateTime)
    conn = AsyncMock()
    conn.fetch.return_value = []
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    db.pool.acquire.return_value = acquire_context

    await db.get_sitemap_events(limit=25, offset=5)

    query, limit_arg, offset_arg, confidence_arg, cutoff_arg = conn.fetch.await_args.args
    assert "event_datetimes" in query
    assert "latest_event_datetime" in query
    assert "$4::timestamptz" in query
    assert limit_arg == 25
    assert offset_arg == 5
    assert confidence_arg == database_module.CONFIDENCE_THRESHOLD
    assert cutoff_arg == fixed_now - timedelta(days=EXPIRED_EVENT_GRACE_DAYS)


@pytest.mark.asyncio
async def test_connect_skips_when_visual_mode() -> None:
    database = Database()
    database._visual_test_mode = True

    with patch("local_pulse.public_runtime.database.asyncpg.create_pool", new=AsyncMock()) as mock_pool:
        await database.connect()

    mock_pool.assert_not_awaited()


@pytest.mark.asyncio
async def test_connect_requires_database_url() -> None:
    database = Database()
    database._visual_test_mode = False

    missing_settings = SimpleNamespace(database_url=None)

    with patch("local_pulse.public_runtime.database.settings", missing_settings):
        with pytest.raises(ValueError, match="DATABASE_URL"):
            await database.connect()


@pytest.mark.asyncio
async def test_connect_uses_default_pool_settings(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_pool = MagicMock()
    captured: dict[str, Any] = {}

    class DummyDatabasePool:
        def __init__(
            self,
            database_url: str,
            min_size: int,
            max_size: int,
            command_timeout: float,
            application_name: str,
        ) -> None:
            captured.update(
                {
                    "database_url": database_url,
                    "min_size": min_size,
                    "max_size": max_size,
                    "command_timeout": command_timeout,
                    "application_name": application_name,
                }
            )
            self.pool = fake_pool

        async def initialize(self) -> MagicMock:
            return self.pool

    monkeypatch.setattr(database_module, "DatabasePool", DummyDatabasePool)
    monkeypatch.setattr(Database, "_initialize_repositories", lambda self: None)
    regular_settings = SimpleNamespace(database_url="postgresql://local/dev", visual_test_mode=False)
    monkeypatch.setattr(database_module, "settings", regular_settings)

    database = Database()
    await database.connect()

    assert database.pool is fake_pool
    assert captured["database_url"] == "postgresql://local/dev"
    assert captured["min_size"] == 2
    assert captured["max_size"] == 5
    assert captured["command_timeout"] == 60
    assert captured["application_name"] == "local_pulse_frontend"


@pytest.mark.asyncio
async def test_connect_logs_and_raises_on_failure(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level("ERROR")
    monkeypatch.setattr(
        database_module.asyncpg, "create_pool", AsyncMock(side_effect=RuntimeError("boom"))
    )
    monkeypatch.setattr(
        database_module,
        "settings",
        SimpleNamespace(database_url="postgresql://local/dev", visual_test_mode=False),
    )

    database = Database()

    with pytest.raises(RuntimeError, match="boom"):
        await database.connect()

    assert "Failed to connect to database" in caplog.text


def test_get_poster_url_returns_empty_on_error(db: Database) -> None:
    with patch(
        "local_pulse.public_runtime.database.build_poster_url",
        side_effect=ValueError("bad"),
    ):
        result = db.get_poster_url(MOCK_FILE_PATH)

    assert result == ""


def test_build_event_summary_from_row_skips_invalid_search_blob(db: Database) -> None:
    row = {"poster_id": POSTER_ID, "file_path": MOCK_FILE_PATH, "search_blob": ["invalid"]}

    assert db._build_event_summary_from_row(row) is None


def test_build_event_summary_from_row_skips_missing_title(db: Database) -> None:
    row = {"poster_id": POSTER_ID, "file_path": MOCK_FILE_PATH, "search_blob": {}}

    assert db._build_event_summary_from_row(row) is None


def test_build_event_summary_from_row_unescapes_title(db: Database) -> None:
    row = {
        "poster_id": POSTER_ID,
        "file_path": MOCK_FILE_PATH,
        "search_blob": {"title": "Ruben &amp; Friends"},
        "is_safe": True,
    }

    event = db._build_event_summary_from_row(row)

    assert event is not None
    assert event.title == "Ruben & Friends"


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
async def test_search_events_allows_filter_only_time_intent(db: Database) -> None:
    event_queries = db._event_queries
    event_queries.fetch_search_rows = AsyncMock(return_value=[])
    event_queries.fetch_event_rows = AsyncMock(return_value=[])

    with patch.object(
        search_service_module,
        "compute_time_window",
        return_value=SimpleNamespace(
            start_utc=datetime(2026, 2, 1),
            end_utc=datetime(2026, 2, 2),
        ),
    ):
        results = await db.search_events("", limit=1, time_intent="today", timezone="UTC")

    assert results == []
    assert event_queries.fetch_event_rows.await_count == 1
    assert event_queries.fetch_search_rows.await_count == 0


@pytest.mark.asyncio
async def test_search_events_weekend_filters_future_weekend_dates(db: Database) -> None:
    event_queries = db._event_queries
    event_queries.fetch_search_rows = AsyncMock(return_value=[])

    await db.search_events("amst", limit=5, time_intent="weekend", timezone="Europe/Amsterdam")

    kwargs = event_queries.fetch_search_rows.await_args.kwargs
    assert isinstance(kwargs["window_start"], datetime)
    assert kwargs["window_start"].tzinfo is not None
    assert kwargs["window_end"] is None
    assert kwargs["weekend_only"] is True
    assert kwargs["weekend_timezone"] == "Europe/Amsterdam"


@pytest.mark.asyncio
async def test_search_events_weekend_only_without_query_uses_structured_filters(
    db: Database,
) -> None:
    event_queries = db._event_queries
    event_queries.fetch_search_rows = AsyncMock(return_value=[])
    event_queries.fetch_event_rows = AsyncMock(return_value=[])

    await db.search_events("", limit=5, time_intent="weekend", timezone="Europe/Amsterdam")

    assert event_queries.fetch_event_rows.await_count == 1
    assert event_queries.fetch_search_rows.await_count == 0
    kwargs = event_queries.fetch_event_rows.await_args.kwargs
    assert kwargs["weekend_only"] is True
    assert kwargs["weekend_timezone"] == "Europe/Amsterdam"
    assert kwargs["window_end"] is None


@pytest.mark.asyncio
async def test_search_events_uses_plan_filters_when_residual_query_empty(db: Database) -> None:
    event_queries = db._event_queries
    event_queries.fetch_search_rows = AsyncMock(return_value=[])
    event_queries.fetch_event_rows = AsyncMock(return_value=[])

    dictionary = MagicMock()
    dictionary.is_empty.return_value = False
    search_service = MagicMock()
    search_service.get_dictionary = AsyncMock(return_value=dictionary)
    db._search_dictionary_service = search_service

    plan = SimpleNamespace(
        residual_query="",
        filters=SimpleNamespace(
            city=" Amsterdam ",
            venue=" Paradiso ",
            event_type=" Music ",
            genre_tags=("Techno", " Jazz "),
        ),
    )
    with patch.object(search_service_module, "extract_search_plan", return_value=plan):
        await db.search_events("amsterdam techno", limit=5)

    # With hybrid search, even when residual is empty the full search path
    # is used (BM25 + vector on the raw query, with structured filters applied).
    kwargs = event_queries.fetch_search_rows.await_args.kwargs
    assert kwargs["city"] == "amsterdam"
    assert kwargs["venue"] == "paradiso"
    assert kwargs["event_type"] == "music"
    assert kwargs["genre_tags"] == ["techno", "jazz"]


@pytest.mark.asyncio
async def test_search_events_prefers_explicit_city_over_plan_city(db: Database) -> None:
    event_queries = db._event_queries
    event_queries.fetch_search_rows = AsyncMock(return_value=[])
    event_queries.fetch_event_rows = AsyncMock(return_value=[])

    dictionary = MagicMock()
    dictionary.is_empty.return_value = False
    search_service = MagicMock()
    search_service.get_dictionary = AsyncMock(return_value=dictionary)
    db._search_dictionary_service = search_service

    plan = SimpleNamespace(
        residual_query="",
        filters=SimpleNamespace(
            city="rotterdam",
            venue=None,
            event_type=None,
            genre_tags=(),
        ),
    )
    with patch.object(search_service_module, "extract_search_plan", return_value=plan):
        await db.search_events("rotterdam", limit=5, city=" Amsterdam ")

    kwargs = event_queries.fetch_search_rows.await_args.kwargs
    assert kwargs["city"] == "amsterdam"


@pytest.mark.asyncio
async def test_search_events_weekend_raises_on_invalid_timezone(db: Database) -> None:
    event_queries = db._event_queries
    event_queries.fetch_search_rows = AsyncMock(return_value=[])

    with pytest.raises(ValueError, match="Invalid timezone"):
        await db.search_events("amst", limit=5, time_intent="weekend", timezone="Not/A_Real_Zone")


@pytest.mark.asyncio
async def test_get_event_detail_returns_none_when_missing(db: Database) -> None:
    event_queries = db._event_queries
    event_queries.fetch_poster_row = AsyncMock(return_value=None)

    result = await db.get_event_detail(POSTER_ID)

    assert result is None


@pytest.mark.asyncio
async def test_get_event_detail_returns_mock_in_visual_mode() -> None:
    database = Database()
    database._visual_test_mode = True

    detail = await database.get_event_detail(POSTER_ID)

    assert detail is not None
    assert detail.poster.poster_id == POSTER_ID


@pytest.mark.asyncio
async def test_get_events_batch_returns_empty_for_no_ids(db: Database) -> None:
    result = await db.get_events_batch([])

    assert result == {}


@pytest.mark.asyncio
async def test_get_events_batch_returns_mock_in_visual_mode() -> None:
    database = Database()
    database._visual_test_mode = True

    results = await database.get_events_batch(["p1", "p2"])

    assert set(results.keys()) == {"p1", "p2"}
    assert results["p1"].poster.poster_id == "p1"


@pytest.mark.asyncio
async def test_get_events_batch_returns_empty_when_no_rows(db: Database) -> None:
    db._ensure_repositories = lambda: None  # type: ignore[assignment]
    db._event_queries.fetch_poster_rows_batch = AsyncMock(return_value=[])

    results = await db.get_events_batch(["p1"])

    assert results == {}


@pytest.mark.asyncio
async def test_verify_poster_ownership_handles_missing_owner(db: Database) -> None:
    conn = AsyncMock()
    conn.fetchrow.return_value = None
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    db.pool.acquire.return_value = acquire_context
    db._poster_repo.fetch_metadata = AsyncMock(return_value={"uploaded_by": None})

    result = await db.verify_poster_ownership(POSTER_ID, USER_EMAIL)

    assert result is False


@pytest.mark.asyncio
async def test_verify_poster_ownership_matches_case_insensitive(db: Database) -> None:
    db._poster_repo.fetch_metadata = AsyncMock(return_value={"uploaded_by": USER_EMAIL.upper()})

    result = await db.verify_poster_ownership(POSTER_ID, USER_EMAIL)

    assert result is True


@pytest.mark.asyncio
async def test_verify_poster_ownership_returns_false_when_missing_poster(db: Database) -> None:
    db._poster_repo.fetch_metadata = AsyncMock(return_value=None)

    result = await db.verify_poster_ownership(POSTER_ID, USER_EMAIL)

    assert result is False


@pytest.mark.asyncio
async def test_verify_poster_ownership_falls_back_to_ready_draft(db: Database) -> None:
    conn = AsyncMock()
    conn.fetchrow.return_value = {"exists": 1}
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    db.pool.acquire.return_value = acquire_context
    db._poster_repo.fetch_metadata = AsyncMock(return_value={"uploaded_by": None})

    result = await db.verify_poster_ownership(POSTER_ID, USER_EMAIL)

    assert result is True
    args = conn.fetchrow.await_args.args
    assert USER_EMAIL in args
    assert POSTER_ID in args
    assert DRAFT_STATUS_READY in args


@pytest.mark.asyncio
async def test_verify_poster_ownership_returns_false_without_ready_draft(db: Database) -> None:
    conn = AsyncMock()
    conn.fetchrow.return_value = None
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    db.pool.acquire.return_value = acquire_context
    db._poster_repo.fetch_metadata = AsyncMock(return_value={"uploaded_by": None})

    result = await db.verify_poster_ownership(POSTER_ID, USER_EMAIL)

    assert result is False


@pytest.mark.asyncio
async def test_get_user_profile_returns_profile(db: Database) -> None:
    db._profile_repo.fetch_profile = AsyncMock(return_value={"id": "user-1"})

    result = await db.get_user_profile("user-1")

    assert result == {"id": "user-1"}


@pytest.mark.asyncio
async def test_get_poster_metadata_returns_record(db: Database) -> None:
    db._poster_repo.fetch_metadata = AsyncMock(return_value={"poster_id": POSTER_ID})

    result = await db.get_poster_metadata(POSTER_ID)

    assert result == {"poster_id": POSTER_ID}


@pytest.mark.asyncio
async def test_delete_poster_calls_repo(db: Database) -> None:
    db._poster_repo.delete_poster = AsyncMock(return_value=True)

    result = await db.delete_poster(POSTER_ID)

    assert result is True


def test_extract_city_from_row_uses_search_blob() -> None:
    from local_pulse.public_runtime.utils.event_slug_matcher import extract_city_from_row

    row = {"venue_google_places_text": None}
    search_blob = {"venue_city": VENUE_CITY}

    assert extract_city_from_row(row, search_blob) == VENUE_CITY


def test_extract_city_from_row_uses_google_places_components() -> None:
    from local_pulse.public_runtime.utils.event_slug_matcher import extract_city_from_row

    row = {
        "venue_google_places_text": {
            "addressComponents": [
                {"types": ["locality"], "longText": CITY_FROM_GPLACES},
            ]
        }
    }

    assert extract_city_from_row(row, None) == CITY_FROM_GPLACES


@pytest.mark.asyncio
async def test_get_all_events_returns_mock_events_in_visual_mode() -> None:
    database = Database()
    database._visual_test_mode = True

    events = await database.get_all_events()

    assert len(events) == 3
    assert events[0].poster_id == "mock-today-001"
    assert events[1].poster_id == "mock-tomorrow-002"
    assert events[2].poster_id == "mock-next-week-003"


def test_ensure_repositories_requires_pool() -> None:
    database = Database()
    database.pool = None

    with pytest.raises(RuntimeError):
        database._ensure_repositories()


@pytest.mark.asyncio
async def test_connect_configures_supabase_pool(monkeypatch: pytest.MonkeyPatch) -> None:
    fake_pool = MagicMock()
    captured: dict[str, Any] = {}

    class DummyDatabasePool:
        def __init__(
            self,
            database_url: str,
            min_size: int,
            max_size: int,
            command_timeout: float,
            application_name: str,
        ) -> None:
            captured.update(
                {
                    "database_url": database_url,
                    "min_size": min_size,
                    "max_size": max_size,
                    "command_timeout": command_timeout,
                    "application_name": application_name,
                }
            )
            self.pool = fake_pool
            self.is_supabase = "supabase" in database_url

        async def initialize(self) -> MagicMock:
            return self.pool

    monkeypatch.setattr(database_module, "DatabasePool", DummyDatabasePool)
    monkeypatch.setattr(Database, "_initialize_repositories", lambda self: None)
    supabase_settings = SimpleNamespace(
        database_url="postgresql://something.supabase.co/postgres",
        visual_test_mode=False,
    )
    monkeypatch.setattr(database_module, "settings", supabase_settings)

    database = Database()
    await database.connect()

    assert database.pool is fake_pool
    assert captured["database_url"] == "postgresql://something.supabase.co/postgres"
    assert database._db_pool_manager is not None
    assert database._db_pool_manager.is_supabase is True


@pytest.mark.asyncio
async def test_disconnect_resets_repositories() -> None:
    class DummyPool:
        def __init__(self) -> None:
            self.closed = False

        async def close(self) -> None:
            self.closed = True

    database = Database()
    pool = DummyPool()
    database.pool = pool
    database._event_queries = object()
    database._poster_repo = object()
    database._poster_media_repo = object()
    database._like_repo = object()
    database._profile_repo = object()
    database._consent_repo = object()

    await database.disconnect()

    assert pool.closed is True
    assert database.pool is None
    assert database._event_queries is None
    assert database._poster_media_repo is None


@pytest.mark.asyncio
async def test_get_events_batch_limits_to_ten(monkeypatch: pytest.MonkeyPatch) -> None:
    db = Database()
    db._visual_test_mode = False
    db._ensure_repositories = lambda: None  # type: ignore[assignment]
    db.get_poster_url = lambda path: f"url-{path}"

    poster_rows = [
        {"poster_id": str(i), "file_path": f"f{i}.jpg", "search_blob": {"title": f"T{i}"}}
        for i in range(12)
    ]
    entity_rows: list[dict[str, Any]] = []

    event_queries = MagicMock()
    event_queries.fetch_poster_rows_batch = AsyncMock(return_value=poster_rows[:10])
    event_queries.fetch_entity_rows_batch = AsyncMock(return_value=entity_rows)
    db._event_queries = event_queries
    poster_media_repo = MagicMock()
    poster_media_repo.fetch_for_posters = AsyncMock(return_value=[])
    db._poster_media_repo = poster_media_repo

    monkeypatch.setattr(
        database_module,
        "build_event_detail_from_search_blob",
        lambda poster_row,
        entity_rows,
        poster_url=None,
        poster_media=None: {"id": poster_row["poster_id"]},
    )

    results = await db.get_events_batch([str(i) for i in range(12)])

    assert len(results) == 10
    event_queries.fetch_poster_rows_batch.assert_awaited_once()


@pytest.mark.asyncio
async def test_get_event_detail_uses_owner_fallback(monkeypatch: pytest.MonkeyPatch) -> None:
    db = Database()
    db._visual_test_mode = False
    db._ensure_repositories = lambda: None  # type: ignore[assignment]

    event_queries = MagicMock()
    event_queries.fetch_poster_row = AsyncMock(return_value=None)
    event_queries.fetch_owner_poster_row = AsyncMock(
        return_value={"poster_id": POSTER_ID, "file_path": "p.jpg", "search_blob": {"title": "T"}}
    )
    event_queries.fetch_entity_rows = AsyncMock(return_value=[])
    db._event_queries = event_queries
    poster_media_repo = MagicMock()
    poster_media_repo.fetch_for_poster = AsyncMock(return_value=[])
    db._poster_media_repo = poster_media_repo
    db.get_poster_url = lambda path: path

    monkeypatch.setattr(
        database_module,
        "build_event_detail_from_search_blob",
        lambda poster_row,
        entity_rows,
        poster_url=None,
        poster_media=None: {"id": poster_row["poster_id"]},
    )

    result = await db.get_event_detail(POSTER_ID, owner_email=USER_EMAIL)

    assert result == {"id": POSTER_ID}


def test_row_matches_slug_city_optional(
    make_row: Callable[[str, str, str | None], dict[str, Any]],
) -> None:
    from local_pulse.public_runtime.utils.event_slug_matcher import row_matches_slug

    row = make_row("poster-1", "Cool Show", None)
    assert row_matches_slug(row, "", "cool-show") is True


def test_row_matches_slug_city_mismatch(
    make_row: Callable[[str, str, str | None], dict[str, Any]],
) -> None:
    from local_pulse.public_runtime.utils.event_slug_matcher import row_matches_slug

    row = make_row("poster-1", "Cool Show", "Rotterdam")
    assert row_matches_slug(row, "amsterdam", "cool-show") is False


def test_row_matches_slug_unescapes_html_entities_in_title(
    make_row: Callable[[str, str, str | None], dict[str, Any]],
) -> None:
    from local_pulse.public_runtime.utils.event_slug_matcher import row_matches_slug

    row = make_row("poster-1", "Ruben &amp; Friends", "Amsterdam")
    assert row_matches_slug(row, "amsterdam", "ruben-friends") is True


def test_row_matches_slug_accepts_legacy_escaped_html_entity_slug(
    make_row: Callable[[str, str, str | None], dict[str, Any]],
) -> None:
    from local_pulse.public_runtime.utils.event_slug_matcher import row_matches_slug

    row = make_row("poster-1", "Ruben &amp; Friends", "Amsterdam")
    assert row_matches_slug(row, "amsterdam", "ruben-amp-friends") is True


def test_extract_city_from_row_address_components_canonical() -> None:
    from local_pulse.public_runtime.utils.event_slug_matcher import extract_city_from_row

    row = {
        "venue_google_places_text": {
            "addressComponents": [
                {"types": ["locality"], "longText": "Lisbon"},
            ]
        }
    }

    assert extract_city_from_row(row, None) == "Lisbon"


def test_extract_city_from_row_uses_address_string() -> None:
    from local_pulse.public_runtime.utils.event_slug_matcher import extract_city_from_row

    row = {
        "venue_google_places_text": {"address": "123 Main St, 10115 Berlin"},
    }

    assert extract_city_from_row(row, None) == "Berlin"


@pytest.mark.asyncio
async def test_create_or_update_profile_branches(monkeypatch: pytest.MonkeyPatch) -> None:
    db = Database()
    db._ensure_repositories = lambda: None  # type: ignore[assignment]
    captured: list[tuple[Any, ...]] = []

    async def _upsert(
        user_id: str,
        email: str,
        display_name: str | None,
        avatar: object,
        onboarding_prompted_at: datetime | None,
    ) -> dict[str, Any]:
        captured.append((user_id, email, display_name, avatar, onboarding_prompted_at))
        return {"display_name": display_name, "avatar_url": avatar if avatar is not _UNSET else None}

    db._profile_repo = SimpleNamespace(upsert_profile=_upsert)

    await db.create_or_update_profile("u1", "a@b.com", display_name="Name", avatar_url="path.jpg")
    await db.create_or_update_profile("u1", "a@b.com", display_name=None, avatar_url=None, clear_avatar=True)
    await db.create_or_update_profile("u1", "a@b.com", display_name=None, avatar_url=None, clear_avatar=False)

    assert captured[0][3] == "path.jpg"
    assert captured[1][3] is None
    assert captured[2][3] is _UNSET


@pytest.mark.asyncio
async def test_get_user_likes_formats_rows(db: Database) -> None:
    db._ensure_repositories = lambda: None  # type: ignore[assignment]
    db._like_repo.fetch_user_likes = AsyncMock(
        return_value=[
            {
                "poster_id": "p1",
                "search_blob": {"title": "Title", "event_datetime": "2024-01-01", "venue_address": "Addr"},
                "liked_at": "2024-01-02",
            }
        ]
    )

    results = await db.get_user_likes("user-1")

    assert results == [
        {
            "poster_id": "p1",
            "title": "Title",
            "event_datetime": "2024-01-01",
            "location": "Addr",
            "liked_at": "2024-01-02",
        }
    ]
