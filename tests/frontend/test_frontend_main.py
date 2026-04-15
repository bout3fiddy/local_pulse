"""Tests for frontend main startup/shutdown hooks."""

# ruff: noqa: E402
import os
from collections.abc import Coroutine
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

TEST_DATABASE_URL = "postgresql://test-user:test-pass@localhost:5432/test"
os.environ.setdefault("DATABASE_URL", TEST_DATABASE_URL)

from local_pulse.public_runtime import main as frontend_main
from local_pulse.shared.embedding_service import EmbeddingBackendUnavailableError

APP_NAME = "Local Pulse"
DATABASE_URL = "postgresql://user:pass@host/db"


@pytest.mark.asyncio
async def test_lifespan_startup_calls_connect() -> None:
    settings = SimpleNamespace(
        app_name=APP_NAME,
        visual_test_mode=True,
        database_url=DATABASE_URL,
    )

    with (
        patch.object(frontend_main, "settings", settings),
        patch.object(frontend_main.db, "connect", new=AsyncMock()) as mock_connect,
        patch.object(frontend_main.db, "disconnect", new=AsyncMock()),
        patch.object(frontend_main.db, "pool", MagicMock()),
        patch.object(
            frontend_main,
            "run_startup_migrations",
            new=AsyncMock(return_value=()),
        ) as mock_migrate,
        patch.object(frontend_main, "verify_schema_current", new=AsyncMock()) as mock_verify,
    ):
        async with frontend_main.lifespan(MagicMock()):
            pass

    mock_connect.assert_awaited_once()
    mock_migrate.assert_awaited_once()
    mock_verify.assert_awaited_once()


@pytest.mark.asyncio
async def test_lifespan_startup_raises_on_connect_error() -> None:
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
        pytest.raises(RuntimeError, match="boom"),
    ):
        async with frontend_main.lifespan(MagicMock()):
            pass

    mock_verify.assert_not_called()


@pytest.mark.asyncio
async def test_lifespan_startup_skips_embedding_preload_when_backend_unavailable(
    caplog: pytest.LogCaptureFixture,
) -> None:
    settings = SimpleNamespace(
        app_name=APP_NAME,
        visual_test_mode=True,
        database_url=DATABASE_URL,
    )
    background_tasks: list[Coroutine[object, object, None]] = []

    def _capture_task(coro):
        background_tasks.append(coro)
        return MagicMock()

    with (
        patch.object(frontend_main, "settings", settings),
        patch.object(frontend_main.db, "connect", new=AsyncMock()),
        patch.object(frontend_main.db, "disconnect", new=AsyncMock()),
        patch.object(frontend_main.db, "pool", MagicMock()),
        patch.object(
            frontend_main,
            "run_startup_migrations",
            new=AsyncMock(return_value=()),
        ),
        patch.object(frontend_main, "verify_schema_current", new=AsyncMock()),
        patch(
            "local_pulse.shared.embedding_service.preload_model",
            side_effect=EmbeddingBackendUnavailableError("no local embedding backend"),
        ),
        patch("asyncio.create_task", side_effect=_capture_task),
        caplog.at_level("INFO"),
    ):
        async with frontend_main.lifespan(MagicMock()):
            assert len(background_tasks) == 1
            await background_tasks[0]

    assert "Embedding model preload skipped: no local embedding backend" in caplog.text
    assert "Embedding model preload failed; will retry on first search" not in caplog.text


@pytest.mark.asyncio
async def test_lifespan_shutdown_calls_disconnect() -> None:
    settings = SimpleNamespace(
        app_name=APP_NAME,
        visual_test_mode=True,
        database_url=DATABASE_URL,
    )

    with (
        patch.object(frontend_main, "settings", settings),
        patch.object(frontend_main.db, "connect", new=AsyncMock()),
        patch.object(frontend_main.db, "pool", MagicMock()),
        patch.object(frontend_main, "run_startup_migrations", new=AsyncMock(return_value=())),
        patch.object(frontend_main, "verify_schema_current", new=AsyncMock()),
        patch.object(frontend_main.db, "disconnect", new=AsyncMock()) as mock_disconnect,
    ):
        async with frontend_main.lifespan(MagicMock()):
            pass

    mock_disconnect.assert_awaited_once()
