"""
Test Suite for Ingestion API Routes.

Tests the route handlers in apps/ingestion/api/routes.py:
- upload_poster: Main upload endpoint
- health_check: Health check endpoint
- _parse_upload_metadata: Metadata parsing helper
- _build_upload_command: Command building for UploadService
- _upload_result_to_response: Response mapping

Tests for upload orchestration (temp files, enrichment polling):
- Moved to tests/ingestion/test_upload_service.py

Example Usage:
    uv run pytest tests/ingestion/test_ingestion_routes.py -v
"""

import io
import os
from collections.abc import Iterator
from dataclasses import dataclass
from http import HTTPStatus
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from PIL import Image

# =============================================================================
# Fixtures
# =============================================================================


@pytest.fixture
def mock_db_pool() -> MagicMock:
    """Create a mock database pool."""
    pool = MagicMock()
    conn = MagicMock()
    conn.fetchval = AsyncMock(return_value=1)
    conn.executemany = AsyncMock(return_value=None)
    acquire_context = AsyncMock()
    acquire_context.__aenter__.return_value = conn
    acquire_context.__aexit__.return_value = None
    pool.acquire = MagicMock(return_value=acquire_context)
    return pool


@pytest.fixture
def mock_processor() -> MagicMock:
    """Create a mock CombinedProcessor."""
    processor = MagicMock()
    processor.storage_backend = MagicMock()
    return processor


@pytest.fixture
def valid_image_bytes() -> bytes:
    """Create a valid JPEG image for testing."""
    img = Image.new("RGB", (100, 100), color="red")
    buffer = io.BytesIO()
    img.save(buffer, format="JPEG")
    return buffer.getvalue()


@pytest.fixture
def client_with_mocked_auth(
    mock_db_pool: MagicMock, mock_processor: MagicMock, monkeypatch: pytest.MonkeyPatch
) -> Iterator[TestClient]:
    """Create a TestClient with mocked auth and dependencies."""
    from local_pulse.ingestion.api import state
    from local_pulse.ingestion.api.auth import verify_upload_token
    from local_pulse.ingestion.core.upload_service import UploadService
    from local_pulse.ingestion.main import app

    monkeypatch.setenv("LOCAL_MODE", "false")

    # Mock the app state
    state._db_pool = mock_db_pool
    state._combined_processor = mock_processor
    state._upload_service = UploadService(processor=mock_processor, db_pool=mock_db_pool)

    # Override the auth dependency
    async def mock_verify_upload_token() -> str:
        return "test@example.com"

    app.dependency_overrides[verify_upload_token] = mock_verify_upload_token

    client = TestClient(app, raise_server_exceptions=False)
    yield client

    # Clean up dependency override
    app.dependency_overrides.clear()


@pytest.fixture
def client_no_auth_override(
    mock_db_pool: MagicMock,
    mock_processor: MagicMock,
    monkeypatch: pytest.MonkeyPatch,
) -> TestClient:
    """Create a TestClient without mocked auth for auth testing."""
    from local_pulse.ingestion.api import state
    from local_pulse.ingestion.core.upload_service import UploadService
    from local_pulse.ingestion.main import app

    monkeypatch.setenv("LOCAL_MODE", "false")

    # Mock the app state
    state._db_pool = mock_db_pool
    state._combined_processor = mock_processor
    state._upload_service = UploadService(processor=mock_processor, db_pool=mock_db_pool)

    # Clear any overrides
    app.dependency_overrides.clear()

    return TestClient(app, raise_server_exceptions=False)


# =============================================================================
# Mock Processing Result
# =============================================================================


@dataclass
class MockProcessingResult:
    """Mock ProcessingResult for testing."""

    accepted: bool = True
    poster_id: str | None = "test-poster-id"
    poster_url: str | None = "https://example.com/poster.jpg"
    existing_event_url: str | None = None
    event_title: str | None = "Test Event"
    venue_name: str | None = "Test Venue"
    is_duplicate: bool = False
    duplicate_similarity: float | None = None
    vision_completed: bool = True
    message: str = "Poster accepted"


# =============================================================================
# Test: _parse_upload_metadata (Item 9)
# =============================================================================


class TestParseUploadMetadata:
    """Tests for _parse_upload_metadata function."""

    def test_parse_upload_metadata_valid_json_urls(self) -> None:
        """Parses JSON array correctly."""
        from local_pulse.ingestion.api.routes import _parse_upload_metadata

        # Mock the URL validation to avoid DNS resolution
        with patch(
            "local_pulse.ingestion.api.requests.validate_http_url", side_effect=lambda x, **_kw: x
        ):
            result = _parse_upload_metadata(
                user_provided_urls='["https://example.com", "https://test.org"]',
                location_hint="New York",
                venue_place_id=None,
                extra_context="Some context",
                ticketing_url="https://tickets.com/event",
            )

        assert result.user_provided_urls == ["https://example.com", "https://test.org"]
        assert result.location_hint == "New York"
        assert result.extra_context == "Some context"
        assert result.ticketing_url == "https://tickets.com/event"

    def test_parse_upload_metadata_invalid_json(self) -> None:
        """Returns 400 for invalid JSON."""
        from local_pulse.ingestion.api.routes import _parse_upload_metadata

        with pytest.raises(HTTPException) as exc_info:
            _parse_upload_metadata(
                user_provided_urls="not valid json",
                location_hint=None,
                venue_place_id=None,
                extra_context=None,
                ticketing_url=None,
            )

        assert exc_info.value.status_code == HTTPStatus.BAD_REQUEST
        assert "Invalid JSON" in exc_info.value.detail

    def test_parse_upload_metadata_urls_not_array(self) -> None:
        """Returns 400 when URLs not an array."""
        from local_pulse.ingestion.api.routes import _parse_upload_metadata

        with pytest.raises(HTTPException) as exc_info:
            _parse_upload_metadata(
                user_provided_urls='{"url": "https://example.com"}',
                location_hint=None,
                venue_place_id=None,
                extra_context=None,
                ticketing_url=None,
            )

        assert exc_info.value.status_code == HTTPStatus.BAD_REQUEST
        assert "must be a JSON array" in str(exc_info.value.detail)

    def test_parse_upload_metadata_validation_failure(self) -> None:
        """Returns 400 for invalid field values."""
        from local_pulse.ingestion.api.routes import _parse_upload_metadata

        # location_hint with > 255 chars should fail validation
        long_location = "x" * 300

        with pytest.raises(HTTPException) as exc_info:
            _parse_upload_metadata(
                user_provided_urls=None,
                location_hint=long_location,
                venue_place_id=None,
                extra_context=None,
                ticketing_url=None,
            )

        assert exc_info.value.status_code == HTTPStatus.BAD_REQUEST

    def test_parse_upload_metadata_all_none(self) -> None:
        """Accepts all None values."""
        from local_pulse.ingestion.api.routes import _parse_upload_metadata

        result = _parse_upload_metadata(
            user_provided_urls=None,
            location_hint=None,
            venue_place_id=None,
            extra_context=None,
            ticketing_url=None,
        )

        assert result.user_provided_urls is None
        assert result.location_hint is None
        assert result.extra_context is None
        assert result.ticketing_url is None

    def test_parse_upload_metadata_unwraps_form_defaults(self) -> None:
        """Reads values from FastAPI Form defaults via typed parser object."""
        from local_pulse.ingestion.api.routes import _parse_upload_metadata

        class Form:
            def __init__(self, default: str) -> None:
                self.default = default

        with patch(
            "local_pulse.ingestion.api.requests.validate_http_url", side_effect=lambda x, **_kw: x
        ):
            result = _parse_upload_metadata(
                user_provided_urls=Form('["https://example.com"]'),
                location_hint=Form("Berlin"),
                venue_place_id=Form("place-123"),
                extra_context=Form("notes"),
                ticketing_url=Form("https://tickets.example.com"),
            )

        assert result.user_provided_urls == ["https://example.com"]
        assert result.location_hint == "Berlin"
        assert result.venue_place_id == "place-123"
        assert result.extra_context == "notes"
        assert result.ticketing_url == "https://tickets.example.com"


# =============================================================================
# Test: _build_processing_metadata
# =============================================================================


class TestBuildProcessingMetadata:
    """Tests for _build_processing_metadata helper."""

    def test_build_processing_metadata_includes_uploaded_by(self) -> None:
        from local_pulse.ingestion.api.routes import (
            _build_processing_metadata,
            _parse_upload_metadata,
        )

        with patch(
            "local_pulse.ingestion.api.requests.validate_http_url", side_effect=lambda x, **_kw: x
        ):
            metadata = _parse_upload_metadata(
                user_provided_urls='["https://example.com"]',
                location_hint="Berlin",
                venue_place_id="place-123",
                extra_context="extra",
                ticketing_url="https://tickets.example.com",
            )

        result = _build_processing_metadata(metadata, user_email="User@Example.com ")

        assert result["uploaded_by"] == "User@Example.com "
        assert result["user_provided_urls"] == ["https://example.com"]
        assert result["location_hint"] == "Berlin"
        assert result["venue_place_id"] == "place-123"
        assert result["extra_context"] == "extra"
        assert result["ticketing_url"] == "https://tickets.example.com"


# =============================================================================
# Test: _upload_result_to_response
# =============================================================================


class TestUploadResultToResponse:
    """Tests for _upload_result_to_response function."""

    def test_maps_new_poster_result(self) -> None:
        """Correct fields for new poster."""
        from local_pulse.ingestion.api.routes import _upload_result_to_response
        from local_pulse.ingestion.core.types import UploadResult

        result = UploadResult(
            success=True,
            accepted=True,
            poster_id="new-poster-123",
            poster_url="https://example.com/poster.jpg",
            event_url="https://example.com/event/new-poster-123/",
            is_duplicate=False,
            event_title="Concert Tonight",
            venue_name="Madison Square Garden",
            processing_time=1.5,
            vision_completed=True,
            message="Poster accepted",
        )

        response = _upload_result_to_response(result)

        assert response.success is True
        assert response.accepted is True
        assert response.run_id == "new-poster-123"
        assert response.poster_id == "new-poster-123"
        assert response.is_duplicate is False
        assert response.event_title == "Concert Tonight"
        assert response.venue_name == "Madison Square Garden"
        expected_processing_time = 1.5
        assert response.processing_time == expected_processing_time
        assert response.event_url is not None
        assert "new-poster-123" in response.event_url

    def test_maps_duplicate_result(self) -> None:
        """Correct fields for duplicate poster."""
        from local_pulse.ingestion.api.routes import _upload_result_to_response
        from local_pulse.ingestion.core.types import UploadResult

        result = UploadResult(
            success=True,
            accepted=True,
            poster_id="existing-poster-456",
            poster_url="https://example.com/existing.jpg",
            existing_event_url="https://example.com/event/existing",
            is_duplicate=True,
            duplicate_similarity=0.98,
            message="Duplicate detected",
        )

        response = _upload_result_to_response(result)

        assert response.success is True
        assert response.accepted is True
        assert response.is_duplicate is True
        expected_similarity = 0.98
        assert response.duplicate_similarity == expected_similarity
        assert response.existing_event_url == "https://example.com/event/existing"

    def test_maps_failure_result(self) -> None:
        """Correct fields for failed processing."""
        from local_pulse.ingestion.api.routes import _upload_result_to_response
        from local_pulse.ingestion.core.types import UploadResult

        result = UploadResult(
            success=False,
            accepted=False,
            poster_id=None,
            poster_url=None,
            is_duplicate=False,
            vision_completed=False,
            processing_time=0.1,
            message="Processing failed",
        )

        response = _upload_result_to_response(result)

        assert response.success is False
        assert response.accepted is False
        assert response.poster_id is None
        assert response.event_url is None
        assert response.event_title is None
        assert response.venue_name is None


# =============================================================================
# Test: _temp_file_context (now in upload_service)
# =============================================================================


class TestTempFileContext:
    """Tests for _temp_file_context async context manager."""

    @pytest.mark.asyncio
    async def test_temp_file_context_creates_file(self) -> None:
        """Creates temp file with content."""
        from local_pulse.ingestion.core.upload_service import _temp_file_context

        test_content = b"test image content"

        async with _temp_file_context(".jpg", test_content) as temp_path:
            assert os.path.exists(temp_path)
            with open(temp_path, "rb") as f:
                assert f.read() == test_content
            assert temp_path.endswith(".jpg")

    @pytest.mark.asyncio
    async def test_temp_file_context_cleanup(self) -> None:
        """Deletes file after context exits."""
        from local_pulse.ingestion.core.upload_service import _temp_file_context

        test_content = b"test image content"
        saved_path: str = ""

        async with _temp_file_context(".png", test_content) as temp_path:
            saved_path = temp_path
            assert os.path.exists(temp_path)

        # After exiting context, file should be deleted
        assert saved_path != ""
        assert not os.path.exists(saved_path)

    @pytest.mark.asyncio
    async def test_temp_file_context_cleanup_on_exception(self) -> None:
        """Deletes file even on error."""
        from local_pulse.ingestion.core.upload_service import _temp_file_context

        test_content = b"test image content"
        saved_path: str = ""

        with pytest.raises(ValueError, match="intentional error"):
            async with _temp_file_context(".webp", test_content) as temp_path:
                saved_path = temp_path
                assert os.path.exists(temp_path)
                raise ValueError("intentional error")

        # Even after exception, file should be deleted
        assert saved_path != ""
        assert not os.path.exists(saved_path)


# =============================================================================
# Test: _poll_enrichment_if_local_mode (now in upload_service)
# =============================================================================


class TestPollEnrichmentIfLocalMode:
    """Tests for _poll_enrichment_if_local_mode function."""

    @pytest.mark.asyncio
    async def test_poll_enrichment_skips_in_production(self) -> None:
        """Returns immediately when not LOCAL_MODE."""
        from local_pulse.ingestion.core.upload_service import _poll_enrichment_if_local_mode

        with patch.dict(os.environ, {"LOCAL_MODE": "false"}, clear=False):
            result = await _poll_enrichment_if_local_mode(
                poster_id="test-id",
                event_title="Original Title",
                venue_name="Original Venue",
            )

        assert result.event_title == "Original Title"
        assert result.venue_name == "Original Venue"

    @pytest.mark.asyncio
    async def test_poll_enrichment_returns_original_when_not_local(self) -> None:
        """Returns original values when LOCAL_MODE is not set."""
        from local_pulse.ingestion.core.upload_service import _poll_enrichment_if_local_mode

        # Ensure LOCAL_MODE is not "true"
        with (
            patch.dict(os.environ, {}, clear=False),
            patch("local_pulse.ingestion.core.upload_service.settings.local_mode", new=False),
        ):
            os.environ.pop("LOCAL_MODE", None)
            result = await _poll_enrichment_if_local_mode(
                poster_id="test-id",
                event_title="My Event",
                venue_name="My Venue",
            )

        assert result.event_title == "My Event"
        assert result.venue_name == "My Venue"

    @pytest.mark.asyncio
    async def test_poll_enrichment_polls_in_local_mode(self) -> None:
        """Waits for enrichment when LOCAL_MODE=true."""
        from local_pulse.ingestion.core.upload_service import _poll_enrichment_if_local_mode

        # Create mock for EnrichmentPoller
        mock_poller_result = MagicMock()
        mock_poller_result.completed = True
        mock_poller_result.wait_time = 1.0
        mock_poller_result.event_title = "Enriched Title"
        mock_poller_result.venue_name = "Enriched Venue"

        mock_poller = MagicMock()
        mock_poller.wait_for_completion = AsyncMock(return_value=mock_poller_result)

        with (
            patch.dict(os.environ, {"LOCAL_MODE": "true"}, clear=False),
            patch(
                "local_pulse.ingestion.core.upload_service.get_database_pool",
                new_callable=AsyncMock,
            ) as mock_get_pool,
            patch(
                "local_pulse.ingestion.core.upload_service.EnrichmentPoller",
                return_value=mock_poller,
            ),
        ):
            mock_get_pool.return_value = MagicMock()

            result = await _poll_enrichment_if_local_mode(
                poster_id="test-id",
                event_title="Original Title",
                venue_name="Original Venue",
            )

        assert result.event_title == "Enriched Title"
        assert result.venue_name == "Enriched Venue"


# =============================================================================
# Test: health_check (Item 13)
# =============================================================================


class TestHealthCheck:
    """Tests for health_check endpoint."""

    @staticmethod
    def _configure_db_pool(mock_db_pool: MagicMock, *, connected: bool) -> None:
        conn = MagicMock()
        if connected:
            conn.fetchval = AsyncMock(return_value=1)
        else:
            conn.fetchval = AsyncMock(side_effect=Exception("Connection failed"))
        mock_db_pool.acquire.return_value.__aenter__ = AsyncMock(return_value=conn)
        mock_db_pool.acquire.return_value.__aexit__ = AsyncMock(return_value=None)

    def test_health_check_database_connected(
        self, client_with_mocked_auth: TestClient, mock_db_pool: MagicMock
    ) -> None:
        """Returns healthy status when database is connected."""
        from local_pulse.ingestion import __version__

        # Mock successful database query
        self._configure_db_pool(mock_db_pool, connected=True)

        response = client_with_mocked_auth.get("/api/v1/health")

        assert response.status_code == HTTPStatus.OK
        data = response.json()
        assert data["status"] == "healthy"
        assert data["database_connected"] is True
        assert data["version"] == __version__

    def test_health_check_database_disconnected(
        self, client_with_mocked_auth: TestClient, mock_db_pool: MagicMock
    ) -> None:
        """Returns degraded status when database is disconnected."""
        # Mock database failure
        self._configure_db_pool(mock_db_pool, connected=False)

        response = client_with_mocked_auth.get("/api/v1/health")

        assert response.status_code == HTTPStatus.OK
        data = response.json()
        assert data["status"] == "degraded"
        assert data["database_connected"] is False

    def test_health_check_prefixed_path(
        self, client_with_mocked_auth: TestClient, mock_db_pool: MagicMock
    ) -> None:
        """Accepts proxy-prefixed health checks."""
        self._configure_db_pool(mock_db_pool, connected=True)

        response = client_with_mocked_auth.get("/ingestion/api/v1/health")

        assert response.status_code == HTTPStatus.OK
        data = response.json()
        assert data["status"] == "healthy"


# =============================================================================
# Test: upload_poster (Item 2)
# =============================================================================


class TestUploadPoster:
    """Tests for upload_poster endpoint."""

    def test_verify_cli_token_returns_authenticated_email(
        self,
        mock_db_pool: MagicMock,
        mock_processor: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
    ) -> None:
        """Valid tokens can be probed without the upload allowlist."""
        from local_pulse.ingestion.api import state
        from local_pulse.ingestion.api.auth import authenticate_token
        from local_pulse.ingestion.core.upload_service import UploadService
        from local_pulse.ingestion.main import app

        monkeypatch.setenv("LOCAL_MODE", "false")
        state._db_pool = mock_db_pool
        state._combined_processor = mock_processor
        state._upload_service = UploadService(processor=mock_processor, db_pool=mock_db_pool)

        async def mock_authenticate_token() -> str:
            return "test@example.com"

        app.dependency_overrides[authenticate_token] = mock_authenticate_token
        client = TestClient(app, raise_server_exceptions=False)
        try:
            response = client.get("/api/v1/token/verify")
        finally:
            app.dependency_overrides.clear()

        assert response.status_code == HTTPStatus.OK
        assert response.json() == {
            "authenticated": True,
            "email": "test@example.com",
        }

    def test_upload_poster_success(
        self,
        client_with_mocked_auth: TestClient,
        mock_processor: MagicMock,
        valid_image_bytes: bytes,
    ) -> None:
        """Valid poster upload and processing."""
        mock_result = MockProcessingResult(
            accepted=True,
            poster_id="new-poster-id",
            poster_url="https://example.com/poster.jpg",
            event_title="Test Event",
            venue_name="Test Venue",
        )
        mock_processor.process_image = AsyncMock(return_value=mock_result)

        response = client_with_mocked_auth.post(
            "/api/v1/upload",
            files={"file": ("test.jpg", valid_image_bytes, "image/jpeg")},
            headers={"Authorization": "Bearer valid-token"},
        )

        assert response.status_code == HTTPStatus.OK
        data = response.json()
        assert data["success"] is True
        assert data["accepted"] is True
        assert data["run_id"] == "new-poster-id"
        assert data["poster_id"] == "new-poster-id"

    def test_get_run_status_returns_payload(
        self,
        client_with_mocked_auth: TestClient,
        mock_db_pool: MagicMock,
    ) -> None:
        """Returns CLI polling status for an owned poster/run."""
        from local_pulse.shared.settings import settings

        conn = mock_db_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow = AsyncMock(
            return_value={
                "poster_id": "00000000-0000-0000-0000-000000000001",
                "status": "compiled",
                "uploaded_by": "test@example.com",
                "failed_reason": None,
                "published": True,
                "title": "Test Event",
                "is_safe": True,
                "rejection_reason": None,
            }
        )

        response = client_with_mocked_auth.get(
            "/api/v1/runs/00000000-0000-0000-0000-000000000001/status",
        )

        assert response.status_code == HTTPStatus.OK
        assert response.json() == {
            "run_id": "00000000-0000-0000-0000-000000000001",
            "poster_id": "00000000-0000-0000-0000-000000000001",
            "status": "compiled",
            "is_ready": True,
            "is_processing": False,
            "is_rejected": False,
            "rejection_reason": None,
            "is_failed": False,
            "failed_reason": None,
            "title": "Test Event",
            "published": True,
            "event_url": f"{settings.site_url.rstrip('/')}/event/00000000-0000-0000-0000-000000000001/",
            "terminal": True,
        }

    def test_get_run_status_rejects_non_owner(
        self,
        client_with_mocked_auth: TestClient,
        mock_db_pool: MagicMock,
    ) -> None:
        """Run status remains ownership scoped for CLI polling."""
        conn = mock_db_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow = AsyncMock(
            return_value={
                "poster_id": "00000000-0000-0000-0000-000000000001",
                "status": "pending_enrichment",
                "uploaded_by": "other@example.com",
                "failed_reason": None,
                "published": False,
                "title": None,
                "is_safe": True,
                "rejection_reason": None,
            }
        )

        response = client_with_mocked_auth.get(
            "/api/v1/runs/00000000-0000-0000-0000-000000000001/status",
        )

        assert response.status_code == HTTPStatus.FORBIDDEN

    def test_upload_poster_persists_primary_media_row(
        self,
        client_with_mocked_auth: TestClient,
        mock_db_pool: MagicMock,
        mock_processor: MagicMock,
        valid_image_bytes: bytes,
    ) -> None:
        """Persists canonical primary media row payload for accepted image uploads."""
        mock_result = MockProcessingResult(
            accepted=True,
            poster_id="new-poster-id",
            poster_url="https://example.com/poster.jpg",
            event_title="Test Event",
            venue_name="Test Venue",
        )
        mock_processor.process_image = AsyncMock(return_value=mock_result)

        response = client_with_mocked_auth.post(
            "/api/v1/upload",
            files={"file": ("test.jpg", valid_image_bytes, "image/jpeg")},
            headers={"Authorization": "Bearer valid-token"},
        )

        assert response.status_code == HTTPStatus.OK
        conn = mock_db_pool.acquire.return_value.__aenter__.return_value
        assert conn.executemany.await_count == 1
        _, rows = conn.executemany.await_args.args
        assert len(rows) == 1
        primary_row = rows[0]
        assert primary_row[0] == "new-poster-id"
        assert primary_row[1] == "image"
        assert primary_row[2] == "https://example.com/poster.jpg"
        assert primary_row[3] is None
        assert primary_row[4] == 0
        assert primary_row[5] is True
        assert primary_row[6] is None
        assert primary_row[7] is None
        assert primary_row[8] is None

    def test_upload_poster_persists_additional_media_row(
        self,
        client_with_mocked_auth: TestClient,
        mock_db_pool: MagicMock,
        mock_processor: MagicMock,
        valid_image_bytes: bytes,
    ) -> None:
        """Persists canonical additional media rows with configured ordering."""
        mock_processor.process_image = AsyncMock(
            return_value=MockProcessingResult(
                accepted=True,
                poster_id="poster-123",
                poster_url="https://example.com/poster.jpg",
            )
        )
        mock_processor.storage_backend.store_file = MagicMock(
            return_value="https://example.com/extra-media.jpg"
        )

        response = client_with_mocked_auth.post(
            "/api/v1/upload",
            files=[
                ("file", ("test.jpg", valid_image_bytes, "image/jpeg")),
                ("media_files", ("extra.jpg", valid_image_bytes, "image/jpeg")),
            ],
            data={"media_types": '["image"]', "media_order": "[5]"},
            headers={"Authorization": "Bearer valid-token"},
        )

        assert response.status_code == HTTPStatus.OK
        conn = mock_db_pool.acquire.return_value.__aenter__.return_value
        assert conn.executemany.await_count == 1
        _, rows = conn.executemany.await_args.args
        expected_media_rows = 2
        additional_media_sort_order = 5

        assert len(rows) == expected_media_rows
        primary_row, additional_row = rows
        assert primary_row[4] == 0
        assert primary_row[5] is True
        assert additional_row[1] == "image"
        assert additional_row[2] == "https://example.com/extra-media.jpg"
        assert additional_row[4] == additional_media_sort_order
        assert additional_row[5] is False

    def test_upload_poster_missing_auth_header(
        self, client_no_auth_override: TestClient, valid_image_bytes: bytes
    ) -> None:
        """Returns 401 when no Authorization header."""
        response = client_no_auth_override.post(
            "/api/v1/upload",
            files={"file": ("test.jpg", valid_image_bytes, "image/jpeg")},
        )

        # Should get 401 for missing auth
        assert response.status_code == HTTPStatus.UNAUTHORIZED

    def test_upload_poster_invalid_token(
        self, client_no_auth_override: TestClient, valid_image_bytes: bytes
    ) -> None:
        """Returns 401 when JWT token is invalid."""
        response = client_no_auth_override.post(
            "/api/v1/upload",
            files={"file": ("test.jpg", valid_image_bytes, "image/jpeg")},
            headers={"Authorization": "Bearer invalid-token"},
        )

        assert response.status_code == HTTPStatus.UNAUTHORIZED

    def test_upload_poster_accepts_mcp_token(
        self,
        client_no_auth_override: TestClient,
        mock_processor: MagicMock,
        monkeypatch: pytest.MonkeyPatch,
        valid_image_bytes: bytes,
    ) -> None:
        """Accepts lp_mcp bearer tokens on the upload route."""
        from local_pulse.ingestion.core.upload_service import _EnrichmentOutcome
        from local_pulse.shared.settings import settings

        mock_processor.process_image = AsyncMock(return_value=MockProcessingResult())
        monkeypatch.setattr(settings, "upload_allowed_emails", "mcp@example.com")

        with (
            patch.dict(os.environ, {"LOCAL_MODE": "true"}, clear=False),
            patch(
                "local_pulse.ingestion.core.upload_service._poll_enrichment_if_local_mode",
                new=AsyncMock(
                    return_value=_EnrichmentOutcome(
                        event_title="Test Event", venue_name="Test Venue"
                    )
                ),
            ),
            patch(
                "local_pulse.ingestion.api.auth.get_cli_token_settings",
                lambda: SimpleNamespace(write_scope="write"),
            ),
            patch(
                "local_pulse.ingestion.api.auth.authenticate_cli_bearer_token",
                new=AsyncMock(return_value=SimpleNamespace(user_email="mcp@example.com")),
            ),
        ):
            response = client_no_auth_override.post(
                "/api/v1/upload",
                files={"file": ("test.jpg", valid_image_bytes, "image/jpeg")},
                headers={
                    "Authorization": "Bearer lp_mcp_00000000-0000-0000-0000-000000000001_secret"
                },
            )

        assert response.status_code == HTTPStatus.OK

    def test_upload_poster_no_account_quota_gate(
        self,
        client_with_mocked_auth: TestClient,
        mock_processor: MagicMock,
        valid_image_bytes: bytes,
    ) -> None:
        """Uploads are no longer blocked by per-account quota checks."""
        from local_pulse.ingestion.core.upload_service import _EnrichmentOutcome

        mock_processor.process_image = AsyncMock(return_value=MockProcessingResult())

        with (
            patch.dict(os.environ, {"LOCAL_MODE": "true"}, clear=False),
            patch(
                "local_pulse.ingestion.core.upload_service._poll_enrichment_if_local_mode",
                new=AsyncMock(
                    return_value=_EnrichmentOutcome(
                        event_title="Test Event", venue_name="Test Venue"
                    )
                ),
            ),
        ):
            response = client_with_mocked_auth.post(
                "/api/v1/upload",
                files={"file": ("test.jpg", valid_image_bytes, "image/jpeg")},
                headers={"Authorization": "Bearer valid-token"},
            )

        assert response.status_code == HTTPStatus.OK
        assert response.json()["accepted"] is True
        mock_processor.process_image.assert_called_once()

    def test_upload_poster_invalid_image_type(self, client_with_mocked_auth: TestClient) -> None:
        """Returns 400 for non-image files."""
        response = client_with_mocked_auth.post(
            "/api/v1/upload",
            files={"file": ("test.txt", b"not an image", "text/plain")},
            headers={"Authorization": "Bearer valid-token"},
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST
        detail = response.json()["detail"].lower()
        assert "not allowed" in detail or "extension" in detail or "type" in detail

    def test_upload_poster_file_too_large(self, client_with_mocked_auth: TestClient) -> None:
        """Returns 400 for files > 20MB."""
        # Create a file that's too large (>20MB)
        large_content = b"x" * (21 * 1024 * 1024)

        response = client_with_mocked_auth.post(
            "/api/v1/upload",
            files={"file": ("large.jpg", large_content, "image/jpeg")},
            headers={"Authorization": "Bearer valid-token"},
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST
        detail = response.json()["detail"].lower()
        assert "large" in detail or "size" in detail

    def test_upload_poster_corrupt_image(self, client_with_mocked_auth: TestClient) -> None:
        """Returns 400 for invalid image content."""
        # Valid extension but corrupt content
        corrupt_content = b"not a valid image file content"

        response = client_with_mocked_auth.post(
            "/api/v1/upload",
            files={"file": ("corrupt.jpg", corrupt_content, "image/jpeg")},
            headers={"Authorization": "Bearer valid-token"},
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST
        detail = response.json()["detail"].lower()
        assert "image" in detail or "small" in detail or "valid" in detail

    def test_upload_poster_invalid_json_urls(
        self, client_with_mocked_auth: TestClient, valid_image_bytes: bytes
    ) -> None:
        """Returns 400 for malformed user_provided_urls."""
        response = client_with_mocked_auth.post(
            "/api/v1/upload",
            files={"file": ("test.jpg", valid_image_bytes, "image/jpeg")},
            data={"user_provided_urls": "not valid json"},
            headers={"Authorization": "Bearer valid-token"},
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST
        assert "json" in response.json()["detail"].lower()

    def test_upload_poster_rejects_mismatched_media_types(
        self, client_with_mocked_auth: TestClient, valid_image_bytes: bytes
    ) -> None:
        """Returns 400 when media_types does not match the number of extra media files."""
        response = client_with_mocked_auth.post(
            "/api/v1/upload",
            files=[
                ("file", ("test.jpg", valid_image_bytes, "image/jpeg")),
                ("media_files", ("extra.jpg", valid_image_bytes, "image/jpeg")),
            ],
            data={"media_types": '["image","video"]'},
            headers={"Authorization": "Bearer valid-token"},
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST
        assert "media_types length mismatch" in response.json()["detail"]

    def test_upload_poster_rejects_negative_primary_sort_order(
        self, client_with_mocked_auth: TestClient, valid_image_bytes: bytes
    ) -> None:
        """Returns 400 when primary_sort_order is negative."""
        response = client_with_mocked_auth.post(
            "/api/v1/upload",
            files={"file": ("test.jpg", valid_image_bytes, "image/jpeg")},
            data={"primary_sort_order": "-1"},
            headers={"Authorization": "Bearer valid-token"},
        )

        assert response.status_code == HTTPStatus.BAD_REQUEST
        assert response.json()["detail"] == "primary_sort_order must be >= 0"

    def test_upload_poster_pipeline_failure(
        self,
        client_with_mocked_auth: TestClient,
        mock_processor: MagicMock,
        valid_image_bytes: bytes,
    ) -> None:
        """Returns 500 when processing pipeline fails."""
        mock_processor.process_image = AsyncMock(side_effect=Exception("Pipeline crashed"))

        response = client_with_mocked_auth.post(
            "/api/v1/upload",
            files={"file": ("test.jpg", valid_image_bytes, "image/jpeg")},
            headers={"Authorization": "Bearer valid-token"},
        )

        assert response.status_code == HTTPStatus.INTERNAL_SERVER_ERROR
        assert "pipeline" in response.json()["detail"].lower()

    @pytest.mark.asyncio
    async def test_upload_poster_local_mode_polls_enrichment(self) -> None:
        """Polls for completion in LOCAL_MODE."""
        from local_pulse.ingestion.core.upload_service import _poll_enrichment_if_local_mode

        mock_poller_result = MagicMock()
        mock_poller_result.completed = True
        mock_poller_result.wait_time = 2.0
        mock_poller_result.event_title = "Polled Title"
        mock_poller_result.venue_name = "Polled Venue"

        mock_poller = MagicMock()
        mock_poller.wait_for_completion = AsyncMock(return_value=mock_poller_result)

        with (
            patch.dict(os.environ, {"LOCAL_MODE": "true"}, clear=False),
            patch(
                "local_pulse.ingestion.core.upload_service.get_database_pool",
                new_callable=AsyncMock,
            ),
            patch(
                "local_pulse.ingestion.core.upload_service.EnrichmentPoller",
                return_value=mock_poller,
            ),
        ):
            result = await _poll_enrichment_if_local_mode(
                poster_id="test-id",
                event_title="Original",
                venue_name="Original",
            )

            assert result.event_title == "Polled Title"
            assert result.venue_name == "Polled Venue"
            mock_poller.wait_for_completion.assert_called_once_with("test-id")

    def test_upload_poster_returns_enrichment_result_in_local_mode(
        self,
        client_with_mocked_auth: TestClient,
        mock_processor: MagicMock,
        valid_image_bytes: bytes,
    ) -> None:
        """Upload endpoint returns enriched title/venue when LOCAL_MODE is enabled."""
        mock_processor.process_image = AsyncMock(
            return_value=MockProcessingResult(
                accepted=True,
                poster_id="poster-123",
                event_title="Original Title",
                venue_name="Original Venue",
            )
        )

        mock_poller_result = MagicMock()
        mock_poller_result.completed = True
        mock_poller_result.wait_time = 1.0
        mock_poller_result.event_title = "Enriched Title"
        mock_poller_result.venue_name = "Enriched Venue"

        mock_poller = MagicMock()
        mock_poller.wait_for_completion = AsyncMock(return_value=mock_poller_result)

        with (
            patch.dict(os.environ, {"LOCAL_MODE": "true"}, clear=False),
            patch(
                "local_pulse.ingestion.core.upload_service.get_database_pool",
                new_callable=AsyncMock,
            ),
            patch(
                "local_pulse.ingestion.core.upload_service.EnrichmentPoller",
                return_value=mock_poller,
            ),
        ):
            response = client_with_mocked_auth.post(
                "/api/v1/upload",
                files={"file": ("test.jpg", valid_image_bytes, "image/jpeg")},
                headers={"Authorization": "Bearer valid-token"},
            )

        assert response.status_code == HTTPStatus.OK
        payload = response.json()
        assert payload["event_title"] == "Enriched Title"
        assert payload["venue_name"] == "Enriched Venue"


class TestRunStatus:
    def test_get_run_status_returns_owned_poster_status(
        self,
        client_with_mocked_auth: TestClient,
        mock_db_pool: MagicMock,
    ) -> None:
        from local_pulse.shared.settings import settings

        conn = mock_db_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow = AsyncMock(
            return_value={
                "poster_id": "00000000-0000-0000-0000-000000000123",
                "status": "compiled",
                "uploaded_by": "test@example.com",
                "failed_reason": None,
                "published": True,
                "title": "Run Status Event",
                "is_safe": True,
                "rejection_reason": None,
            }
        )

        response = client_with_mocked_auth.get(
            "/api/v1/runs/00000000-0000-0000-0000-000000000123/status"
        )

        assert response.status_code == HTTPStatus.OK
        assert response.json() == {
            "run_id": "00000000-0000-0000-0000-000000000123",
            "poster_id": "00000000-0000-0000-0000-000000000123",
            "status": "compiled",
            "is_ready": True,
            "is_processing": False,
            "is_rejected": False,
            "rejection_reason": None,
            "is_failed": False,
            "failed_reason": None,
            "title": "Run Status Event",
            "published": True,
            "event_url": f"{settings.site_url.rstrip('/')}/event/00000000-0000-0000-0000-000000000123/",
            "terminal": True,
        }

    def test_get_run_status_returns_not_found_for_missing_run(
        self,
        client_with_mocked_auth: TestClient,
        mock_db_pool: MagicMock,
    ) -> None:
        conn = mock_db_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow = AsyncMock(return_value=None)

        response = client_with_mocked_auth.get(
            "/api/v1/runs/00000000-0000-0000-0000-000000000999/status"
        )

        assert response.status_code == HTTPStatus.NOT_FOUND
        assert response.json()["detail"] == "Ingest run not found"

    def test_get_run_status_defaults_null_published_to_true(
        self,
        client_with_mocked_auth: TestClient,
        mock_db_pool: MagicMock,
    ) -> None:
        conn = mock_db_pool.acquire.return_value.__aenter__.return_value
        conn.fetchrow = AsyncMock(
            return_value={
                "poster_id": "00000000-0000-0000-0000-000000000123",
                "status": "pending_enrichment",
                "uploaded_by": "test@example.com",
                "failed_reason": None,
                "published": None,
                "title": None,
                "is_safe": True,
                "rejection_reason": None,
            }
        )

        response = client_with_mocked_auth.get(
            "/api/v1/runs/00000000-0000-0000-0000-000000000123/status"
        )

        assert response.status_code == HTTPStatus.OK
        assert response.json()["published"] is True
        assert response.json()["terminal"] is False

    def test_get_run_status_rejects_malformed_run_id(
        self,
        client_with_mocked_auth: TestClient,
        mock_db_pool: MagicMock,
    ) -> None:
        conn = mock_db_pool.acquire.return_value.__aenter__.return_value

        response = client_with_mocked_auth.get("/api/v1/runs/not-a-uuid/status")

        assert response.status_code == HTTPStatus.UNPROCESSABLE_ENTITY
        conn.fetchrow.assert_not_called()
