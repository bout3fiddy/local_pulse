"""
Tests for R2StorageBackend

Tests the Cloudflare R2 storage backend for poster file uploads
including initialization, file operations, and error handling.
"""

import os
import tempfile
from unittest.mock import MagicMock, patch

import pytest

from local_pulse.shared.settings import settings

TEST_BUCKET_NAME = "test-bucket"
TEST_ACCOUNT_ID = "test-account-id"
TEST_ACCESS_KEY_ID = "test-access-key"
TEST_SECRET_ACCESS_KEY = "test-secret-key"  # noqa: S105
TEST_PUBLIC_URL = "https://cdn.example.com"
TEST_FILE_PATH = "accepted/test-poster.jpg"
TEST_EXPECTED_PUBLIC_URL = f"{TEST_PUBLIC_URL}/{TEST_FILE_PATH}"


@pytest.fixture(autouse=True)
def r2_settings_defaults(monkeypatch: pytest.MonkeyPatch) -> None:
    """Ensure R2 settings are populated for tests."""
    monkeypatch.setattr(settings, "r2_account_id", TEST_ACCOUNT_ID)
    monkeypatch.setattr(settings, "r2_access_key_id", TEST_ACCESS_KEY_ID)
    monkeypatch.setattr(settings, "r2_secret_access_key", TEST_SECRET_ACCESS_KEY)
    monkeypatch.setattr(settings, "r2_public_url", TEST_PUBLIC_URL)


@pytest.fixture
def mock_s3_client():
    """Create a mock S3 client."""
    client = MagicMock()
    client.put_object.return_value = {}
    client.delete_object.return_value = {}
    client.head_object.return_value = {
        "ContentLength": 1024,
        "ContentType": "image/jpeg",
    }
    # Set up exceptions namespace for head_object 404 detection
    error_class = type("ClientError", (Exception,), {})
    client.exceptions = MagicMock()
    client.exceptions.ClientError = error_class
    return client


class TestR2StorageBackendInit:
    """Tests for R2StorageBackend initialization."""

    def test_init_with_explicit_params(self, mock_s3_client):
        from local_pulse.ingestion.core.r2_storage import R2StorageBackend

        backend = R2StorageBackend(
            bucket_name=TEST_BUCKET_NAME,
            account_id=TEST_ACCOUNT_ID,
            access_key_id=TEST_ACCESS_KEY_ID,
            secret_access_key=TEST_SECRET_ACCESS_KEY,
            public_url=TEST_PUBLIC_URL,
            client=mock_s3_client,
        )

        assert backend.bucket_name == TEST_BUCKET_NAME
        assert backend.public_url == TEST_PUBLIC_URL

    def test_init_from_settings(self, mock_s3_client):
        from local_pulse.ingestion.core.r2_storage import R2StorageBackend

        backend = R2StorageBackend(
            bucket_name=TEST_BUCKET_NAME,
            client=mock_s3_client,
        )

        assert backend.bucket_name == TEST_BUCKET_NAME

    def test_init_missing_account_id_raises(self, monkeypatch):
        from local_pulse.ingestion.core.r2_storage import R2StorageBackend

        monkeypatch.setattr(settings, "r2_account_id", None)

        with pytest.raises(ValueError, match="R2_ACCOUNT_ID"):
            R2StorageBackend(
                bucket_name=TEST_BUCKET_NAME,
                account_id=None,
            )


class TestR2StorageBackendStoreFile:
    """Tests for file upload operations."""

    def test_store_file_success(self, mock_s3_client):
        from local_pulse.ingestion.core.r2_storage import R2StorageBackend

        backend = R2StorageBackend(
            bucket_name=TEST_BUCKET_NAME,
            public_url=TEST_PUBLIC_URL,
            client=mock_s3_client,
        )

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(b"fake image content")
            tmp_path = tmp.name

        try:
            result = backend.store_file(tmp_path, TEST_FILE_PATH)
            assert result == TEST_EXPECTED_PUBLIC_URL
            mock_s3_client.put_object.assert_called_once()
            call_kwargs = mock_s3_client.put_object.call_args.kwargs
            assert call_kwargs["Bucket"] == TEST_BUCKET_NAME
            assert call_kwargs["Key"] == TEST_FILE_PATH
            assert call_kwargs["ContentType"] == "image/jpeg"
        finally:
            os.unlink(tmp_path)

    def test_store_file_validates_destination_key(self, mock_s3_client):
        from local_pulse.ingestion.core.r2_storage import R2StorageBackend

        backend = R2StorageBackend(
            bucket_name=TEST_BUCKET_NAME,
            client=mock_s3_client,
        )

        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(b"fake image content")
            tmp_path = tmp.name

        try:
            with pytest.raises(ValueError, match="path traversal"):
                backend.store_file(tmp_path, "../etc/passwd")
        finally:
            os.unlink(tmp_path)

    def test_store_file_content_type_png(self, mock_s3_client):
        from local_pulse.ingestion.core.r2_storage import R2StorageBackend

        backend = R2StorageBackend(
            bucket_name=TEST_BUCKET_NAME,
            client=mock_s3_client,
        )

        with tempfile.NamedTemporaryFile(suffix=".png", delete=False) as tmp:
            tmp.write(b"fake image content")
            tmp_path = tmp.name

        try:
            backend.store_file(tmp_path, TEST_FILE_PATH)
            call_kwargs = mock_s3_client.put_object.call_args.kwargs
            assert call_kwargs["ContentType"] == "image/png"
        finally:
            os.unlink(tmp_path)


class TestR2StorageBackendGetPublicUrl:
    """Tests for getting public URLs."""

    def test_get_public_url_with_custom_domain(self, mock_s3_client):
        from local_pulse.ingestion.core.r2_storage import R2StorageBackend

        backend = R2StorageBackend(
            bucket_name=TEST_BUCKET_NAME,
            public_url=TEST_PUBLIC_URL,
            client=mock_s3_client,
        )

        result = backend.get_public_url(TEST_FILE_PATH)
        assert result == TEST_EXPECTED_PUBLIC_URL

    def test_get_public_url_without_custom_domain(self, mock_s3_client):
        from local_pulse.ingestion.core.r2_storage import R2StorageBackend

        backend = R2StorageBackend(
            bucket_name=TEST_BUCKET_NAME,
            public_url="",
            client=mock_s3_client,
        )

        result = backend.get_public_url(TEST_FILE_PATH)
        assert result == f"https://{TEST_BUCKET_NAME}.r2.dev/{TEST_FILE_PATH}"


class TestR2StorageBackendDeleteFile:
    """Tests for file deletion operations."""

    def test_delete_file_success(self, mock_s3_client):
        from local_pulse.ingestion.core.r2_storage import R2StorageBackend

        backend = R2StorageBackend(
            bucket_name=TEST_BUCKET_NAME,
            client=mock_s3_client,
        )

        result = backend.delete_file(TEST_FILE_PATH)
        assert result is True
        mock_s3_client.delete_object.assert_called_once()

    def test_delete_file_failure(self, mock_s3_client):
        from local_pulse.ingestion.core.r2_storage import R2StorageBackend

        backend = R2StorageBackend(
            bucket_name=TEST_BUCKET_NAME,
            client=mock_s3_client,
        )

        mock_s3_client.delete_object.side_effect = Exception("Deletion failed")
        result = backend.delete_file(TEST_FILE_PATH)
        assert result is False

    def test_delete_file_strips_public_url(self, mock_s3_client):
        from local_pulse.ingestion.core.r2_storage import R2StorageBackend

        backend = R2StorageBackend(
            bucket_name=TEST_BUCKET_NAME,
            public_url=TEST_PUBLIC_URL,
            client=mock_s3_client,
        )

        result = backend.delete_file(TEST_EXPECTED_PUBLIC_URL)
        assert result is True
        call_kwargs = mock_s3_client.delete_object.call_args.kwargs
        assert call_kwargs["Key"] == TEST_FILE_PATH
