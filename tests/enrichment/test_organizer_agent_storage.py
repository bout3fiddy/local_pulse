"""
Tests for OrganizerAgentStorage service.

Purpose:
    Tests the OrganizerAgentStorage class that handles storage of vision analysis
    results to database, including successful results, rejections, and event
    type registration.

Test Coverage:
    - Store vision analysis (INSERT/UPSERT)
    - Store and reject poster workflow
    - Register new event types
    - Register existing event types (increment)
    - Get existing event types from database
"""

import json
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.services.organizer_agent_storage import (
    PROMPT_VERSION,
    OrganizerAgentStorage,
    OrganizerAgentStorageInput,
)


class _MissingTableError(Exception):
    sqlstate = "42P01"


@pytest.fixture
def mock_db_pool() -> MagicMock:
    """Create a mock database pool with async connection context manager."""
    pool = MagicMock()
    conn = AsyncMock()

    # Setup context manager for pool.acquire()
    acquire_cm = AsyncMock()
    acquire_cm.__aenter__.return_value = conn
    acquire_cm.__aexit__.return_value = None
    pool.acquire.return_value = acquire_cm

    # Store reference to connection for test assertions
    pool._mock_conn = conn

    return pool


@pytest.fixture
def vision_storage(mock_db_pool: MagicMock) -> OrganizerAgentStorage:
    """Create a OrganizerAgentStorage instance with mock pool."""
    return OrganizerAgentStorage(mock_db_pool)


@pytest.fixture
def sample_vision_input() -> OrganizerAgentStorageInput:
    """Create sample OrganizerAgentStorageInput for testing."""
    return OrganizerAgentStorageInput(
        poster_id="test-poster-123",
        vision_model="google/gemini-2.5-flash-lite",
        vision_result={
            "poster_text": "Underground Techno Night",
            "entities": [
                {"name": "DJ Shadow", "type": "performer"},
                {"name": "Club XYZ", "type": "venue"},
            ],
            "events": [{"title": "Techno Night", "date": "2024-03-15"}],
            "vision_context": {
                "event_type": "concert",
                "atmosphere": "dark",
                "theme": "electronic music",
            },
        },
        context_doc="# Event Context\n\nTechno night at Club XYZ",
        processing_time=2.5,
        is_safe=True,
    )


@pytest.fixture
def rejected_vision_input() -> OrganizerAgentStorageInput:
    """Create sample rejected OrganizerAgentStorageInput for testing."""
    return OrganizerAgentStorageInput(
        poster_id="rejected-poster-456",
        vision_model="google/gemini-2.5-flash-lite",
        vision_result={
            "poster_text": "",
            "entities": [],
            "events": [],
            "vision_context": {},
        },
        context_doc="",
        processing_time=0.5,
        is_safe=False,
        rejection_reason="not_event_poster",
        rejection_details="Image contains product advertisement, not an event",
    )


class TestOrganizerAgentStorageStore:
    """Tests for the store() method."""

    @pytest.mark.asyncio
    async def test_store_inserts_vision_analysis(
        self,
        vision_storage: OrganizerAgentStorage,
        mock_db_pool: MagicMock,
        sample_vision_input: OrganizerAgentStorageInput,
    ) -> None:
        """Should execute INSERT with correct parameters for new record."""
        await vision_storage.store(sample_vision_input)

        # Verify execute was called
        mock_db_pool._mock_conn.execute.assert_awaited_once()

        # Get the call arguments
        call_args = mock_db_pool._mock_conn.execute.call_args
        query = call_args[0][0]
        args = call_args[0][1:]

        # Verify query structure
        assert "INSERT INTO vision_analysis" in query
        assert "ON CONFLICT (poster_id) DO UPDATE" in query

        # Verify parameters
        assert args[0] == sample_vision_input.poster_id
        assert args[1] == sample_vision_input.vision_model
        assert args[2] == PROMPT_VERSION
        assert json.loads(args[3]) == sample_vision_input.vision_result
        assert args[4] == "Underground Techno Night"  # poster_text
        # entities
        assert json.loads(args[5]) == sample_vision_input.vision_result["entities"]
        # events
        assert json.loads(args[6]) == sample_vision_input.vision_result["events"]
        # vision_context
        assert json.loads(args[7]) == sample_vision_input.vision_result["vision_context"]
        assert args[8] == "concert"  # event_type from vision_context
        assert args[9] == sample_vision_input.context_doc
        assert args[10] == sample_vision_input.processing_time
        assert args[11] is True  # is_safe
        assert args[12] is None  # rejection_reason
        assert args[13] is None  # rejection_details

    @pytest.mark.asyncio
    async def test_store_updates_existing_record(
        self,
        vision_storage: OrganizerAgentStorage,
        mock_db_pool: MagicMock,
        sample_vision_input: OrganizerAgentStorageInput,
    ) -> None:
        """Should use UPSERT to update existing record on conflict."""
        await vision_storage.store(sample_vision_input)

        call_args = mock_db_pool._mock_conn.execute.call_args
        query = call_args[0][0]

        # Verify UPSERT structure
        assert "ON CONFLICT (poster_id) DO UPDATE SET" in query
        assert "vision_model = EXCLUDED.vision_model" in query
        assert "prompt_version = EXCLUDED.prompt_version" in query
        assert "vision_result = EXCLUDED.vision_result" in query
        assert "updated_at = NOW()" in query

    @pytest.mark.asyncio
    async def test_store_with_rejection_data(
        self,
        vision_storage: OrganizerAgentStorage,
        mock_db_pool: MagicMock,
        rejected_vision_input: OrganizerAgentStorageInput,
    ) -> None:
        """Should store rejection information correctly."""
        await vision_storage.store(rejected_vision_input)

        call_args = mock_db_pool._mock_conn.execute.call_args
        args = call_args[0][1:]

        assert args[0] == rejected_vision_input.poster_id
        assert args[11] is False  # is_safe
        assert args[12] == "not_event_poster"  # rejection_reason
        assert args[13] == "Image contains product advertisement, not an event"  # rejection_details

    @pytest.mark.asyncio
    async def test_store_handles_empty_vision_context(
        self,
        vision_storage: OrganizerAgentStorage,
        mock_db_pool: MagicMock,
    ) -> None:
        """Should handle missing vision_context gracefully."""
        input_data = OrganizerAgentStorageInput(
            poster_id="test-poster",
            vision_model="test-model",
            vision_result={
                "poster_text": "Some text",
                "entities": [],
                "events": [],
                # No vision_context key
            },
            context_doc="",
            processing_time=1.0,
        )

        await vision_storage.store(input_data)

        call_args = mock_db_pool._mock_conn.execute.call_args
        args = call_args[0][1:]

        # vision_context should be empty dict
        assert json.loads(args[7]) == {}
        # event_type should be None
        assert args[8] is None


class TestOrganizerAgentStorageStoreAndRejectPoster:
    """Tests for the store_and_reject_poster() method."""

    @pytest.mark.asyncio
    async def test_store_and_reject_poster_marks_rejected(
        self,
        vision_storage: OrganizerAgentStorage,
        mock_db_pool: MagicMock,
        rejected_vision_input: OrganizerAgentStorageInput,
    ) -> None:
        """Should call store() and then update poster status to rejected."""
        # Create mock poster repository
        mock_poster_repo = MagicMock()
        mock_poster_repo.update_status = AsyncMock()

        await vision_storage.store_and_reject_poster(rejected_vision_input, mock_poster_repo)

        # Verify store was called (INSERT query)
        mock_db_pool._mock_conn.execute.assert_awaited_once()
        call_args = mock_db_pool._mock_conn.execute.call_args
        query = call_args[0][0]
        assert "INSERT INTO vision_analysis" in query

        # Verify poster_repo.update_status was called with 'rejected'
        mock_poster_repo.update_status.assert_awaited_once_with(
            rejected_vision_input.poster_id, "rejected"
        )

    @pytest.mark.asyncio
    async def test_store_and_reject_poster_calls_in_order(
        self,
        vision_storage: OrganizerAgentStorage,
        mock_db_pool: MagicMock,
        rejected_vision_input: OrganizerAgentStorageInput,
    ) -> None:
        """Should call store() before update_status()."""
        call_order = []

        async def mock_execute(*_args):
            call_order.append("execute")

        async def mock_update_status(*_args):
            call_order.append("update_status")

        mock_db_pool._mock_conn.execute = mock_execute
        mock_poster_repo = MagicMock()
        mock_poster_repo.update_status = mock_update_status

        await vision_storage.store_and_reject_poster(rejected_vision_input, mock_poster_repo)

        assert call_order == ["execute", "update_status"]


class TestOrganizerAgentStorageRegisterEventType:
    """Tests for the register_event_type() method."""

    @pytest.mark.asyncio
    async def test_register_event_type_new_type(
        self,
        vision_storage: OrganizerAgentStorage,
        mock_db_pool: MagicMock,
    ) -> None:
        """Should insert new event type into event_types_registry."""
        await vision_storage.register_event_type("concert")

        mock_db_pool._mock_conn.execute.assert_awaited_once()
        call_args = mock_db_pool._mock_conn.execute.call_args
        query = call_args[0][0]
        args = call_args[0][1:]

        assert "INSERT INTO event_types_registry" in query
        assert "ON CONFLICT (event_type) DO NOTHING" in query
        assert args[0] == "concert"

    @pytest.mark.asyncio
    async def test_register_event_type_existing_increments(
        self,
        vision_storage: OrganizerAgentStorage,
        mock_db_pool: MagicMock,
    ) -> None:
        """Should fallback to event_types table and increment usage_count."""
        # Make first execute raise missing-table error (event_types_registry doesn't exist)
        mock_db_pool._mock_conn.execute = AsyncMock(side_effect=[_MissingTableError(), None])

        await vision_storage.register_event_type("workshop")

        # Should have been called twice (first fails, second succeeds)
        expected_call_count = 2
        assert mock_db_pool._mock_conn.execute.call_count == expected_call_count

        # Check the fallback query
        second_call = mock_db_pool._mock_conn.execute.call_args_list[1]
        query = second_call[0][0]
        args = second_call[0][1:]

        assert "INSERT INTO event_types" in query
        assert "ON CONFLICT (event_type) DO UPDATE SET" in query
        assert "usage_count = event_types.usage_count + 1" in query
        assert args[0] == "workshop"

    @pytest.mark.asyncio
    async def test_register_event_type_empty_returns_early(
        self,
        vision_storage: OrganizerAgentStorage,
        mock_db_pool: MagicMock,
    ) -> None:
        """Should return early without database call for empty event type."""
        await vision_storage.register_event_type("")

        mock_db_pool._mock_conn.execute.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_register_event_type_none_returns_early(
        self,
        vision_storage: OrganizerAgentStorage,
        mock_db_pool: MagicMock,
    ) -> None:
        """Should return early without database call for None event type."""
        await vision_storage.register_event_type(None)  # type: ignore

        mock_db_pool._mock_conn.execute.assert_not_awaited()

    @pytest.mark.asyncio
    async def test_register_event_type_both_tables_fail_does_not_raise(
        self,
        vision_storage: OrganizerAgentStorage,
        mock_db_pool: MagicMock,
    ) -> None:
        """Should not raise when both table inserts fail."""
        # Both execute calls raise explicit missing-table errors
        mock_db_pool._mock_conn.execute = AsyncMock(
            side_effect=[_MissingTableError(), _MissingTableError()]
        )

        # Should not raise - logs warning instead
        await vision_storage.register_event_type("festival")

        expected_call_count = 2
        assert mock_db_pool._mock_conn.execute.call_count == expected_call_count

    @pytest.mark.asyncio
    async def test_register_event_type_unknown_error_raises(
        self,
        vision_storage: OrganizerAgentStorage,
        mock_db_pool: MagicMock,
    ) -> None:
        """Should fail fast for unexpected errors from registry writes."""
        mock_db_pool._mock_conn.execute = AsyncMock(side_effect=RuntimeError("db outage"))

        with pytest.raises(RuntimeError, match="db outage"):
            await vision_storage.register_event_type("festival")


class TestOrganizerAgentStorageGetExistingEventTypes:
    """Tests for the get_existing_event_types() method."""

    @pytest.mark.asyncio
    async def test_get_existing_event_types_returns_list(
        self,
        vision_storage: OrganizerAgentStorage,
        mock_db_pool: MagicMock,
    ) -> None:
        """Should return list of event types from database."""
        # Mock database response
        mock_rows = [
            {"event_type": "concert"},
            {"event_type": "festival"},
            {"event_type": "workshop"},
        ]
        mock_db_pool._mock_conn.fetch = AsyncMock(return_value=mock_rows)

        result = await vision_storage.get_existing_event_types()

        # Verify fetch was called
        mock_db_pool._mock_conn.fetch.assert_awaited_once()
        call_args = mock_db_pool._mock_conn.fetch.call_args
        query = call_args[0][0]

        assert "SELECT DISTINCT event_type" in query
        assert "FROM vision_analysis" in query
        assert "WHERE event_type IS NOT NULL" in query
        assert "ORDER BY event_type" in query

        # Verify result
        assert result == ["concert", "festival", "workshop"]

    @pytest.mark.asyncio
    async def test_get_existing_event_types_empty_database(
        self,
        vision_storage: OrganizerAgentStorage,
        mock_db_pool: MagicMock,
    ) -> None:
        """Should return empty list when no event types exist."""
        mock_db_pool._mock_conn.fetch = AsyncMock(return_value=[])

        result = await vision_storage.get_existing_event_types()

        assert result == []

    @pytest.mark.asyncio
    async def test_get_existing_event_types_preserves_order(
        self,
        vision_storage: OrganizerAgentStorage,
        mock_db_pool: MagicMock,
    ) -> None:
        """Should preserve alphabetical order from database."""
        mock_rows = [
            {"event_type": "art_exhibition"},
            {"event_type": "concert"},
            {"event_type": "workshop"},
        ]
        mock_db_pool._mock_conn.fetch = AsyncMock(return_value=mock_rows)

        result = await vision_storage.get_existing_event_types()

        # Order should match database response
        assert result == ["art_exhibition", "concert", "workshop"]


class TestOrganizerAgentStorageInputDataclass:
    """Tests for OrganizerAgentStorageInput dataclass defaults and values."""

    def test_vision_storage_input_defaults(self) -> None:
        """Should have correct default values."""
        input_data = OrganizerAgentStorageInput(
            poster_id="test-id",
            vision_model="test-model",
            vision_result={},
            context_doc="",
            processing_time=1.0,
        )

        assert input_data.is_safe is True
        assert input_data.rejection_reason is None
        assert input_data.rejection_details is None

    def test_vision_storage_input_with_rejection(self) -> None:
        """Should accept rejection fields."""
        input_data = OrganizerAgentStorageInput(
            poster_id="test-id",
            vision_model="test-model",
            vision_result={},
            context_doc="",
            processing_time=1.0,
            is_safe=False,
            rejection_reason="duplicate",
            rejection_details="Already processed",
        )

        assert input_data.is_safe is False
        assert input_data.rejection_reason == "duplicate"
        assert input_data.rejection_details == "Already processed"
