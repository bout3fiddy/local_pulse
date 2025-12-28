"""Tests for storage module - validation and registry."""

import os
from unittest.mock import MagicMock, patch

import pytest

from apps.ingestion.core.storage import (
    LocalStorageBackend,
    StorageBackendRegistry,
    validate_destination_key,
)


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


class TestStorageBackendRegistry:
    """Tests for the storage backend registry pattern."""

    def test_register_and_get_backend(self):
        registry = StorageBackendRegistry()

        mock_backend = MagicMock()
        registry.register(
            "test_backend",
            factory=lambda: mock_backend,
            condition=lambda: True,
        )

        result = registry.get_backend()
        assert result == mock_backend

    def test_condition_determines_selection(self):
        registry = StorageBackendRegistry()

        mock_a = MagicMock(name="backend_a")
        mock_b = MagicMock(name="backend_b")

        registry.register("a", factory=lambda: mock_a, condition=lambda: False)
        registry.register("b", factory=lambda: mock_b, condition=lambda: True)

        result = registry.get_backend()
        assert result == mock_b

    def test_priority_order_respected(self):
        registry = StorageBackendRegistry()

        mock_high = MagicMock(name="high_priority")
        mock_low = MagicMock(name="low_priority")

        registry.register("low", factory=lambda: mock_low, condition=lambda: True, priority=1)
        registry.register("high", factory=lambda: mock_high, condition=lambda: True, priority=0)

        result = registry.get_backend()
        assert result == mock_high

    def test_raises_when_no_backend_available(self):
        registry = StorageBackendRegistry()

        registry.register("unavailable", factory=lambda: MagicMock(), condition=lambda: False)

        with pytest.raises(RuntimeError, match="No storage backend available"):
            registry.get_backend()

    def test_first_matching_condition_wins(self):
        registry = StorageBackendRegistry()

        mock_first = MagicMock(name="first")
        mock_second = MagicMock(name="second")

        registry.register("first", factory=lambda: mock_first, condition=lambda: True)
        registry.register("second", factory=lambda: mock_second, condition=lambda: True)

        result = registry.get_backend()
        assert result == mock_first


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
