"""
Tests for CompilerRepository database operations.

Tests verify the repository correctly handles:
- Loading existing Pulse Scripts
- Loading context documents
- Storing compiled Pulse Scripts
- Storing search blobs with validation
"""

import json
from datetime import datetime, timezone
from zoneinfo import ZoneInfo
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.pipeline.enrichment.repositories.compiler_repository import CompilationState, CompilerRepository
from local_pulse.shared.maps_url_builder import build_google_maps_url


class TestCompilerRepository:
    """Tests for CompilerRepository database operations."""

    @pytest.fixture
    def mock_pool(self) -> MagicMock:
        """Create a mock database pool with connection context manager."""
        pool = MagicMock()
        conn = MagicMock()

        # Setup context manager for pool.acquire()
        acquire_cm = AsyncMock()
        acquire_cm.__aenter__.return_value = conn
        acquire_cm.__aexit__.return_value = None
        pool.acquire.return_value = acquire_cm
        conn.fetchrow = AsyncMock(return_value=None)
        conn.execute = AsyncMock()
        transaction_cm = AsyncMock()
        transaction_cm.__aenter__.return_value = None
        transaction_cm.__aexit__.return_value = None
        conn.transaction = MagicMock(return_value=transaction_cm)

        return pool

    @pytest.fixture
    def repository(self, mock_pool: MagicMock) -> CompilerRepository:
        """Create a CompilerRepository instance with mock pool."""
        return CompilerRepository(mock_pool)

    # --- Tests for get_existing_pulse_script ---

    @pytest.mark.asyncio
    async def test_get_existing_pulse_script_found(
        self, repository: CompilerRepository, mock_pool: MagicMock
    ) -> None:
        """Returns existing Pulse Script when found in database."""
        # Arrange
        poster_id = "test-poster-id"
        expected_script = "# Pulse Script\n## Events\n- Concert"
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow.return_value = {"compiled_pulse_script": expected_script}

        # Act
        result = await repository.get_existing_pulse_script(poster_id)

        # Assert
        assert result == expected_script
        conn.fetchrow.assert_awaited_once()
        query = conn.fetchrow.call_args[0][0]
        assert "SELECT compiled_pulse_script" in query
        assert "FROM posters" in query
        assert "WHERE poster_id = $1" in query
        assert conn.fetchrow.call_args[0][1] == poster_id

    @pytest.mark.asyncio
    async def test_get_existing_pulse_script_not_found(
        self, repository: CompilerRepository, mock_pool: MagicMock
    ) -> None:
        """Returns None when no Pulse Script exists for poster."""
        # Arrange
        poster_id = "nonexistent-poster-id"
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow.return_value = None

        # Act
        result = await repository.get_existing_pulse_script(poster_id)

        # Assert
        assert result is None
        conn.fetchrow.assert_awaited_once()

    # --- Tests for load_context_document ---

    @pytest.mark.asyncio
    async def test_load_context_document_success(
        self, repository: CompilerRepository, mock_pool: MagicMock
    ) -> None:
        """Returns context document when found in vision_analysis table."""
        # Arrange
        poster_id = "test-poster-id"
        expected_context = "Event: Concert at Paradiso\nDate: 2024-03-15"
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow.return_value = {"context_document": expected_context}

        # Act
        result = await repository.load_context_document(poster_id)

        # Assert
        assert result == expected_context
        conn.fetchrow.assert_awaited_once()
        query = conn.fetchrow.call_args[0][0]
        assert "SELECT context_document" in query
        assert "FROM vision_analysis" in query
        assert "WHERE poster_id = $1" in query
        assert conn.fetchrow.call_args[0][1] == poster_id

    @pytest.mark.asyncio
    async def test_load_context_document_missing_row(
        self, repository: CompilerRepository, mock_pool: MagicMock
    ) -> None:
        """Returns None when no vision_analysis row exists for poster."""
        # Arrange
        poster_id = "missing-poster-id"
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow.return_value = None

        # Act
        result = await repository.load_context_document(poster_id)

        # Assert
        assert result is None
        conn.fetchrow.assert_awaited_once()

    # --- Tests for get_compilation_state ---

    @pytest.mark.asyncio
    async def test_get_compilation_state_returns_values(
        self, repository: CompilerRepository, mock_pool: MagicMock
    ) -> None:
        """Returns CompilationState with compiled and context timestamps."""
        poster_id = "test-poster-id"
        compiled_at = object()
        context_updated_at = object()
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow.return_value = {
            "compiled_pulse_script": "# Script",
            "compiled_at": compiled_at,
            "context_updated_at": context_updated_at,
        }

        result = await repository.get_compilation_state(poster_id)

        assert isinstance(result, CompilationState)
        assert result.compiled_pulse_script == "# Script"
        assert result.compiled_at is compiled_at
        assert result.context_updated_at is context_updated_at

    @pytest.mark.asyncio
    async def test_get_compilation_state_missing_row(
        self, repository: CompilerRepository, mock_pool: MagicMock
    ) -> None:
        """Returns empty CompilationState when poster not found."""
        poster_id = "missing-id"
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow.return_value = None

        result = await repository.get_compilation_state(poster_id)

        assert isinstance(result, CompilationState)
        assert result.compiled_pulse_script is None
        assert result.compiled_at is None
        assert result.context_updated_at is None

    @pytest.mark.asyncio
    async def test_load_context_document_empty_field(
        self, repository: CompilerRepository, mock_pool: MagicMock
    ) -> None:
        """Returns None when context_document field is empty/None."""
        # Arrange
        poster_id = "poster-with-empty-context"
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow.return_value = {"context_document": None}

        # Act
        result = await repository.load_context_document(poster_id)

        # Assert
        assert result is None

    @pytest.mark.asyncio
    async def test_load_context_document_empty_string(
        self, repository: CompilerRepository, mock_pool: MagicMock
    ) -> None:
        """Returns None when context_document is empty string."""
        # Arrange
        poster_id = "poster-with-empty-string-context"
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow.return_value = {"context_document": ""}

        # Act
        result = await repository.load_context_document(poster_id)

        # Assert
        assert result is None

    @pytest.mark.asyncio
    async def test_load_poster_region_returns_value(
        self, repository: CompilerRepository, mock_pool: MagicMock
    ) -> None:
        """Returns region when present on poster row."""
        poster_id = "poster-with-region"
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow.return_value = {"region": "US"}

        result = await repository.load_poster_region(poster_id)

        assert result == "US"


    # --- Tests for store_pulse_script ---

    @pytest.mark.asyncio
    async def test_store_pulse_script_updates_posters(
        self, repository: CompilerRepository, mock_pool: MagicMock
    ) -> None:
        """Stores Pulse Script with correct UPDATE query."""
        # Arrange
        poster_id = "test-poster-id"
        pulse_script = "# Pulse Script\n## Events\n- Concert at Paradiso"
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.execute.return_value = "UPDATE 1"

        # Act
        await repository.store_pulse_script(poster_id, pulse_script)

        # Assert
        conn.execute.assert_awaited_once()
        query = conn.execute.call_args[0][0]
        assert "UPDATE posters" in query
        assert "SET compiled_pulse_script = $1" in query
        assert "compiled_at = NOW()" in query
        assert "updated_at = NOW()" in query
        assert "WHERE poster_id = $2" in query
        assert conn.execute.call_args[0][1] == pulse_script
        assert conn.execute.call_args[0][2] == poster_id

    @pytest.mark.asyncio
    async def test_store_compilation_result_updates_all_fields(
        self, repository: CompilerRepository, mock_pool: MagicMock
    ) -> None:
        """store_compilation_result should update script, search_blob, and status atomically."""
        poster_id = "test-poster-id"
        pulse_script = "# Pulse Script"
        search_blob = {"title": "Concert", "venue_city": "Amsterdam"}
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow.return_value = {"venue_data": None}
        conn.execute.return_value = "UPDATE 1"

        await repository.store_compilation_result(
            poster_id,
            pulse_script,
            search_blob,
            status="compiled",
        )

        assert conn.transaction.called
        assert conn.execute.await_count == 4
        executed_queries = [call_args[0][0] for call_args in conn.execute.call_args_list]
        assert any("compiled_pulse_script" in query for query in executed_queries)
        assert any("search_blob" in query for query in executed_queries)
        assert any("SET status" in query for query in executed_queries)
        assert any("UPDATE poster_drafts" in query for query in executed_queries)

    @pytest.mark.asyncio
    async def test_store_compilation_result_calls_status_updater(
        self, mock_pool: MagicMock
    ) -> None:
        """Compilation should delegate status updates to StatusUpdater."""
        poster_id = "test-poster-id"
        pulse_script = "# Pulse Script"
        search_blob = {"title": "Concert", "venue_city": "Amsterdam"}
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow.return_value = {"venue_data": None}

        status_updater = MagicMock()
        status_updater.update_poster_status_with_conn = AsyncMock()
        repository = CompilerRepository(mock_pool, status_updater=status_updater)

        await repository.store_compilation_result(
            poster_id,
            pulse_script,
            search_blob,
            status="compiled",
        )

        status_updater.update_poster_status_with_conn.assert_awaited_once_with(
            conn, poster_id, "compiled"
        )

    # --- Tests for store_search_blob ---

    @pytest.mark.asyncio
    async def test_store_search_blob_valid_data(
        self, repository: CompilerRepository, mock_pool: MagicMock
    ) -> None:
        """Stores search blob with title in JSONB format."""
        # Arrange
        poster_id = "test-poster-id"
        search_blob = {
            "title": "Concert at Paradiso",
            "venue_city": "Amsterdam",
            "artists": ["DJ Shadow"],
        }
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.execute.return_value = "UPDATE 1"

        # Act
        await repository.store_search_blob(poster_id, search_blob)

        # Assert
        conn.execute.assert_awaited_once()
        query = conn.execute.call_args[0][0]
        assert "UPDATE posters" in query
        assert "SET search_blob = $1::jsonb" in query
        assert "updated_at = NOW()" in query
        assert "WHERE poster_id = $2" in query

        # Verify JSON serialization
        stored_json = conn.execute.call_args[0][1]
        assert json.loads(stored_json) == search_blob
        assert conn.execute.call_args[0][2] == poster_id

    @pytest.mark.asyncio
    async def test_store_search_blob_merges_venue_data(
        self, repository: CompilerRepository, mock_pool: MagicMock
    ) -> None:
        """Merges venue_data into search_blob when available."""
        poster_id = "test-poster-id"
        search_blob = {"title": "Concert"}
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow.return_value = {
            "venue_data": {"address": "Street 9", "place_id": "place123"}
        }
        conn.execute.return_value = "UPDATE 1"

        await repository.store_search_blob(poster_id, search_blob)

        stored_json = conn.execute.call_args[0][1]
        stored = json.loads(stored_json)
        assert stored["venue_address"] == "Street 9"
        assert stored["venue_place_id"] == "place123"
        assert stored["venue_maps_url"] == build_google_maps_url(
            None,
            "Street 9",
            "place123",
        )

    @pytest.mark.asyncio
    async def test_store_search_blob_uses_existing_venue_name_for_maps_url(
        self, repository: CompilerRepository, mock_pool: MagicMock
    ) -> None:
        """Uses search_blob venue_name when venue_data lacks it."""
        poster_id = "test-poster-id"
        search_blob = {"title": "Concert", "venue_name": "Wanakam"}
        conn = mock_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow.return_value = {
            "venue_data": {"address": "Street 9", "place_id": "place123"}
        }
        conn.execute.return_value = "UPDATE 1"

        await repository.store_search_blob(poster_id, search_blob)

        stored_json = conn.execute.call_args[0][1]
        stored = json.loads(stored_json)
        assert stored["venue_maps_url"] == build_google_maps_url(
            "Wanakam",
            "Street 9",
            "place123",
        )

    @pytest.mark.asyncio
    async def test_store_search_blob_missing_title_logs_warning(
        self, repository: CompilerRepository, mock_pool: MagicMock, caplog
    ) -> None:
        """Skips store and logs warning when search_blob has no title."""
        # Arrange
        poster_id = "test-poster-id"
        search_blob = {
            "venue_city": "Amsterdam",
            "artists": ["DJ Shadow"],
            # No "title" key
        }
        conn = mock_pool.acquire.return_value.__aenter__.return_value

        # Act
        with caplog.at_level("WARNING"):
            await repository.store_search_blob(poster_id, search_blob)

        # Assert
        conn.execute.assert_not_awaited()
        assert "missing title" in caplog.text.lower()

    @pytest.mark.asyncio
    async def test_store_search_blob_empty_dict_logs_warning(
        self, repository: CompilerRepository, mock_pool: MagicMock, caplog
    ) -> None:
        """Skips store and logs warning when search_blob is empty dict."""
        # Arrange
        poster_id = "test-poster-id"
        search_blob: dict = {}
        conn = mock_pool.acquire.return_value.__aenter__.return_value

        # Act
        with caplog.at_level("WARNING"):
            await repository.store_search_blob(poster_id, search_blob)

        # Assert
        conn.execute.assert_not_awaited()
        assert "missing title" in caplog.text.lower()

    @pytest.mark.asyncio
    async def test_store_search_blob_none_logs_warning(
        self, repository: CompilerRepository, mock_pool: MagicMock, caplog
    ) -> None:
        """Skips store and logs warning when search_blob is None."""
        # Arrange
        poster_id = "test-poster-id"
        conn = mock_pool.acquire.return_value.__aenter__.return_value

        # Act
        with caplog.at_level("WARNING"):
            await repository.store_search_blob(poster_id, None)  # type: ignore[arg-type]

        # Assert
        conn.execute.assert_not_awaited()
        assert "missing title" in caplog.text.lower()

    @pytest.mark.asyncio
    async def test_store_search_blob_empty_title_logs_warning(
        self, repository: CompilerRepository, mock_pool: MagicMock, caplog
    ) -> None:
        """Skips store and logs warning when title is empty string."""
        # Arrange
        poster_id = "test-poster-id"
        search_blob = {
            "title": "",  # Empty string
            "venue_city": "Amsterdam",
        }
        conn = mock_pool.acquire.return_value.__aenter__.return_value

        # Act
        with caplog.at_level("WARNING"):
            await repository.store_search_blob(poster_id, search_blob)

        # Assert
        conn.execute.assert_not_awaited()
        assert "missing title" in caplog.text.lower()


class TestCompilerRepositoryStatusUpdater:
    """Tests for CompilerRepository status updater integration."""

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

    def test_status_updater_created_when_not_provided(self, mock_pool: MagicMock) -> None:
        """Creates StatusUpdater when not provided in constructor."""
        # Act
        repository = CompilerRepository(mock_pool)

        # Assert
        assert repository._status_updater is not None

    def test_status_updater_uses_provided_instance(self, mock_pool: MagicMock) -> None:
        """Uses provided StatusUpdater when passed to constructor."""
        # Arrange
        from local_pulse.pipeline.enrichment.repositories.base_repository import StatusUpdater

        custom_updater = StatusUpdater(mock_pool)

        # Act
        repository = CompilerRepository(mock_pool, status_updater=custom_updater)

        # Assert
        assert repository._status_updater is custom_updater


class TestCompilationState:
    """Tests for CompilationState datetime comparisons."""

    def test_is_current_handles_naive_compiled_vs_aware_context(self) -> None:
        compiled_at = datetime(2026, 1, 7, 12, 0, 0)
        context_updated_at = datetime(2026, 1, 7, 11, 0, 0, tzinfo=timezone.utc)
        state = CompilationState("# Script", compiled_at, context_updated_at)

        assert state.is_current() is True

    def test_is_current_handles_aware_compiled_vs_naive_context(self) -> None:
        compiled_at = datetime(2026, 1, 7, 10, 0, 0, tzinfo=timezone.utc)
        context_updated_at = datetime(2026, 1, 7, 11, 0, 0)
        state = CompilationState("# Script", compiled_at, context_updated_at)

        assert state.is_current() is False

    def test_is_current_converts_naive_using_default_timezone(self) -> None:
        from local_pulse.shared.settings import settings

        default_tz = ZoneInfo(settings.default_timezone)
        target_tz = (
            ZoneInfo("UTC")
            if settings.default_timezone != "UTC"
            else ZoneInfo("Europe/Amsterdam")
        )

        compiled_at_local = datetime(2026, 1, 7, 10, 0, 0, tzinfo=default_tz)
        context_updated_at = compiled_at_local.astimezone(target_tz)
        compiled_at = compiled_at_local.replace(tzinfo=None)

        state = CompilationState("# Script", compiled_at, context_updated_at)

        assert state.is_current() is True
