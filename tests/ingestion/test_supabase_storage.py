"""
Tests for SupabaseStorageBackend

Tests the Supabase Storage backend for poster file uploads
including initialization, file operations, and error handling.
"""

import logging
import os
import tempfile
from unittest.mock import MagicMock, patch

import pytest

from local_pulse.shared.settings import settings

# Constants for testing
TEST_BUCKET_NAME = "test-bucket"
TEST_SUPABASE_URL = "https://test.supabase.co"
TEST_SUPABASE_KEY = "test-service-key"
TEST_FILE_PATH = "accepted/test-poster.jpg"
TEST_CACHE_CONTROL_SECONDS = 3600
TEST_PUBLIC_URL = (
    f"{TEST_SUPABASE_URL}/storage/v1/object/public/{TEST_BUCKET_NAME}/{TEST_FILE_PATH}"
)


@pytest.fixture
def mock_supabase_client():
    """Create a mock Supabase client with storage methods."""
    with patch("local_pulse.ingestion.core.supabase_storage.create_client") as mock_create:
        client = MagicMock()
        storage_bucket = MagicMock()

        # Setup storage.from_(bucket) chain
        client.storage.from_.return_value = storage_bucket
        storage_bucket.get_public_url.return_value = TEST_PUBLIC_URL
        storage_bucket.upload.return_value = None
        storage_bucket.remove.return_value = None
        storage_bucket.list.return_value = []

        mock_create.return_value = client
        yield client


@pytest.fixture(autouse=True)
def supabase_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure Supabase settings are populated for tests that don't patch them explicitly."""
    monkeypatch.setattr(settings, "supabase_url", TEST_SUPABASE_URL)
    monkeypatch.setattr(settings, "supabase_secret_key", TEST_SUPABASE_KEY)


@pytest.fixture
def env_with_credentials():
    """Environment variables with Supabase credentials."""
    return {
        "SUPABASE_URL": TEST_SUPABASE_URL,
        "SUPABASE_SECRET_KEY": TEST_SUPABASE_KEY,
    }


@pytest.fixture
def env_with_bucket(env_with_credentials):
    """Environment variables with bucket name."""
    return {
        **env_with_credentials,
        "SUPABASE_STORAGE_BUCKET": TEST_BUCKET_NAME,
    }


class TestSupabaseStorageBackendInit:
    """Tests for SupabaseStorageBackend initialization."""

    def test_init_with_bucket_name(self, mock_supabase_client, env_with_credentials):
        """Test initialization with explicit bucket name."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        _ = mock_supabase_client

        with (
            patch.dict(os.environ, env_with_credentials, clear=True),
            patch("local_pulse.ingestion.core.supabase_storage.settings.supabase_url", TEST_SUPABASE_URL),
            patch(
                "local_pulse.ingestion.core.supabase_storage.settings.supabase_secret_key",
                TEST_SUPABASE_KEY,
            ),
        ):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        assert backend.bucket_name == TEST_BUCKET_NAME
        assert backend.supabase_url == TEST_SUPABASE_URL
        assert backend.supabase_key == TEST_SUPABASE_KEY

    def test_init_from_env(self, mock_supabase_client, env_with_bucket):
        """Test initialization from environment variable."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        _ = mock_supabase_client

        with (
            patch.dict(os.environ, env_with_bucket, clear=True),
            patch("local_pulse.ingestion.core.supabase_storage.settings.supabase_url", TEST_SUPABASE_URL),
            patch(
                "local_pulse.ingestion.core.supabase_storage.settings.supabase_secret_key",
                TEST_SUPABASE_KEY,
            ),
            patch(
                "local_pulse.ingestion.core.supabase_storage.settings.supabase_storage_bucket",
                TEST_BUCKET_NAME,
            ),
        ):
            backend = SupabaseStorageBackend()

        assert backend.bucket_name == TEST_BUCKET_NAME

    def test_init_missing_bucket(self, mock_supabase_client, env_with_credentials):
        """Test that ValueError is raised when bucket not configured."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        _ = mock_supabase_client

        with (
            patch.dict(os.environ, env_with_credentials, clear=True),
            patch("local_pulse.ingestion.core.supabase_storage.settings.supabase_url", TEST_SUPABASE_URL),
            patch(
                "local_pulse.ingestion.core.supabase_storage.settings.supabase_secret_key",
                TEST_SUPABASE_KEY,
            ),
            patch(
                "local_pulse.ingestion.core.supabase_storage.settings.supabase_storage_bucket",
                None,
            ),
            pytest.raises(ValueError) as exc_info,
        ):
            SupabaseStorageBackend()

        assert "SUPABASE_STORAGE_BUCKET" in str(exc_info.value)

    def test_init_missing_credentials_url(self, mock_supabase_client):
        """Test that ValueError is raised when Supabase URL is missing."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        _ = mock_supabase_client

        env = {"SUPABASE_SECRET_KEY": TEST_SUPABASE_KEY}
        with (
            patch.dict(os.environ, env, clear=True),
            patch("local_pulse.ingestion.core.supabase_storage.settings.supabase_url", None),
            patch(
                "local_pulse.ingestion.core.supabase_storage.settings.supabase_secret_key",
                TEST_SUPABASE_KEY,
            ),
            pytest.raises(ValueError) as exc_info,
        ):
            SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        assert "SUPABASE_URL" in str(exc_info.value)

    def test_init_missing_credentials_key(self, mock_supabase_client):
        """Test that ValueError is raised when Supabase secret key is missing."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        _ = mock_supabase_client

        env = {"SUPABASE_URL": TEST_SUPABASE_URL}
        with (
            patch.dict(os.environ, env, clear=True),
            patch("local_pulse.ingestion.core.supabase_storage.settings.supabase_url", TEST_SUPABASE_URL),
            patch("local_pulse.ingestion.core.supabase_storage.settings.supabase_secret_key", None),
            pytest.raises(ValueError) as exc_info,
        ):
            SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        assert "SUPABASE_SECRET_KEY" in str(exc_info.value)


class TestSupabaseStorageBackendStoreFile:
    """Tests for file upload operations."""

    def test_store_file_success(self, mock_supabase_client, env_with_credentials):
        """Test successful file upload."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        # Create a temporary test file
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(b"fake image content")
            tmp_path = tmp.name

        try:
            result = backend.store_file(tmp_path, TEST_FILE_PATH)

            assert result == TEST_PUBLIC_URL
            # Verify upload was called
            mock_supabase_client.storage.from_.assert_called_with(TEST_BUCKET_NAME)
            mock_supabase_client.storage.from_().upload.assert_called_once()
        finally:
            os.unlink(tmp_path)

    def test_store_file_validates_destination_key(self, mock_supabase_client, env_with_credentials):
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        _ = mock_supabase_client

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(b"fake image content")
            tmp_path = tmp.name

        try:
            with pytest.raises(ValueError, match="path traversal"):
                backend.store_file(tmp_path, "../etc/passwd")
        finally:
            os.unlink(tmp_path)

    def test_store_file_content_type_jpg(self, mock_supabase_client, env_with_credentials):
        """Test correct content type for .jpg files."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(b"fake image content")
            tmp_path = tmp.name

        try:
            backend.store_file(tmp_path, TEST_FILE_PATH)

            # Get the call arguments
            call_args = mock_supabase_client.storage.from_().upload.call_args
            content_type_arg = call_args[0][2]  # Third positional argument
            assert content_type_arg["content-type"] == "image/jpeg"
        finally:
            os.unlink(tmp_path)

    def test_store_file_sets_cache_control(
        self,
        mock_supabase_client,
        env_with_credentials,
    ):
        """Test cache-control is passed to Supabase upload."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        env = {
            **env_with_credentials,
            "SUPABASE_STORAGE_CACHE_CONTROL_SECONDS": str(TEST_CACHE_CONTROL_SECONDS),
        }

        with (
            patch.dict(os.environ, env, clear=True),
            patch(
                "local_pulse.ingestion.core.supabase_storage.settings.supabase_storage_cache_control_seconds",
                TEST_CACHE_CONTROL_SECONDS,
            ),
        ):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

            with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
                tmp.write(b"fake image content")
                tmp_path = tmp.name

            try:
                backend.store_file(tmp_path, TEST_FILE_PATH)

                call_args = mock_supabase_client.storage.from_().upload.call_args
                content_type_arg = call_args[0][2]
                assert content_type_arg["cache-control"] == TEST_CACHE_CONTROL_SECONDS
            finally:
                os.unlink(tmp_path)

    def test_store_file_content_type_png(self, mock_supabase_client, env_with_credentials):
        """Test correct content type for .png files."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp.write(b"fake image content")
            tmp_path = tmp.name

        try:
            backend.store_file(tmp_path, TEST_FILE_PATH)

            call_args = mock_supabase_client.storage.from_().upload.call_args
            content_type_arg = call_args[0][2]
            assert content_type_arg["content-type"] == "image/png"
        finally:
            os.unlink(tmp_path)

    def test_store_file_content_type_webp(self, mock_supabase_client, env_with_credentials):
        """Test correct content type for .webp files."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        with tempfile.NamedTemporaryFile(suffix=".webp", delete=False) as tmp:
            tmp.write(b"fake image content")
            tmp_path = tmp.name

        try:
            backend.store_file(tmp_path, TEST_FILE_PATH)

            call_args = mock_supabase_client.storage.from_().upload.call_args
            content_type_arg = call_args[0][2]
            assert content_type_arg["content-type"] == "image/webp"
        finally:
            os.unlink(tmp_path)

    def test_store_file_content_type_default(self, mock_supabase_client, env_with_credentials):
        """Test default content type for unknown extensions."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        with tempfile.NamedTemporaryFile(suffix=".xyz", delete=False) as tmp:
            tmp.write(b"fake image content")
            tmp_path = tmp.name

        try:
            backend.store_file(tmp_path, TEST_FILE_PATH)

            call_args = mock_supabase_client.storage.from_().upload.call_args
            content_type_arg = call_args[0][2]
            # Default should be image/jpeg
            assert content_type_arg["content-type"] == "image/jpeg"
        finally:
            os.unlink(tmp_path)

    def test_build_upload_options_phase(self, mock_supabase_client, env_with_credentials):
        """Test upload options are composed from content type and cache settings."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with (
            patch.dict(os.environ, env_with_credentials, clear=True),
            patch(
                "local_pulse.ingestion.core.supabase_storage.settings.supabase_storage_cache_control_seconds",
                TEST_CACHE_CONTROL_SECONDS,
            ),
        ):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)
            upload_options = backend._build_upload_options("/tmp/poster.PNG")

        assert upload_options == {
            "content-type": "image/png",
            "cache-control": TEST_CACHE_CONTROL_SECONDS,
        }

    def test_is_duplicate_upload_error_detects_lowercase_duplicate(self):
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        assert SupabaseStorageBackend._is_duplicate_upload_error(Exception("duplicate object key"))
        assert SupabaseStorageBackend._is_duplicate_upload_error(Exception("file already exists"))
        assert not SupabaseStorageBackend._is_duplicate_upload_error(Exception("network error"))

    def test_store_file_duplicate(self, mock_supabase_client, env_with_credentials):
        """Test handling duplicate file upload gracefully."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        # Simulate duplicate error
        mock_supabase_client.storage.from_().upload.side_effect = Exception(
            "Duplicate file already exists"
        )

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(b"fake image content")
            tmp_path = tmp.name

        try:
            result = backend.store_file(tmp_path, TEST_FILE_PATH)

            # Should return public URL for existing file
            assert result == TEST_PUBLIC_URL
        finally:
            os.unlink(tmp_path)

    def test_store_file_duplicate_lowercase_message(
        self,
        mock_supabase_client,
        env_with_credentials,
    ):
        """Test lowercase duplicate errors follow duplicate short-circuit path."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        mock_supabase_client.storage.from_().upload.side_effect = Exception("duplicate key value")

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(b"fake image content")
            tmp_path = tmp.name

        try:
            result = backend.store_file(tmp_path, TEST_FILE_PATH)
            assert result == TEST_PUBLIC_URL
        finally:
            os.unlink(tmp_path)

    def test_store_file_non_duplicate_error(self, mock_supabase_client, env_with_credentials):
        """Test that non-duplicate errors are raised."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        # Simulate non-duplicate error
        mock_supabase_client.storage.from_().upload.side_effect = Exception("Network error")

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(b"fake image content")
            tmp_path = tmp.name

        try:
            with pytest.raises(Exception) as exc_info:
                backend.store_file(tmp_path, TEST_FILE_PATH)

            assert "Network error" in str(exc_info.value)
        finally:
            os.unlink(tmp_path)


class TestSupabaseStorageBackendGetPublicUrl:
    """Tests for getting public URLs."""

    def test_get_public_url(self, mock_supabase_client, env_with_credentials):
        """Test returns correct public URL."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        result = backend.get_public_url(TEST_FILE_PATH)

        assert result == TEST_PUBLIC_URL
        mock_supabase_client.storage.from_.assert_called_with(TEST_BUCKET_NAME)
        mock_supabase_client.storage.from_().get_public_url.assert_called_with(TEST_FILE_PATH)


class TestSupabaseStorageBackendDeleteFile:
    """Tests for file deletion operations."""

    def test_delete_file_success(self, mock_supabase_client, env_with_credentials):
        """Test successful file deletion."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        result = backend.delete_file(TEST_FILE_PATH)

        assert result is True
        mock_supabase_client.storage.from_().remove.assert_called_with([TEST_FILE_PATH])

    def test_delete_file_with_public_url(self, mock_supabase_client, env_with_credentials):
        """Test deletion using a public URL path."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        result = backend.delete_file(TEST_PUBLIC_URL)

        assert result is True
        mock_supabase_client.storage.from_().remove.assert_called_with([TEST_FILE_PATH])

    def test_delete_file_failure(self, mock_supabase_client, env_with_credentials):
        """Test handling deletion errors."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        mock_supabase_client.storage.from_().remove.side_effect = Exception("Deletion failed")

        result = backend.delete_file(TEST_FILE_PATH)

        assert result is False

    def test_delete_file_invalid_public_url(self, mock_supabase_client, env_with_credentials):
        """Test invalid public URL returns False."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        _ = mock_supabase_client

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        invalid_url = "https://test.supabase.co/storage/v1/object/public/other-bucket/file.jpg"
        result = backend.delete_file(invalid_url)

        assert result is False


class TestSupabaseStorageBackendFileExists:
    """Tests for file existence checks."""

    def test_file_exists_true(self, mock_supabase_client, env_with_credentials):
        """Test file exists returns True when file is found."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        # Simulate file exists in listing
        mock_supabase_client.storage.from_().list.return_value = [{"name": "test-poster.jpg"}]

        result = backend.file_exists(TEST_FILE_PATH)

        assert result is True
        mock_supabase_client.storage.from_().list.assert_called_with("accepted")

    def test_file_exists_false(self, mock_supabase_client, env_with_credentials):
        """Test file exists returns False when file is not found."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        # Simulate file not in listing
        mock_supabase_client.storage.from_().list.return_value = [{"name": "other-file.jpg"}]

        result = backend.file_exists(TEST_FILE_PATH)

        assert result is False

    def test_file_exists_empty_directory(self, mock_supabase_client, env_with_credentials):
        """Test file exists returns False for empty directory."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        mock_supabase_client.storage.from_().list.return_value = []

        result = backend.file_exists(TEST_FILE_PATH)

        assert result is False

    def test_file_exists_error_returns_false(self, mock_supabase_client, env_with_credentials):
        """Test file exists returns False on errors."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        mock_supabase_client.storage.from_().list.side_effect = Exception("List failed")

        result = backend.file_exists(TEST_FILE_PATH)

        assert result is False

    def test_file_exists_logs_on_error(self, mock_supabase_client, env_with_credentials, caplog):
        """Test file exists logs errors when listing fails."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        mock_supabase_client.storage.from_().list.side_effect = Exception("List failed")

        with caplog.at_level(logging.ERROR):
            result = backend.file_exists(TEST_FILE_PATH)

        assert result is False
        assert "Supabase Storage list failed" in caplog.text

    def test_file_exists_root_directory(self, mock_supabase_client, env_with_credentials):
        """Test file exists for file at root level."""
        from local_pulse.ingestion.core.supabase_storage import SupabaseStorageBackend

        with patch.dict(os.environ, env_with_credentials, clear=True):
            backend = SupabaseStorageBackend(bucket_name=TEST_BUCKET_NAME)

        # File at root level (no directory)
        mock_supabase_client.storage.from_().list.return_value = [{"name": "root-file.jpg"}]

        result = backend.file_exists("root-file.jpg")

        assert result is True
        # Should call list with empty string for root
        mock_supabase_client.storage.from_().list.assert_called_with("")
