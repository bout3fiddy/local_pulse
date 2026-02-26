"""Tests for shared enrichment status primitives."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.ingestion.core.enrichment_status import (
    fetch_poster_status,
    is_enrichment_completion_status,
)


@pytest.mark.asyncio
async def test_fetch_poster_status_returns_status_value() -> None:
    conn = MagicMock()
    conn.fetchrow = AsyncMock(return_value={"status": "enriched"})

    status = await fetch_poster_status(conn, "poster-1")

    assert status == "enriched"


@pytest.mark.asyncio
async def test_fetch_poster_status_returns_none_when_missing() -> None:
    conn = MagicMock()
    conn.fetchrow = AsyncMock(return_value=None)

    status = await fetch_poster_status(conn, "poster-1")

    assert status is None


def test_is_enrichment_completion_status_matches_expected_values() -> None:
    assert is_enrichment_completion_status("pending_enrichment") is True
    assert is_enrichment_completion_status("enriched") is True
    assert is_enrichment_completion_status("compiled") is True
    assert is_enrichment_completion_status("pending") is False
    assert is_enrichment_completion_status(None) is False
