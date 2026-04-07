"""Unit tests for the new PublishService.

These exercise the orchestration logic against fakes for the database, the
storage backend, the safety modules, and the dedupe service. End-to-end
coverage against a real Postgres lives in tests/ingestion/test_publish_e2e.py
(added in Phase 1 once the route is wired).
"""

import json
from datetime import datetime, timezone
from typing import Any
from unittest.mock import AsyncMock, MagicMock
from uuid import uuid4

import pytest

from local_pulse.ingestion.core.event_draft_data import (
    DateRange,
    EventDraftData,
)
from local_pulse.ingestion.core.publish_service import (
    DraftNotFoundError,
    DuplicateEventError,
    InvalidEventDataError,
    PublishService,
    SafetyRejectedError,
)
from local_pulse.ingestion.core.safety_moderator import SafetyVerdict


def _draft_data() -> dict[str, Any]:
    return {
        "title": "Omar Souleyman",
        "venue_name": "Melkweg",
        "venue_city": "Amsterdam",
        "event_type": "concert",
        "tags": ["dabke", "techno", "ENERGETIC"],
        "description": "The dabketechno phenomenon returns.",
        "description_paragraphs": [],
        "performers": ["Omar Souleyman"],
        "lineup_text": "Featuring Omar Souleyman.",
        "ticketing_url": "https://example.com/tickets",
        "embed_urls": [],
        "is_cancelled": False,
        "is_sold_out": False,
        "is_postponed": False,
        "event_datetime_ranges": [
            {
                "start": datetime(2026, 5, 21, 20, 0, tzinfo=timezone.utc).isoformat(),
                "stop": datetime(2026, 5, 21, 23, 0, tzinfo=timezone.utc).isoformat(),
            }
        ],
    }


def _media_row(*, is_primary: bool = True) -> dict[str, Any]:
    return {
        "id": uuid4(),
        "draft_id": uuid4(),
        "media_type": "image",
        "storage_path": "users/abc/poster.jpg",
        "preview_path": None,
        "sort_order": 0,
        "is_primary": is_primary,
        "width": 800,
        "height": 1200,
        "duration_seconds": None,
    }


class _FakeConnection:
    """Mimics asyncpg connection methods used by PublishService."""

    def __init__(
        self,
        *,
        draft_row: dict[str, Any] | None,
        media_rows: list[dict[str, Any]],
        upsert_poster_id: str = "11111111-1111-1111-1111-111111111111",
    ) -> None:
        self._draft_row = draft_row
        self._media_rows = media_rows
        self._upsert_poster_id = upsert_poster_id
        self.executed_sql: list[tuple[str, tuple[Any, ...]]] = []
        self.executemany_sql: list[tuple[str, list[tuple[Any, ...]]]] = []

    async def fetchrow(self, sql: str, *args: Any) -> Any:
        if "FROM poster_drafts" in sql and "FOR UPDATE" in sql:
            return self._draft_row
        if "INSERT INTO posters" in sql:
            return {"poster_id": self._upsert_poster_id}
        return None

    async def fetch(self, sql: str, *args: Any) -> list[dict[str, Any]]:
        if "FROM poster_draft_media" in sql:
            return list(self._media_rows)
        return []

    async def execute(self, sql: str, *args: Any) -> None:
        self.executed_sql.append((sql, args))

    async def executemany(self, sql: str, args: list[tuple[Any, ...]]) -> None:
        self.executemany_sql.append((sql, args))

    def transaction(self) -> "_FakeTxn":
        return _FakeTxn()


class _FakeTxn:
    async def __aenter__(self) -> None:
        return None

    async def __aexit__(self, *_args: Any) -> None:
        return None


class _FakePool:
    def __init__(self, conn: _FakeConnection) -> None:
        self._conn = conn

    def acquire(self) -> "_AcquireCtx":
        return _AcquireCtx(self._conn)


class _AcquireCtx:
    def __init__(self, conn: _FakeConnection) -> None:
        self._conn = conn

    async def __aenter__(self) -> _FakeConnection:
        return self._conn

    async def __aexit__(self, *_args: Any) -> None:
        return None


class _FakeStorage:
    def __init__(self, payload: bytes | None = b"poster image bytes") -> None:
        self._payload = payload

    async def download_object(self, _bucket: str, _path: str) -> bytes | None:
        return self._payload


def _safe_moderator() -> Any:
    moderator = MagicMock()
    moderator.check_text = AsyncMock(return_value=SafetyVerdict.safe())
    return moderator


def _safe_nsfw() -> Any:
    checker = MagicMock()
    checker.check = AsyncMock(return_value=SafetyVerdict.safe())
    return checker


def _no_dedupe() -> Any:
    service = MagicMock()
    service.find_best_match = AsyncMock(return_value=None)
    return service


@pytest.mark.asyncio
async def test_publish_happy_path_returns_event_url() -> None:
    draft_id = uuid4()
    user_email = "user@example.com"
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": user_email,
            "event_data": _draft_data(),
        },
        media_rows=[_media_row()],
    )
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        safety_moderator=_safe_moderator(),
        nsfw_checker=_safe_nsfw(),
        dedupe_service=_no_dedupe(),
    )

    result = await service.publish(draft_id=draft_id, user_email=user_email)

    assert result.poster_id
    assert "/events/" in result.event_url
    assert result.event_url.endswith("/")


@pytest.mark.asyncio
async def test_publish_raises_when_draft_missing() -> None:
    conn = _FakeConnection(draft_row=None, media_rows=[])
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        safety_moderator=_safe_moderator(),
        nsfw_checker=_safe_nsfw(),
        dedupe_service=_no_dedupe(),
    )
    with pytest.raises(DraftNotFoundError):
        await service.publish(draft_id=uuid4(), user_email="user@example.com")


@pytest.mark.asyncio
async def test_publish_raises_invalid_event_data_on_schema_failure() -> None:
    bad_payload = {"title": "", "venue_name": "Melkweg"}  # title required
    draft_id = uuid4()
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": bad_payload,
        },
        media_rows=[_media_row()],
    )
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        safety_moderator=_safe_moderator(),
        nsfw_checker=_safe_nsfw(),
        dedupe_service=_no_dedupe(),
    )
    with pytest.raises(InvalidEventDataError):
        await service.publish(draft_id=draft_id, user_email="user@example.com")


@pytest.mark.asyncio
async def test_publish_raises_when_text_safety_fails() -> None:
    draft_id = uuid4()
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": _draft_data(),
        },
        media_rows=[_media_row()],
    )
    moderator = MagicMock()
    moderator.check_text = AsyncMock(
        return_value=SafetyVerdict.unsafe("hate_speech", "slurs"),
    )
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        safety_moderator=moderator,
        nsfw_checker=_safe_nsfw(),
        dedupe_service=_no_dedupe(),
    )
    with pytest.raises(SafetyRejectedError) as exc_info:
        await service.publish(draft_id=draft_id, user_email="user@example.com")
    assert exc_info.value.details["field"] == "text"
    assert exc_info.value.details["reason"] == "hate_speech"


@pytest.mark.asyncio
async def test_publish_raises_when_image_safety_fails() -> None:
    draft_id = uuid4()
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": _draft_data(),
        },
        media_rows=[_media_row()],
    )
    nsfw = MagicMock()
    nsfw.check = AsyncMock(return_value=SafetyVerdict.unsafe("explicit_content", "nudity"))
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        safety_moderator=_safe_moderator(),
        nsfw_checker=nsfw,
        dedupe_service=_no_dedupe(),
    )
    with pytest.raises(SafetyRejectedError) as exc_info:
        await service.publish(draft_id=draft_id, user_email="user@example.com")
    assert exc_info.value.details["field"] == "image"


@pytest.mark.asyncio
async def test_publish_raises_when_dedupe_finds_match() -> None:
    draft_id = uuid4()
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": _draft_data(),
        },
        media_rows=[_media_row()],
    )
    dedupe = MagicMock()
    duplicate = MagicMock()
    duplicate.poster_id = "existing-poster"
    duplicate.similarity = 0.95
    dedupe.find_best_match = AsyncMock(return_value=duplicate)
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        safety_moderator=_safe_moderator(),
        nsfw_checker=_safe_nsfw(),
        dedupe_service=dedupe,
    )
    with pytest.raises(DuplicateEventError) as exc_info:
        await service.publish(draft_id=draft_id, user_email="user@example.com")
    assert exc_info.value.details["poster_id"] == "existing-poster"


@pytest.mark.asyncio
async def test_publish_handles_event_data_as_json_string() -> None:
    """The poster_drafts.event_data column is JSONB; asyncpg may surface it as a string."""
    draft_id = uuid4()
    conn = _FakeConnection(
        draft_row={
            "id": draft_id,
            "user_email": "user@example.com",
            "event_data": json.dumps(_draft_data()),
        },
        media_rows=[_media_row()],
    )
    service = PublishService(
        db_pool=_FakePool(conn),  # type: ignore[arg-type]
        storage=_FakeStorage(),
        safety_moderator=_safe_moderator(),
        nsfw_checker=_safe_nsfw(),
        dedupe_service=_no_dedupe(),
    )
    result = await service.publish(draft_id=draft_id, user_email="user@example.com")
    assert result.poster_id
