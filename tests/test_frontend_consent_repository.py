"""Tests for consent repository."""

from __future__ import annotations

from typing import Any
from unittest.mock import AsyncMock, MagicMock

import pytest

from apps.frontend.repositories.consent_repository import ConsentRepository

TOKEN_HASH = "token-hash"
CONSENT_VERSION = "v1"
USER_ID = "user-1"
USER_AGENT = "agent"
IP_REGION = "NL"


def _build_pool(conn: Any) -> MagicMock:
    pool = MagicMock()
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire.return_value = acquire_context
    return pool


@pytest.mark.asyncio
async def test_insert_consent_record_returns_row() -> None:
    conn = AsyncMock()
    conn.fetchrow = AsyncMock(return_value={"id": "1", "consent_version": CONSENT_VERSION})
    repo = ConsentRepository(_build_pool(conn))

    payload = {
        "token_hash": TOKEN_HASH,
        "consent_version": CONSENT_VERSION,
        "essential": True,
        "analytics_level": "basic",
        "location_enabled": False,
        "user_id": USER_ID,
        "ip_region": IP_REGION,
        "user_agent": USER_AGENT,
    }

    result = await repo.insert_consent_record(payload)

    assert result["consent_version"] == CONSENT_VERSION


@pytest.mark.asyncio
async def test_insert_consent_record_raises_when_missing_row() -> None:
    conn = AsyncMock()
    conn.fetchrow = AsyncMock(return_value=None)
    repo = ConsentRepository(_build_pool(conn))

    with pytest.raises(RuntimeError, match="Failed to insert consent record"):
        await repo.insert_consent_record({"token_hash": TOKEN_HASH})


@pytest.mark.asyncio
async def test_fetch_by_token_hash_returns_none_when_missing() -> None:
    conn = AsyncMock()
    conn.fetchrow = AsyncMock(return_value=None)
    repo = ConsentRepository(_build_pool(conn))

    result = await repo.fetch_by_token_hash(TOKEN_HASH)

    assert result is None


@pytest.mark.asyncio
async def test_fetch_by_token_hash_returns_row() -> None:
    conn = AsyncMock()
    conn.fetchrow = AsyncMock(return_value={"token_hash": TOKEN_HASH})
    repo = ConsentRepository(_build_pool(conn))

    result = await repo.fetch_by_token_hash(TOKEN_HASH)

    assert result == {"token_hash": TOKEN_HASH}
