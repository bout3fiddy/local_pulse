"""
Test Suite for Ingestion API Routes.

Tests the route handlers in src/local_pulse/ingestion/api/routes.py:
- verify_cli_token: Token verification endpoint
- upload_poster: Legacy upload endpoint (retired — 410)
- get_run_status: CLI polling status endpoint
- health_check: Health check endpoint

Tests for upload orchestration (temp files):
- See tests/ingestion/test_upload_service.py

Example Usage:
    uv run pytest tests/ingestion/test_ingestion_routes.py -v
"""

import io
import os
from collections.abc import Iterator
from http import HTTPStatus
from unittest.mock import AsyncMock, MagicMock

import pytest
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
    from local_pulse.ingestion.api.auth import authenticate_token, verify_upload_token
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

    app.dependency_overrides[authenticate_token] = mock_verify_upload_token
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
    """Tests for upload_poster endpoint (retired — always 410)."""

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

    def test_upload_endpoint_returns_410(
        self,
        client_with_mocked_auth: TestClient,
        valid_image_bytes: bytes,
    ) -> None:
        """POST /api/v1/upload is permanently retired."""
        response = client_with_mocked_auth.post(
            "/api/v1/upload",
            files={"file": ("test.jpg", valid_image_bytes, "image/jpeg")},
            headers={"Authorization": "Bearer valid-token"},
        )

        assert response.status_code == HTTPStatus.GONE
        assert response.json()["detail"]["error"] == "endpoint_retired"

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
