"""Tests for SearchTelemetryRepository."""

import json
import re
from unittest.mock import AsyncMock, MagicMock

import pytest
import asyncpg

from local_pulse.public_runtime.repositories.search_telemetry_repository import (
    EXTENDED_TELEMETRY_QUERY,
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
        event_properties_arg = call_args[-1]
        assert isinstance(event_properties_arg, str)
        assert json.loads(event_properties_arg) == event_properties

    def test_extended_query_placeholder_count_matches_columns(self) -> None:
        """Extended telemetry query should not have extra placeholders."""
        placeholders = [int(value) for value in re.findall(r"\$(\d+)", EXTENDED_TELEMETRY_QUERY)]
        assert placeholders
        assert max(placeholders) == len(set(placeholders)) == 19

    @pytest.mark.asyncio
    async def test_insert_telemetry_raises_when_extended_schema_missing(
        self, repository: SearchTelemetryRepository, mock_pool: MagicMock
    ) -> None:
        """UndefinedColumnError should fail explicitly to enforce schema cutover."""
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
        conn.execute.side_effect = asyncpg.exceptions.UndefinedColumnError(
            'column "event_name" of relation "search_telemetry" does not exist'
        )

        with pytest.raises(RuntimeError, match="extended schema unavailable"):
            await repository.insert_telemetry(payload)

        conn.execute.assert_called_once()

    @pytest.mark.asyncio
    async def test_insert_telemetry_uses_none_for_empty_event_properties(
        self, repository: SearchTelemetryRepository, mock_pool: MagicMock
    ) -> None:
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
            "ip_region": None,
            "referrer": None,
            "utm_source": None,
            "utm_medium": None,
            "utm_campaign": None,
            "utm_term": None,
            "utm_content": None,
            "event_properties": {},
        }
        conn = mock_pool.acquire.return_value.__aenter__.return_value

        await repository.insert_telemetry(payload)

        assert conn.execute.call_args[0][-1] is None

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
