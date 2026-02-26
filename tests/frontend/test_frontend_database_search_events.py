"""Tests for Database.search_events query routing behavior."""

from __future__ import annotations

import os
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest

os.environ.setdefault("SUPABASE_DATABASE_URL", "postgresql://user:pass@localhost:5432/localpulse")
os.environ.setdefault("VISUAL_TEST_MODE", "true")

from local_pulse.public_runtime.database import Database
from local_pulse.public_runtime.services.search_dictionary_service import SearchDictionary


@pytest.mark.asyncio
async def test_search_events_uses_text_search_when_dictionary_empty_and_filters_present(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # In visual test mode, Database.search_events short-circuits; override for this unit test.
    db = Database()
    db._visual_test_mode = False  # noqa: SLF001 - test-only override

    monkeypatch.setattr(db, "_ensure_repositories", lambda: None)

    event_queries = SimpleNamespace(
        fetch_search_rows=AsyncMock(return_value=[]),
        fetch_event_rows=AsyncMock(return_value=[]),
    )
    db._event_queries = event_queries  # type: ignore[assignment]
    db._poster_media_repo = SimpleNamespace(fetch_for_posters=AsyncMock(return_value=[]))  # type: ignore[assignment]
    db._search_dictionary_service = SimpleNamespace(
        get_dictionary=AsyncMock(
            return_value=SearchDictionary(cities=(), venues=(), event_types=(), genres=())
        )
    )  # type: ignore[assignment]

    await db.search_events("dance", 10, city="Amsterdam")

    event_queries.fetch_search_rows.assert_awaited_once()
    event_queries.fetch_event_rows.assert_not_called()
