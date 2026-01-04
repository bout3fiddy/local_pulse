"""Tests for SearchTelemetryRepository."""

import json
from unittest.mock import AsyncMock, MagicMock

import pytest
import asyncpg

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
            "event_name": "search_submitted",
            "route": "/",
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
            "referrer": None,
            "utm_source": None,
            "utm_medium": None,
            "utm_campaign": None,
            "utm_term": None,
            "utm_content": None,
            "event_properties": None,
        }
        conn = mock_pool.acquire.return_value.__aenter__.return_value

        # Act
        await repository.insert_telemetry(payload)

        # Assert
        conn.execute.assert_called_once()
        call_args = conn.execute.call_args[0]

        # The 12th positional argument (index 12) should be the serialized location
        location_arg = call_args[12]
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
            "event_name": "event_viewed",
            "route": "/",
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
            "referrer": None,
            "utm_source": None,
            "utm_medium": None,
            "utm_campaign": None,
            "utm_term": None,
            "utm_content": None,
            "event_properties": None,
        }
        conn = mock_pool.acquire.return_value.__aenter__.return_value

        # Act
        await repository.insert_telemetry(payload)

        # Assert
        conn.execute.assert_called_once()
        call_args = conn.execute.call_args[0]

        # The 12th positional argument should be None
        location_arg = call_args[12]
        assert location_arg is None

    @pytest.mark.asyncio
    async def test_insert_telemetry_serializes_event_properties(
        self, repository: SearchTelemetryRepository, mock_pool: MagicMock
    ) -> None:
        """Event properties dict must be serialized to JSON string for jsonb cast."""
        event_properties = {"poster_id": "poster-1", "source": "upload_modal"}
        payload = {
            "event_name": "upload_completed",
            "route": "/upload",
            "anon_id": "anon-456",
            "query": "",
            "results_count": 0,
            "status": "success",
            "error_message": None,
            "timezone": None,
            "device_type": None,
            "browser": None,
            "language": None,
            "location": None,
            "ip_region": None,
            "referrer": None,
            "utm_source": None,
            "utm_medium": None,
            "utm_campaign": None,
            "utm_term": None,
            "utm_content": None,
            "event_properties": event_properties,
        }
        conn = mock_pool.acquire.return_value.__aenter__.return_value

        await repository.insert_telemetry(payload)

        conn.execute.assert_called_once()
        call_args = conn.execute.call_args[0]
        event_properties_arg = call_args[20]
        assert isinstance(event_properties_arg, str)
        assert json.loads(event_properties_arg) == event_properties

    @pytest.mark.asyncio
    async def test_insert_telemetry_falls_back_when_event_name_missing(
        self, repository: SearchTelemetryRepository, mock_pool: MagicMock
    ) -> None:
        """UndefinedColumnError should trigger legacy insert without event_name."""
        payload = {
            "event_name": "event_viewed",
            "route": "/",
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
            "referrer": None,
            "utm_source": None,
            "utm_medium": None,
            "utm_campaign": None,
            "utm_term": None,
            "utm_content": None,
            "event_properties": None,
        }
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.execute.side_effect = [
            asyncpg.exceptions.UndefinedColumnError(
                'column "event_name" of relation "search_telemetry" does not exist'
            ),
            None,
        ]

        await repository.insert_telemetry(payload)

        assert conn.execute.call_count == 2
        fallback_query = conn.execute.call_args_list[1][0][0]
        assert "event_name" not in fallback_query
        assert repository._supports_extended_schema is False

    @pytest.mark.asyncio
    async def test_delete_by_anon_id_executes_delete(
        self, repository: SearchTelemetryRepository, mock_pool: MagicMock
    ) -> None:
        """Delete should issue a parameterized query by anon_id."""
        conn = mock_pool.acquire.return_value.__aenter__.return_value

        await repository.delete_by_anon_id("anon-123")

        conn.execute.assert_called_once()
        query, anon_id = conn.execute.call_args[0]
        assert "DELETE FROM search_telemetry" in query
        assert anon_id == "anon-123"
