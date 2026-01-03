"""Tests for enriched entity persistence."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

from apps.enrichment.services.enriched_entity_store import (
    DEFAULT_CONFIDENCE,
    ENRICHMENT_VERSION,
    EnrichedEntityStore,
)

POSTER_ID = "poster-789"


class DummyConn:
    def __init__(self) -> None:
        self.execute = AsyncMock()

    @asynccontextmanager
    async def transaction(self):
        yield self


class DummyPool:
    def __init__(self, conn: DummyConn) -> None:
        self._conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self._conn


@pytest.mark.asyncio
async def test_store_entities_noops_on_empty_list() -> None:
    conn = DummyConn()
    store = EnrichedEntityStore(DummyPool(conn))

    await store.store_entities(POSTER_ID, [])

    conn.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_store_entities_persists_with_defaults() -> None:
    conn = DummyConn()
    store = EnrichedEntityStore(DummyPool(conn))

    entity = {
        "name": "Artist",
        "entity_type": "musical_performer",
        "description": "Bio",
        "social_media": {"spotify": "handle"},
    }

    await store.store_entities(POSTER_ID, [entity])

    conn.execute.assert_awaited_once()
    args = conn.execute.await_args.args

    assert args[1] == POSTER_ID
    assert args[2] == "Artist"
    assert args[3] == "musical_performer"
    assert args[4] == DEFAULT_CONFIDENCE
    assert args[5] == "Bio"
    assert args[11] == ENRICHMENT_VERSION
