"""Tests for SearchTelemetryRepository."""

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from apps.frontend.repositories.search_telemetry_repository import (
    SearchTelemetryRepository,
)


class TestSearchTelemetryRepository:
    """Tests for SearchTelemetryRepository."""

    @pytest.fixture
    def mock_pool(self) -> MagicMock:
        """Create a mock database pool with connection context manager."""
        pool = MagicMock()
        conn = AsyncMock()

        acquire_cm = AsyncMock()
        acquire_cm.__aenter__.return_value = conn
        acquire_cm.__aexit__.return_value = None
        pool.acquire.return_value = acquire_cm

        return pool

    @pytest.fixture
    def repository(self, mock_pool: MagicMock) -> SearchTelemetryRepository:
        """Create a SearchTelemetryRepository instance with mock pool."""
        return SearchTelemetryRepository(mock_pool)

    @pytest.mark.asyncio
    async def test_insert_telemetry_serializes_location_dict_to_json(
        self, repository: SearchTelemetryRepository, mock_pool: MagicMock
    ) -> None:
        """Location dict must be serialized to JSON string for asyncpg jsonb cast."""
        # Arrange
        location_dict = {"latitude": 52.09020113292906, "longitude": 5.1214201}
        payload = {
            "user_id": "user-123",
            "anon_id": "anon-456",
            "query": "utrecht",
            "results_count": 3,
            "status": "success",
            "error_message": None,
            "timezone": "Europe/Amsterdam",
            "device_type": "desktop",
            "browser": "Chrome",
            "language": "en",
            "location": location_dict,
            "ip_region": "NL",
        }
        conn = mock_pool.acquire.return_value.__aenter__.return_value

        # Act
        await repository.insert_telemetry(payload)

        # Assert
        conn.execute.assert_called_once()
        call_args = conn.execute.call_args[0]

        # The 11th positional argument (index 11) should be the serialized location
        location_arg = call_args[11]
        assert isinstance(location_arg, str), (
            f"Location should be a JSON string, got {type(location_arg)}"
        )
        assert json.loads(location_arg) == location_dict

    @pytest.mark.asyncio
    async def test_insert_telemetry_handles_none_location(
        self, repository: SearchTelemetryRepository, mock_pool: MagicMock
    ) -> None:
        """None location should remain None, not be serialized."""
        # Arrange
        payload = {
            "user_id": None,
            "anon_id": "anon-456",
            "query": "test",
            "results_count": 0,
            "status": "success",
            "error_message": None,
            "timezone": None,
            "device_type": None,
            "browser": None,
            "language": None,
            "location": None,
            "ip_region": None,
        }
        conn = mock_pool.acquire.return_value.__aenter__.return_value

        # Act
        await repository.insert_telemetry(payload)

        # Assert
        conn.execute.assert_called_once()
        call_args = conn.execute.call_args[0]

        # The 11th positional argument should be None
        location_arg = call_args[11]
        assert location_arg is None
