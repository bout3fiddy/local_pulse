"""Tests for storage module - validation and registry."""


from pathlib import Path
import logging
from unittest.mock import MagicMock

import pytest

from local_pulse.ingestion.core.local_storage import LocalStorageBackend
from local_pulse.ingestion.core.storage_registry import (
    StorageBackendSelectionError,
    get_storage_backend,
)
from local_pulse.ingestion.core.storage_utils import validate_destination_key
from local_pulse.ingestion.core.storage_outcomes import (
    StorageDeleteOutcome,
    StorageDeleteStatus,
    StorageExistsStatus,
)
from local_pulse.ingestion.core.storage_utils import (
    classify_storage_exception_statuses,
    delete_file_with_outcome_logging,
    resolve_local_storage_path,
)

BASE_DIR_NAME = "storage"
SOURCE_FILENAME = "source.jpg"
DEST_KEY = "accepted/poster.jpg"
RELATIVE_KEY = "accepted/relative.jpg"
PUBLIC_URL_FILE = "public.jpg"


class TestValidateDestinationKey:
    """Tests for path traversal validation."""

    def test_valid_simple_path(self):
        assert validate_destination_key("file.jpg") == "file.jpg"

    def test_valid_nested_path(self):
        assert validate_destination_key("accepted/2024/file.jpg") == "accepted/2024/file.jpg"

    def test_rejects_double_dot_traversal(self):
        with pytest.raises(ValueError, match="path traversal"):
            validate_destination_key("../secret/file.jpg")

    def test_rejects_embedded_traversal(self):
        with pytest.raises(ValueError, match="path traversal"):
            validate_destination_key("uploads/../../../etc/passwd")

    def test_rejects_absolute_path(self):
        with pytest.raises(ValueError, match="path traversal"):
            validate_destination_key("/etc/passwd")

    def test_normalizes_redundant_slashes(self):
        result = validate_destination_key("uploads//nested///file.jpg")
        assert ".." not in result

    def test_rejects_encoded_traversal_after_normalization(self):
        with pytest.raises(ValueError, match="path traversal"):
            validate_destination_key("uploads/..\\..\\secret")

    def test_rejects_url_encoded_traversal(self):
        with pytest.raises(ValueError, match="path traversal"):
            validate_destination_key("uploads/%2e%2e/secret.jpg")


class TestResolveLocalStoragePath:
    def test_resolves_relative_key_under_base(self, tmp_path: Path) -> None:
        resolved = resolve_local_storage_path(
            base_dir=tmp_path,
            file_path="accepted/file.jpg",
            allow_absolute=False,
            path_label="destination key",
        )

        assert resolved == (tmp_path / "accepted" / "file.jpg").resolve()

    def test_rejects_absolute_path_when_outside_base(self, tmp_path: Path) -> None:
        with pytest.raises(ValueError, match="path escapes base directory"):
            resolve_local_storage_path(
                base_dir=tmp_path,
                file_path="/tmp/other/file.jpg",
                allow_absolute=True,
                path_label="file path",
            )

    def test_allows_absolute_path_under_base(self, tmp_path: Path) -> None:
        target = (tmp_path / "accepted" / "file.jpg").resolve()
        resolved = resolve_local_storage_path(
            base_dir=tmp_path,
            file_path=str(target),
            allow_absolute=True,
            path_label="file path",
        )

        assert resolved == target


class TestClassifyStorageExceptionStatuses:
    def test_detects_missing_from_detail(self) -> None:
        delete_status, exists_status = classify_storage_exception_statuses(
            Exception("404 not found")
        )

        assert delete_status == StorageDeleteStatus.MISSING
        assert exists_status == StorageExistsStatus.MISSING


class TestDeleteFileWithOutcomeLogging:
    def test_returns_true_for_ok_outcome(self, caplog: pytest.LogCaptureFixture) -> None:
        caplog.set_level(logging.ERROR)

        result = delete_file_with_outcome_logging(
            file_path="accepted/file.jpg",
            delete_file_outcome=lambda _: StorageDeleteOutcome(status=StorageDeleteStatus.DELETED),
            backend_label="Test backend",
            logger=logging.getLogger("tests.ingestion.storage"),
        )

        assert result is True
        assert "removal failed" not in caplog.text

    def test_logs_and_returns_false_for_failure_outcome(
        self,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        caplog.set_level(logging.ERROR)

        result = delete_file_with_outcome_logging(
            file_path="accepted/file.jpg",
            delete_file_outcome=lambda _: StorageDeleteOutcome(
                status=StorageDeleteStatus.IO_ERROR,
                detail="boom",
            ),
            backend_label="Test backend",
            logger=logging.getLogger("tests.ingestion.storage"),
        )

        assert result is False
        assert "Test backend removal failed (status=io_error): boom" in caplog.text

    def test_detects_permission_denied_from_detail(self) -> None:
        delete_status, exists_status = classify_storage_exception_statuses(
            Exception("403 forbidden")
        )

        assert delete_status == StorageDeleteStatus.PERMISSION_DENIED
        assert exists_status == StorageExistsStatus.PERMISSION_DENIED

    def test_detects_unavailable_from_detail(self) -> None:
        delete_status, exists_status = classify_storage_exception_statuses(
            Exception("connection timeout")
        )

        assert delete_status == StorageDeleteStatus.UNAVAILABLE
        assert exists_status == StorageExistsStatus.UNAVAILABLE

    def test_defaults_to_io_error(self) -> None:
        delete_status, exists_status = classify_storage_exception_statuses(Exception("boom"))

        assert delete_status == StorageDeleteStatus.IO_ERROR
        assert exists_status == StorageExistsStatus.IO_ERROR

class TestGetStorageBackend:
    """Tests for the get_storage_backend factory function."""

    def test_local_mode_returns_local_backend(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("local_pulse.ingestion.core.storage_registry.settings.local_mode", True)
        monkeypatch.setattr(
            "local_pulse.ingestion.core.storage_registry.settings.poster_storage_dir", "/tmp/test"
        )

        backend = get_storage_backend()

        assert isinstance(backend, LocalStorageBackend)

    def test_r2_returns_r2_backend(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            "local_pulse.ingestion.core.storage_registry.settings.local_mode", False
        )
        monkeypatch.setattr(
            "local_pulse.ingestion.core.storage_registry.settings.r2_bucket_name", "test-bucket"
        )
        monkeypatch.setattr(
            "local_pulse.ingestion.core.storage_registry.settings.r2_public_url",
            "https://r2.example.com",
        )
        # R2StorageBackend constructor requires account credentials
        monkeypatch.setattr(
            "local_pulse.ingestion.core.r2_storage.settings.r2_account_id", "test-account"
        )
        monkeypatch.setattr(
            "local_pulse.ingestion.core.r2_storage.settings.r2_access_key_id", "test-key"
        )
        monkeypatch.setattr(
            "local_pulse.ingestion.core.r2_storage.settings.r2_secret_access_key", "test-secret"
        )

        from local_pulse.ingestion.core.r2_storage import R2StorageBackend

        backend = get_storage_backend()

        assert isinstance(backend, R2StorageBackend)

    def test_local_fallback_returns_local_backend(
        self, monkeypatch: pytest.MonkeyPatch
    ) -> None:
        monkeypatch.setattr(
            "local_pulse.ingestion.core.storage_registry.settings.local_mode", False
        )
        monkeypatch.setattr(
            "local_pulse.ingestion.core.storage_registry.settings.r2_bucket_name", ""
        )
        monkeypatch.setattr(
            "local_pulse.ingestion.core.storage_registry.settings.poster_storage_dir", "/tmp/test"
        )
        monkeypatch.setenv("STORAGE_ALLOW_LOCAL_FALLBACK", "true")

        backend = get_storage_backend()

        assert isinstance(backend, LocalStorageBackend)

    def test_raises_when_no_backend_available(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr(
            "local_pulse.ingestion.core.storage_registry.settings.local_mode", False
        )
        monkeypatch.setattr(
            "local_pulse.ingestion.core.storage_registry.settings.r2_bucket_name", ""
        )
        monkeypatch.delenv("STORAGE_ALLOW_LOCAL_FALLBACK", raising=False)

        with pytest.raises(StorageBackendSelectionError, match="No storage backend available"):
            get_storage_backend()

    def test_local_mode_takes_priority_over_r2(self, monkeypatch: pytest.MonkeyPatch) -> None:
        monkeypatch.setattr("local_pulse.ingestion.core.storage_registry.settings.local_mode", True)
        monkeypatch.setattr(
            "local_pulse.ingestion.core.storage_registry.settings.r2_bucket_name", "test-bucket"
        )
        monkeypatch.setattr(
            "local_pulse.ingestion.core.storage_registry.settings.poster_storage_dir", "/tmp/test"
        )

        backend = get_storage_backend()

        assert isinstance(backend, LocalStorageBackend)


class TestLocalStorageBackend:
    """Tests for LocalStorageBackend."""

    def test_store_file_validates_destination(self, tmp_path):
        backend = LocalStorageBackend(str(tmp_path))

        with pytest.raises(ValueError, match="path traversal"):
            backend.store_file("/some/source.jpg", "../../../escape.jpg")

    def test_store_file_rejects_path_escape(self, tmp_path):
        backend = LocalStorageBackend(str(tmp_path))

        source_file = tmp_path / "source.jpg"
        source_file.write_text("test")

        with pytest.raises(ValueError):
            backend.store_file(str(source_file), "../../escape.jpg")

    def test_get_public_url_returns_path(self, tmp_path):
        backend = LocalStorageBackend(str(tmp_path))

        result = backend.get_public_url("subdir/file.jpg")
        assert str(tmp_path) in result
        assert "file.jpg" in result

    def test_delete_file_success(self, tmp_path):
        backend = LocalStorageBackend(str(tmp_path))

        target = tmp_path / "accepted" / "poster.jpg"
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("test")

        result = backend.delete_file(str(target))

        assert result is True
        assert not target.exists()

    def test_delete_file_missing_returns_true(self, tmp_path):
        backend = LocalStorageBackend(str(tmp_path))

        missing = tmp_path / "missing.jpg"
        result = backend.delete_file(str(missing))

        assert result is True

    def test_delete_file_rejects_escape(self, tmp_path):
        backend = LocalStorageBackend(str(tmp_path))

        result = backend.delete_file("../../escape.jpg")

        assert result is False

    def test_store_file_copies_to_destination(self, tmp_path: Path) -> None:
        backend = LocalStorageBackend(str(tmp_path))

        source_file = tmp_path / SOURCE_FILENAME
        source_file.write_text("data")

        stored_path = backend.store_file(str(source_file), DEST_KEY)

        assert Path(stored_path).exists()

    def test_get_public_url_returns_existing_path(self, tmp_path: Path) -> None:
        backend = LocalStorageBackend(str(tmp_path))

        existing_path = str(tmp_path / PUBLIC_URL_FILE)
        result = backend.get_public_url(existing_path)

        assert result == existing_path

    def test_delete_file_accepts_relative_key(self, tmp_path: Path) -> None:
        backend = LocalStorageBackend(str(tmp_path))
        target = tmp_path / RELATIVE_KEY
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_text("data")

        result = backend.delete_file(RELATIVE_KEY)

        assert result is True
        assert not target.exists()
