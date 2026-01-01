"""Tests for shared database utilities."""

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from apps.shared.database import register_pgvector


@pytest.mark.asyncio
async def test_register_pgvector_detects_extensions_schema() -> None:
    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value="extensions")

    with patch("apps.shared.database.register_vector", new=AsyncMock()) as mock_register:
        await register_pgvector(conn)

    mock_register.assert_awaited_once_with(conn, schema="extensions")


@pytest.mark.asyncio
async def test_register_pgvector_uses_default_schema_when_missing() -> None:
    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value=None)

    with patch("apps.shared.database.register_vector", new=AsyncMock()) as mock_register:
        await register_pgvector(conn)

    mock_register.assert_awaited_once_with(conn)


@pytest.mark.asyncio
async def test_register_pgvector_raises_on_error() -> None:
    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value="extensions")

    with patch(
        "apps.shared.database.register_vector",
        new=AsyncMock(side_effect=RuntimeError("adapter failure")),
    ):
        with pytest.raises(RuntimeError, match="adapter failure"):
            await register_pgvector(conn)
