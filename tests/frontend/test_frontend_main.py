"""Tests for frontend main startup/shutdown hooks."""


import os
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

TEST_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

from local_pulse.public_runtime import main as frontend_main

APP_NAME = "Local Pulse"
DATABASE_URL = "postgresql://user:pass@host/db"


@pytest.mark.asyncio
async def test_startup_event_calls_connect() -> None:
    settings = SimpleNamespace(
        app_name=APP_NAME,
        visual_test_mode=True,
        database_url=DATABASE_URL,
    )

    with (
        patch.object(frontend_main, "settings", settings),
        patch.object(frontend_main.db, "connect", new=AsyncMock()) as mock_connect,
        patch.object(frontend_main.db, "pool", MagicMock()),
        patch.object(
            frontend_main,
            "run_startup_migrations",
            new=AsyncMock(return_value=()),
        ) as mock_migrate,
        patch.object(frontend_main, "verify_schema_current", new=AsyncMock()) as mock_verify,
    ):
        await frontend_main.startup_event()

    mock_connect.assert_awaited_once()
    mock_migrate.assert_awaited_once()
    mock_verify.assert_awaited_once()


@pytest.mark.asyncio
async def test_startup_event_raises_on_connect_error() -> None:
    settings = SimpleNamespace(
        app_name=APP_NAME,
        visual_test_mode=False,
        database_url=DATABASE_URL,
    )

    with (
        patch.object(frontend_main, "settings", settings),
        patch.object(
            frontend_main.db,
            "connect",
            new=AsyncMock(side_effect=RuntimeError("boom")),
        ),
        patch.object(
            frontend_main,
            "run_startup_migrations",
            new=AsyncMock(return_value=()),
        ),
        patch.object(frontend_main, "verify_schema_current", new=AsyncMock()) as mock_verify,
    ):
        with pytest.raises(RuntimeError, match="boom"):
            await frontend_main.startup_event()

    mock_verify.assert_not_called()


@pytest.mark.asyncio
async def test_shutdown_event_calls_disconnect() -> None:
    with patch.object(frontend_main.db, "disconnect", new=AsyncMock()) as mock_disconnect:
        await frontend_main.shutdown_event()

    mock_disconnect.assert_awaited_once()
