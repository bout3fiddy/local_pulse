"""Tests for event repository updates."""

from __future__ import annotations

from unittest.mock import AsyncMock

import pytest

from apps.frontend.repositories.event_repository import EventRepository


@pytest.mark.asyncio
async def test_update_performers_array_removes_multiple() -> None:
    conn = AsyncMock()

    await EventRepository.update_performers_array(
        conn=conn,
        poster_id="poster-1",
        performer_names=["A", "B"],
        action="remove",
    )

    assert conn.execute.await_count == 1


@pytest.mark.asyncio
async def test_update_performers_array_with_event_id() -> None:
    conn = AsyncMock()

    await EventRepository.update_performers_array(
        conn=conn,
        poster_id="poster-1",
        performer_names=["A"],
        action="remove",
        event_id="12",
    )

    assert conn.execute.await_args is not None
    args = conn.execute.await_args.args
    assert 12 in args
