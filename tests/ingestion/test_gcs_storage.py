"""
Tests for GCSStorageBackend.

Purpose:
    Tests for Google Cloud Storage backend functionality including
    initialization, file uploads, path traversal protection, and URL generation.
"""

import sys
from unittest.mock import MagicMock, patch

import pytest


@pytest.fixture
def mock_gcs_client() -> MagicMock:
    """Create a mock GCS client for testing."""
    client = MagicMock()
    bucket = MagicMock()
    client.bucket.return_value = bucket
    return client


@pytest.fixture
def mock_blob() -> MagicMock:
    """Create a mock blob for testing uploads."""
    return MagicMock()


@pytest.fixture
def mock_storage_module() -> MagicMock:
    """Create a mock storage module for patching."""
    mock_storage = MagicMock()
    return mock_storage


class TestGCSStorageBackendInit:
    """Tests for GCSStorageBackend initialization."""

    def test_gcs_storage_init_success(
        self, mock_gcs_client: MagicMock, mock_storage_module: MagicMock
    ) -> None:
        """Test successful initialization with bucket name and injected client."""
        with patch.dict(sys.modules, {"google.cloud.storage": mock_storage_module}):
            # Clear any cached import
            if "local_pulse.ingestion.core.gcs_storage" in sys.modules:
                del sys.modules["local_pulse.ingestion.core.gcs_storage"]

            from local_pulse.ingestion.core.gcs_storage import GCSStorageBackend

            backend = GCSStorageBackend(
                bucket_name="test-bucket",
                client=mock_gcs_client,
            )

            assert backend.bucket_name == "test-bucket"
            assert backend.client is mock_gcs_client
            mock_gcs_client.bucket.assert_called_once_with("test-bucket")

    def test_gcs_storage_init_creates_default_client(self) -> None:
        """Test initialization creates default client when none provided."""
        mock_client = MagicMock()
        mock_bucket = MagicMock()
        mock_client.bucket.return_value = mock_bucket

        with patch("google.cloud.storage.Client", return_value=mock_client) as mock_client_class:
            from local_pulse.ingestion.core.gcs_storage import GCSStorageBackend

            backend = GCSStorageBackend(bucket_name="test-bucket")

            assert backend.bucket_name == "test-bucket"
            mock_client_class.assert_called_once()
            mock_client.bucket.assert_called_once_with("test-bucket")


class TestGCSStorageBackendStoreFile:
    """Tests for GCSStorageBackend.store_file method."""

    def test_gcs_storage_store_file_success(
        self,
        mock_gcs_client: MagicMock,
        mock_blob: MagicMock,
        mock_storage_module: MagicMock,
    ) -> None:
        """Test successful file upload to GCS."""
        mock_bucket = mock_gcs_client.bucket.return_value
        mock_bucket.blob.return_value = mock_blob

        with patch.dict(sys.modules, {"google.cloud.storage": mock_storage_module}):
            if "local_pulse.ingestion.core.gcs_storage" in sys.modules:
                del sys.modules["local_pulse.ingestion.core.gcs_storage"]

            from local_pulse.ingestion.core.gcs_storage import GCSStorageBackend

            backend = GCSStorageBackend(
                bucket_name="test-bucket",
                client=mock_gcs_client,
            )

            result = backend.store_file(
                source_path="/tmp/test-image.jpg",
                destination_key="posters/2024/test-image.jpg",
            )

            assert result == "gs://test-bucket/posters/2024/test-image.jpg"
            mock_bucket.blob.assert_called_once_with("posters/2024/test-image.jpg")
            mock_blob.upload_from_filename.assert_called_once_with("/tmp/test-image.jpg")

    def test_gcs_storage_store_file_validates_path_traversal_dotdot(
        self, mock_gcs_client: MagicMock, mock_storage_module: MagicMock
    ) -> None:
        """Test that path traversal attempts with '..' are rejected."""
        with patch.dict(sys.modules, {"google.cloud.storage": mock_storage_module}):
            if "local_pulse.ingestion.core.gcs_storage" in sys.modules:
                del sys.modules["local_pulse.ingestion.core.gcs_storage"]

            from local_pulse.ingestion.core.gcs_storage import GCSStorageBackend

            backend = GCSStorageBackend(
                bucket_name="test-bucket",
                client=mock_gcs_client,
            )

            with pytest.raises(ValueError, match="path traversal"):
                backend.store_file(
                    source_path="/tmp/test.jpg",
                    destination_key="../etc/passwd",
                )

    def test_gcs_storage_store_file_validates_path_absolute(
        self, mock_gcs_client: MagicMock, mock_storage_module: MagicMock
    ) -> None:
        """Test that absolute paths as destination keys are rejected."""
        with patch.dict(sys.modules, {"google.cloud.storage": mock_storage_module}):
            if "local_pulse.ingestion.core.gcs_storage" in sys.modules:
                del sys.modules["local_pulse.ingestion.core.gcs_storage"]

            from local_pulse.ingestion.core.gcs_storage import GCSStorageBackend

            backend = GCSStorageBackend(
                bucket_name="test-bucket",
                client=mock_gcs_client,
            )

            with pytest.raises(ValueError, match="path traversal"):
                backend.store_file(
                    source_path="/tmp/test.jpg",
                    destination_key="/etc/passwd",
                )

    def test_gcs_storage_store_file_validates_embedded_traversal(
        self, mock_gcs_client: MagicMock, mock_storage_module: MagicMock
    ) -> None:
        """Test that embedded path traversal attempts are rejected."""
        with patch.dict(sys.modules, {"google.cloud.storage": mock_storage_module}):
            if "local_pulse.ingestion.core.gcs_storage" in sys.modules:
                del sys.modules["local_pulse.ingestion.core.gcs_storage"]

            from local_pulse.ingestion.core.gcs_storage import GCSStorageBackend

            backend = GCSStorageBackend(
                bucket_name="test-bucket",
                client=mock_gcs_client,
            )

            with pytest.raises(ValueError, match="path traversal"):
                backend.store_file(
                    source_path="/tmp/test.jpg",
                    destination_key="posters/../../../etc/passwd",
                )


class TestGCSStorageBackendGetPublicUrl:
    """Tests for GCSStorageBackend.get_public_url method."""

    def test_gcs_storage_get_public_url(
        self, mock_gcs_client: MagicMock, mock_storage_module: MagicMock
    ) -> None:
        """Test getting public URL for a file path without gs:// prefix."""
        with patch.dict(sys.modules, {"google.cloud.storage": mock_storage_module}):
            if "local_pulse.ingestion.core.gcs_storage" in sys.modules:
                del sys.modules["local_pulse.ingestion.core.gcs_storage"]

            from local_pulse.ingestion.core.gcs_storage import GCSStorageBackend

            backend = GCSStorageBackend(
                bucket_name="test-bucket",
                client=mock_gcs_client,
            )

            result = backend.get_public_url("posters/2024/test-image.jpg")

            assert (
                result == "https://storage.googleapis.com/test-bucket/posters/2024/test-image.jpg"
            )

    def test_gcs_storage_get_public_url_strips_gs_prefix(
        self, mock_gcs_client: MagicMock, mock_storage_module: MagicMock
    ) -> None:
        """Test that gs:// prefix is stripped when generating public URL."""
        with patch.dict(sys.modules, {"google.cloud.storage": mock_storage_module}):
            if "local_pulse.ingestion.core.gcs_storage" in sys.modules:
                del sys.modules["local_pulse.ingestion.core.gcs_storage"]

            from local_pulse.ingestion.core.gcs_storage import GCSStorageBackend

            backend = GCSStorageBackend(
                bucket_name="test-bucket",
                client=mock_gcs_client,
            )

            result = backend.get_public_url("gs://test-bucket/posters/2024/test-image.jpg")

            assert (
                result == "https://storage.googleapis.com/test-bucket/posters/2024/test-image.jpg"
            )

    def test_gcs_storage_get_public_url_different_bucket_prefix_not_stripped(
        self, mock_gcs_client: MagicMock, mock_storage_module: MagicMock
    ) -> None:
        """Test that gs:// prefix from a different bucket is NOT stripped."""
        with patch.dict(sys.modules, {"google.cloud.storage": mock_storage_module}):
            if "local_pulse.ingestion.core.gcs_storage" in sys.modules:
                del sys.modules["local_pulse.ingestion.core.gcs_storage"]

            from local_pulse.ingestion.core.gcs_storage import GCSStorageBackend

            backend = GCSStorageBackend(
                bucket_name="test-bucket",
                client=mock_gcs_client,
            )

            # A gs:// path from a DIFFERENT bucket should not be stripped
            result = backend.get_public_url("gs://other-bucket/some/path.jpg")

        assert (
            result == "https://storage.googleapis.com/test-bucket/gs://other-bucket/some/path.jpg"
        )


class TestGCSStorageBackendDeleteFile:
    """Tests for GCSStorageBackend.delete_file method."""

    def test_gcs_storage_delete_file_gs_path(
        self, mock_gcs_client: MagicMock, mock_blob: MagicMock, mock_storage_module: MagicMock
    ) -> None:
        """Test deleting a file using gs:// path."""
        mock_bucket = mock_gcs_client.bucket.return_value
        mock_bucket.blob.return_value = mock_blob

        with patch.dict(sys.modules, {"google.cloud.storage": mock_storage_module}):
            if "local_pulse.ingestion.core.gcs_storage" in sys.modules:
                del sys.modules["local_pulse.ingestion.core.gcs_storage"]

            from local_pulse.ingestion.core.gcs_storage import GCSStorageBackend

            backend = GCSStorageBackend(bucket_name="test-bucket", client=mock_gcs_client)

            result = backend.delete_file("gs://test-bucket/posters/2024/test-image.jpg")

            assert result is True
            mock_bucket.blob.assert_called_once_with("posters/2024/test-image.jpg")
            mock_blob.delete.assert_called_once()

    def test_gcs_storage_delete_file_https_path(
        self, mock_gcs_client: MagicMock, mock_blob: MagicMock, mock_storage_module: MagicMock
    ) -> None:
        """Test deleting a file using https URL path."""
        mock_bucket = mock_gcs_client.bucket.return_value
        mock_bucket.blob.return_value = mock_blob

        with patch.dict(sys.modules, {"google.cloud.storage": mock_storage_module}):
            if "local_pulse.ingestion.core.gcs_storage" in sys.modules:
                del sys.modules["local_pulse.ingestion.core.gcs_storage"]

            from local_pulse.ingestion.core.gcs_storage import GCSStorageBackend

            backend = GCSStorageBackend(bucket_name="test-bucket", client=mock_gcs_client)

            result = backend.delete_file(
                "https://storage.googleapis.com/test-bucket/posters/2024/test-image.jpg"
            )

            assert result is True
            mock_bucket.blob.assert_called_once_with("posters/2024/test-image.jpg")
            mock_blob.delete.assert_called_once()

    def test_gcs_storage_delete_file_not_found(
        self, mock_gcs_client: MagicMock, mock_blob: MagicMock, mock_storage_module: MagicMock
    ) -> None:
        """Test delete returns True when GCS reports not found."""
        mock_bucket = mock_gcs_client.bucket.return_value
        mock_bucket.blob.return_value = mock_blob

        class FakeNotFound(Exception):
            """Fake NotFound exception for testing."""

        mock_blob.delete.side_effect = FakeNotFound("missing")

        mock_exceptions = MagicMock()
        mock_exceptions.NotFound = FakeNotFound

        with patch.dict(
            sys.modules,
            {
                "google.cloud.storage": mock_storage_module,
                "google.api_core.exceptions": mock_exceptions,
            },
        ):
            if "local_pulse.ingestion.core.gcs_storage" in sys.modules:
                del sys.modules["local_pulse.ingestion.core.gcs_storage"]

            from local_pulse.ingestion.core.gcs_storage import GCSStorageBackend

            backend = GCSStorageBackend(bucket_name="test-bucket", client=mock_gcs_client)

            result = backend.delete_file("gs://test-bucket/posters/2024/test-image.jpg")

            assert result is True

    def test_gcs_storage_delete_file_not_found_by_isinstance_when_class_name_changes(
        self, mock_gcs_client: MagicMock, mock_blob: MagicMock, mock_storage_module: MagicMock
    ) -> None:
        """Test delete remains idempotent when NotFound subclass name does not include notfound."""
        mock_bucket = mock_gcs_client.bucket.return_value
        mock_bucket.blob.return_value = mock_blob

        class FakeNotFound(Exception):
            """Base NotFound exception for testing."""

        class MissingBlobError(FakeNotFound):
            """Subclass name intentionally does not include notfound."""

        mock_blob.delete.side_effect = MissingBlobError("missing")

        mock_exceptions = MagicMock()
        mock_exceptions.NotFound = FakeNotFound
        mock_api_core = MagicMock()
        mock_api_core.exceptions = mock_exceptions

        with patch.dict(
            sys.modules,
            {
                "google.cloud.storage": mock_storage_module,
                "google.api_core": mock_api_core,
                "google.api_core.exceptions": mock_exceptions,
            },
        ):
            if "local_pulse.ingestion.core.gcs_storage" in sys.modules:
                del sys.modules["local_pulse.ingestion.core.gcs_storage"]

            from local_pulse.ingestion.core.gcs_storage import GCSStorageBackend

            backend = GCSStorageBackend(bucket_name="test-bucket", client=mock_gcs_client)

            result = backend.delete_file("gs://test-bucket/posters/2024/test-image.jpg")

            assert result is True

    def test_gcs_storage_delete_file_error(
        self, mock_gcs_client: MagicMock, mock_blob: MagicMock, mock_storage_module: MagicMock
    ) -> None:
        """Test delete returns False on unexpected errors."""
        mock_bucket = mock_gcs_client.bucket.return_value
        mock_bucket.blob.return_value = mock_blob
        mock_blob.delete.side_effect = Exception("boom")

        mock_exceptions = MagicMock()
        mock_exceptions.NotFound = type("NotFound", (Exception,), {})

        with patch.dict(
            sys.modules,
            {
                "google.cloud.storage": mock_storage_module,
                "google.api_core.exceptions": mock_exceptions,
            },
        ):
            if "local_pulse.ingestion.core.gcs_storage" in sys.modules:
                del sys.modules["local_pulse.ingestion.core.gcs_storage"]

            from local_pulse.ingestion.core.gcs_storage import GCSStorageBackend

            backend = GCSStorageBackend(bucket_name="test-bucket", client=mock_gcs_client)

            result = backend.delete_file("gs://test-bucket/posters/2024/test-image.jpg")

            assert result is False
