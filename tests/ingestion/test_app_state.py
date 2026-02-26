"""
Test Suite for Ingestion API State Management.

Tests the state management in apps/ingestion/api/state.py:
- get_db_pool: Database pool dependency injection
- get_combined_processor: Combined processor dependency injection
- init_app_state: Application state initialization
- shutdown_app_state: Application state shutdown

Example Usage:
    uv run pytest tests/test_app_state.py -v
"""

from http import HTTPStatus
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException


class TestGetDbPool:
    """Tests for get_db_pool dependency injection."""

    @pytest.mark.asyncio
    async def test_get_db_pool_returns_pool(self) -> None:
        """Returns database pool when initialized."""
        from local_pulse.ingestion.api import state

        mock_pool = MagicMock()
        original_pool = state._db_pool
        try:
            state._db_pool = mock_pool
            result = await state.get_db_pool()
            assert result is mock_pool
        finally:
            state._db_pool = original_pool

    @pytest.mark.asyncio
    async def test_get_db_pool_not_initialized(self) -> None:
        """Raises 503 when database pool not connected."""
        from local_pulse.ingestion.api import state

        original_pool = state._db_pool
        try:
            state._db_pool = None
            with pytest.raises(HTTPException) as exc_info:
                await state.get_db_pool()

            assert exc_info.value.status_code == HTTPStatus.SERVICE_UNAVAILABLE
            assert "Database not connected" in exc_info.value.detail
        finally:
            state._db_pool = original_pool


class TestGetCombinedProcessor:
    """Tests for get_combined_processor dependency injection."""

    @pytest.mark.asyncio
    async def test_get_combined_processor_returns_processor(self) -> None:
        """Returns processor when initialized."""
        from local_pulse.ingestion.api import state

        mock_processor = MagicMock()
        original_processor = state._combined_processor
        try:
            state._combined_processor = mock_processor
            result = await state.get_combined_processor()
            assert result is mock_processor
        finally:
            state._combined_processor = original_processor

    @pytest.mark.asyncio
    async def test_get_combined_processor_not_initialized(self) -> None:
        """Raises 503 when processor not initialized."""
        from local_pulse.ingestion.api import state

        original_processor = state._combined_processor
        try:
            state._combined_processor = None
            with pytest.raises(HTTPException) as exc_info:
                await state.get_combined_processor()

            assert exc_info.value.status_code == HTTPStatus.SERVICE_UNAVAILABLE
            assert "Combined processor not initialized" in exc_info.value.detail
        finally:
            state._combined_processor = original_processor


class TestInitAppState:
    """Tests for init_app_state initialization."""

    @pytest.mark.asyncio
    async def test_init_app_state_initializes_components(self) -> None:
        """Initializes database pool and processor."""
        from local_pulse.ingestion.api import state

        mock_pool = MagicMock()
        mock_processor_class = MagicMock()
        mock_config_class = MagicMock()

        original_pool = state._db_pool
        original_processor = state._combined_processor
        original_owns_pool = state._owns_db_pool
        try:
            with (
                patch(
                    "local_pulse.ingestion.api.state.get_database_pool",
                    new_callable=AsyncMock,
                    return_value=mock_pool,
                ) as get_pool,
                patch("local_pulse.ingestion.api.state.CombinedProcessor", mock_processor_class),
                patch("local_pulse.ingestion.api.state.CombinedConfig", mock_config_class),
                patch("local_pulse.ingestion.api.state.get_supabase_client", return_value=MagicMock()),
                patch("local_pulse.ingestion.api.state.get_supabase_url", return_value="https://test.supabase.co"),
            ):
                await state.init_app_state()

                get_pool.assert_awaited_once()
                assert state._db_pool is mock_pool
                assert state._owns_db_pool is True
                assert state._combined_processor is not None
                mock_processor_class.assert_called_once()
        finally:
            state._db_pool = original_pool
            state._combined_processor = original_processor
            state._owns_db_pool = original_owns_pool

    @pytest.mark.asyncio
    async def test_init_app_state_reuses_external_pool(self) -> None:
        """Uses externally managed pools in unified runtime."""
        from local_pulse.ingestion.api import state

        external_pool = MagicMock()
        mock_processor_class = MagicMock()
        mock_config_class = MagicMock()

        original_pool = state._db_pool
        original_processor = state._combined_processor
        original_owns_pool = state._owns_db_pool
        try:
            with (
                patch(
                    "local_pulse.ingestion.api.state.get_database_pool",
                    new_callable=AsyncMock,
                ) as get_pool,
                patch("local_pulse.ingestion.api.state.CombinedProcessor", mock_processor_class),
                patch("local_pulse.ingestion.api.state.CombinedConfig", mock_config_class),
                patch("local_pulse.ingestion.api.state.get_supabase_client", return_value=MagicMock()),
                patch("local_pulse.ingestion.api.state.get_supabase_url", return_value="https://test.supabase.co"),
            ):
                await state.init_app_state(external_pool)

                get_pool.assert_not_awaited()
                assert state._db_pool is external_pool
                assert state._owns_db_pool is False
                mock_processor_class.assert_called_once_with(
                    db_pool=external_pool, config=mock_config_class.return_value
                )
        finally:
            state._db_pool = original_pool
            state._combined_processor = original_processor
            state._owns_db_pool = original_owns_pool

    @pytest.mark.asyncio
    async def test_init_app_state_raises_when_supabase_init_fails(self) -> None:
        from local_pulse.ingestion.api import state

        mock_pool = MagicMock()
        original_pool = state._db_pool
        original_processor = state._combined_processor
        original_owns_pool = state._owns_db_pool
        try:
            with (
                patch(
                    "local_pulse.ingestion.api.state.get_database_pool",
                    new_callable=AsyncMock,
                    return_value=mock_pool,
                ),
                patch("local_pulse.ingestion.api.state.CombinedProcessor", MagicMock()),
                patch("local_pulse.ingestion.api.state.CombinedConfig", MagicMock()),
                patch(
                    "local_pulse.ingestion.api.state.get_supabase_url",
                    return_value="https://test.supabase.co",
                ),
                patch(
                    "local_pulse.ingestion.api.state.get_supabase_client",
                    side_effect=RuntimeError("bad supabase config"),
                ),
            ):
                with pytest.raises(RuntimeError, match="Supabase client initialization failed"):
                    await state.init_app_state()
        finally:
            state._db_pool = original_pool
            state._combined_processor = original_processor
            state._owns_db_pool = original_owns_pool


class TestShutdownAppState:
    """Tests for shutdown_app_state cleanup."""

    @pytest.mark.asyncio
    async def test_shutdown_app_state_closes_pool(self) -> None:
        """Properly closes database pool."""
        from local_pulse.ingestion.api import state

        original_pool = state._db_pool
        original_processor = state._combined_processor
        original_owns_pool = state._owns_db_pool
        try:
            state._db_pool = MagicMock()
            state._combined_processor = MagicMock()
            state._owns_db_pool = True
            with patch(
                "local_pulse.ingestion.api.state.close_database_pool",
                new_callable=AsyncMock,
            ) as close_pool:
                await state.shutdown_app_state()

            close_pool.assert_awaited_once()
            assert state._db_pool is None
            assert state._combined_processor is None
            assert state._owns_db_pool is False
        finally:
            state._db_pool = original_pool
            state._combined_processor = original_processor
            state._owns_db_pool = original_owns_pool

    @pytest.mark.asyncio
    async def test_shutdown_app_state_does_not_close_external_pool(self) -> None:
        """Leaves externally managed pool lifecycle to its owner."""
        from local_pulse.ingestion.api import state

        original_pool = state._db_pool
        original_processor = state._combined_processor
        original_owns_pool = state._owns_db_pool
        try:
            state._db_pool = MagicMock()
            state._combined_processor = MagicMock()
            state._owns_db_pool = False
            with patch(
                "local_pulse.ingestion.api.state.close_database_pool",
                new_callable=AsyncMock,
            ) as close_pool:
                await state.shutdown_app_state()

            close_pool.assert_not_awaited()
            assert state._db_pool is None
            assert state._combined_processor is None
            assert state._owns_db_pool is False
        finally:
            state._db_pool = original_pool
            state._combined_processor = original_processor
            state._owns_db_pool = original_owns_pool

    @pytest.mark.asyncio
    async def test_shutdown_app_state_handles_none_pool(self) -> None:
        """Handles None pool gracefully without error."""
        from local_pulse.ingestion.api import state

        original_pool = state._db_pool
        original_processor = state._combined_processor
        original_owns_pool = state._owns_db_pool
        try:
            state._db_pool = None
            state._combined_processor = MagicMock()
            state._owns_db_pool = True
            # Should not raise any exception
            await state.shutdown_app_state()
            assert state._db_pool is None
            assert state._combined_processor is None
            assert state._owns_db_pool is False
        finally:
            state._db_pool = original_pool
            state._combined_processor = original_processor
            state._owns_db_pool = original_owns_pool


class TestStateErrorMessages:
    """Tests for StateErrorMessages constants."""

    def test_error_messages_defined(self) -> None:
        """Error messages are properly defined."""
        from local_pulse.ingestion.api.state import StateErrorMessages

        assert StateErrorMessages.DB_NOT_CONNECTED == "Database not connected"
        assert (
            StateErrorMessages.COMBINED_PROCESSOR_NOT_INITIALIZED
            == "Combined processor not initialized"
        )
