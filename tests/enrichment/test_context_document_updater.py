"""Tests for context document persistence helpers."""

from contextlib import asynccontextmanager
from unittest.mock import AsyncMock

import pytest

from local_pulse.pipeline.enrichment.services import context_document_updater as updater_module
from local_pulse.pipeline.enrichment.services.context_document_updater import ContextDocumentUpdater

POSTER_ID = "poster-456"
BASE_DOC = "## BASE"
UPDATED_DOC = "## BASE\n## SPOTIFY"
SPOTIFY_URL = "https://open.spotify.com/artist/abc"
SOUNDCLOUD_URL = "https://soundcloud.com/example"


class MatcherGateStub:
    def __init__(self, matches: list[int]) -> None:
        self.matches = matches

    async def match_candidates(self, **_: object) -> list[int]:
        return self.matches


class DummyPool:
    def __init__(self, conn: object) -> None:
        self._conn = conn

    @asynccontextmanager
    async def acquire(self):
        yield self._conn


@pytest.mark.asyncio
async def test_append_spotify_sections_updates_and_persists(monkeypatch: pytest.MonkeyPatch) -> None:
    conn = AsyncMock()
    updater = ContextDocumentUpdater(DummyPool(conn))

    monkeypatch.setattr(
        updater_module,
        "append_spotify_section",
        lambda doc, name, data: UPDATED_DOC,
    )

    enriched_entities = [
        {"name": "Artist", "spotify": {"url": SPOTIFY_URL}},
        {"name": "Other", "spotify": {}},
    ]

    updated_doc, count = await updater.append_spotify_sections(
        poster_id=POSTER_ID,
        context_document=BASE_DOC,
        enriched_entities=enriched_entities,
    )

    assert updated_doc == UPDATED_DOC
    assert count == 1
    conn.execute.assert_awaited_once()


@pytest.mark.asyncio
async def test_append_spotify_sections_prunes_existing_sections(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = AsyncMock()
    updater = ContextDocumentUpdater(DummyPool(conn))

    original_doc = (
        "## BASE\n\n=== SPOTIFY: Old ===\nName: Old\nSpotify URL: https://old\n"
        "\n\n=== HEADLINER ===\nName: Old\nSpotify URL: https://old"
    )

    monkeypatch.setattr(
        updater_module,
        "append_spotify_section",
        lambda doc, name, data: doc + f"\n=== SPOTIFY: {name} ===",
    )

    enriched_entities = [
        {
            "name": "New Artist",
            "entity_type": "musical_performer",
            "importance_score": 0.9,
            "spotify": {"url": SPOTIFY_URL},
        }
    ]

    updated_doc, count = await updater.append_spotify_sections(
        poster_id=POSTER_ID,
        context_document=original_doc,
        enriched_entities=enriched_entities,
    )

    assert count == 1
    assert "SPOTIFY: Old" not in updated_doc
    assert "HEADLINER ===" in updated_doc


@pytest.mark.asyncio
async def test_append_spotify_sections_skips_persist_when_no_urls() -> None:
    conn = AsyncMock()
    updater = ContextDocumentUpdater(DummyPool(conn))

    updated_doc, count = await updater.append_spotify_sections(
        poster_id=POSTER_ID,
        context_document=BASE_DOC,
        enriched_entities=[{"name": "Artist", "spotify": {}}],
    )

    assert updated_doc == BASE_DOC
    assert count == 0
    conn.execute.assert_not_awaited()


@pytest.mark.asyncio
async def test_append_spotify_sections_adds_headliner_section(monkeypatch: pytest.MonkeyPatch) -> None:
    conn = AsyncMock()
    updater = ContextDocumentUpdater(DummyPool(conn))

    monkeypatch.setattr(
        updater_module,
        "append_spotify_section",
        lambda doc, name, data: doc + f"\n=== SPOTIFY: {name} ===",
    )

    enriched_entities = [
        {
            "name": "Headliner",
            "entity_type": "musical_performer",
            "importance_score": 0.9,
            "spotify": {"url": SPOTIFY_URL},
        },
        {
            "name": "Support",
            "entity_type": "musical_performer",
            "importance_score": 0.2,
            "spotify": {"url": "https://open.spotify.com/artist/xyz"},
        },
    ]

    updated_doc, count = await updater.append_spotify_sections(
        poster_id=POSTER_ID,
        context_document=BASE_DOC,
        enriched_entities=enriched_entities,
    )

    assert count == 2
    assert "=== HEADLINER ===" in updated_doc
    assert "Name: Headliner" in updated_doc
    assert f"Spotify URL: {SPOTIFY_URL}" in updated_doc


@pytest.mark.asyncio
async def test_append_spotify_sections_uses_matcher_gate(monkeypatch: pytest.MonkeyPatch) -> None:
    conn = AsyncMock()
    gate = MatcherGateStub([1])
    updater = ContextDocumentUpdater(DummyPool(conn), matcher_gate=gate)

    monkeypatch.setattr(
        updater_module,
        "append_spotify_section",
        lambda doc, name, data: doc + "\nSPOTIFY_APPENDED",
    )
    monkeypatch.setattr(
        updater_module,
        "append_soundcloud_section",
        lambda doc, name, data: doc + "\nSOUNDCLOUD_APPENDED",
    )

    enriched_entities = [
        {
            "name": "Artist",
            "spotify": {"url": SPOTIFY_URL},
            "soundcloud": {"url": SOUNDCLOUD_URL},
            "spotify_candidates": [{"url": SPOTIFY_URL}],
            "soundcloud_candidates": [{"url": SOUNDCLOUD_URL}],
        }
    ]

    updated_doc, count = await updater.append_spotify_sections(
        poster_id=POSTER_ID,
        context_document=BASE_DOC,
        enriched_entities=enriched_entities,
    )

    assert "SPOTIFY_APPENDED" not in updated_doc
    assert "SOUNDCLOUD_APPENDED" in updated_doc
    assert count == 1


@pytest.mark.asyncio
async def test_append_spotify_sections_skips_headliner_when_gate_rejects_spotify(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    conn = AsyncMock()
    gate = MatcherGateStub([1])
    updater = ContextDocumentUpdater(DummyPool(conn), matcher_gate=gate)

    monkeypatch.setattr(
        updater_module,
        "append_spotify_section",
        lambda doc, name, data: doc + "\nSPOTIFY_APPENDED",
    )
    monkeypatch.setattr(
        updater_module,
        "append_soundcloud_section",
        lambda doc, name, data: doc + "\nSOUNDCLOUD_APPENDED",
    )

    enriched_entities = [
        {
            "name": "Headliner",
            "entity_type": "musical_performer",
            "importance_score": 0.9,
            "spotify": {"url": SPOTIFY_URL},
            "soundcloud": {"url": SOUNDCLOUD_URL},
            "spotify_candidates": [{"url": SPOTIFY_URL}],
            "soundcloud_candidates": [{"url": SOUNDCLOUD_URL}],
        }
    ]

    updated_doc, count = await updater.append_spotify_sections(
        poster_id=POSTER_ID,
        context_document=BASE_DOC,
        enriched_entities=enriched_entities,
    )

    assert "SPOTIFY_APPENDED" not in updated_doc
    assert "SOUNDCLOUD_APPENDED" in updated_doc
    assert "=== HEADLINER ===" not in updated_doc
    assert count == 1
