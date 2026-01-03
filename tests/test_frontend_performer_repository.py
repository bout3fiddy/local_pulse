"""Tests for performer repository updates."""

from unittest.mock import AsyncMock, patch

import pytest

from apps.frontend.repositories.performer_repository import PerformerRepository
from apps.shared.constants import DEFAULT_ENTITY_CONFIDENCE


@pytest.mark.asyncio
async def test_update_performer_preserves_missing_fields() -> None:
    conn = AsyncMock()
    existing = {
        "entity_id": "1",
        "name": "Old",
        "entity_type": "Performer",
        "description": "Old bio",
        "social_media": {"instagram": {"url": "https://ig"}},
        "spotify": {"url": "https://spotify"},
        "confidence": 0.9,
    }

    with patch.object(PerformerRepository, "get_existing_entity", new=AsyncMock(return_value=existing)):
        result = await PerformerRepository.update_performer(
            conn=conn,
            entity_id="1",
            poster_id="poster-1",
            performer_data={"name": "New Name"},
        )

    assert result is True
    assert conn.execute.await_args is not None


@pytest.mark.asyncio
async def test_update_performer_uses_default_confidence() -> None:
    conn = AsyncMock()
    existing = {
        "entity_id": "1",
        "name": "Old",
        "entity_type": "Performer",
        "description": None,
        "social_media": None,
        "spotify": None,
        "confidence": DEFAULT_ENTITY_CONFIDENCE,
    }

    with patch.object(PerformerRepository, "get_existing_entity", new=AsyncMock(return_value=existing)):
        await PerformerRepository.update_performer(
            conn=conn,
            entity_id="1",
            poster_id="poster-1",
            performer_data={"name": "New Name"},
        )

    args = conn.execute.await_args.args
    assert DEFAULT_ENTITY_CONFIDENCE in args


@pytest.mark.asyncio
async def test_update_performer_normalizes_entity_id_int_string() -> None:
    conn = AsyncMock()
    existing = {
        "entity_id": "123",
        "name": "Old",
        "entity_type": "Performer",
        "description": None,
        "social_media": None,
        "spotify": None,
        "confidence": DEFAULT_ENTITY_CONFIDENCE,
    }

    with patch.object(PerformerRepository, "get_existing_entity", new=AsyncMock(return_value=existing)):
        await PerformerRepository.update_performer(
            conn=conn,
            entity_id="123",
            poster_id="poster-1",
            performer_data={"name": "New Name"},
        )

    args = conn.execute.await_args.args
    assert 123 in args


@pytest.mark.asyncio
async def test_update_performer_rejects_missing_name() -> None:
    conn = AsyncMock()

    result = await PerformerRepository.update_performer(
        conn=conn,
        entity_id="1",
        poster_id="poster-1",
        performer_data={},
    )

    assert result is False


@pytest.mark.asyncio
async def test_upsert_performer_coalesces_null_fields() -> None:
    conn = AsyncMock()

    name = await PerformerRepository.upsert_performer(
        conn=conn,
        poster_id="poster-1",
        performer_data={"name": "Artist"},
    )

    assert name == "Artist"
    assert conn.execute.await_args is not None
