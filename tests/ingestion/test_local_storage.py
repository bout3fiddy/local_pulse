"""Tests for local filesystem storage backend."""

from __future__ import annotations

from pathlib import Path
from unittest.mock import patch

import pytest

from apps.ingestion.core.local_storage import LocalStorageBackend

DESTINATION_KEY = "posters/test.jpg"
FILE_CONTENT = "content"
ESCAPE_PATH = "../escape.jpg"
RELATIVE_PATH = "relative.jpg"


def _write_source(tmp_path: Path, filename: str) -> Path:
    source = tmp_path / filename
    source.write_text(FILE_CONTENT)
    return source


def test_store_file_copies_to_base_dir(tmp_path: Path) -> None:
    base_dir = tmp_path / "storage"
    source = _write_source(tmp_path, "source.jpg")
    backend = LocalStorageBackend(str(base_dir))

    stored_path = backend.store_file(str(source), DESTINATION_KEY)

    stored = Path(stored_path)
    assert stored.exists()
    assert stored.read_text() == FILE_CONTENT


def test_store_file_blocks_path_escape(tmp_path: Path) -> None:
    base_dir = tmp_path / "storage"
    source = _write_source(tmp_path, "source.jpg")
    backend = LocalStorageBackend(str(base_dir))

    with patch(
        "apps.ingestion.core.local_storage.validate_destination_key",
        return_value=ESCAPE_PATH,
    ):
        with pytest.raises(ValueError, match="path escapes base directory"):
            backend.store_file(str(source), DESTINATION_KEY)


def test_get_public_url_returns_absolute_path(tmp_path: Path) -> None:
    base_dir = tmp_path / "storage"
    backend = LocalStorageBackend(str(base_dir))

    result = backend.get_public_url(RELATIVE_PATH)

    assert result == str(base_dir / RELATIVE_PATH)


def test_get_public_url_returns_existing_absolute_path(tmp_path: Path) -> None:
    base_dir = tmp_path / "storage"
    backend = LocalStorageBackend(str(base_dir))
    absolute_path = str(base_dir / RELATIVE_PATH)

    result = backend.get_public_url(absolute_path)

    assert result == absolute_path


def test_delete_file_returns_true_when_missing(tmp_path: Path) -> None:
    base_dir = tmp_path / "storage"
    backend = LocalStorageBackend(str(base_dir))

    assert backend.delete_file(RELATIVE_PATH) is True
