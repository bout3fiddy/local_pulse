"""Tests for enriched entity persistence."""

import json
from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

from local_pulse.pipeline.enrichment.constants import DEFAULT_ENTITY_CONFIDENCE, ENRICHMENT_VERSION
from local_pulse.pipeline.enrichment.services.enriched_entity_store import EnrichedEntityStore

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
    assert args[4] == DEFAULT_ENTITY_CONFIDENCE
    assert args[5] == "Bio"
    assert args[12] is None
    assert args[13] == ENRICHMENT_VERSION


@pytest.mark.asyncio
async def test_store_entities_merges_known_urls() -> None:
    conn = DummyConn()
    store = EnrichedEntityStore(DummyPool(conn))

    entity = {
        "name": "Artist",
        "entity_type": "musical_performer",
        "social_media": {"instagram": "https://instagram.com/artist"},
        "known_urls": {"website": "https://artist.example.com"},
    }

    await store.store_entities(POSTER_ID, [entity])

    args = conn.execute.await_args.args
    social_media_payload = json.loads(args[8])
    assert social_media_payload["website"] == "https://artist.example.com"
    assert social_media_payload["instagram"] == "https://instagram.com/artist"
