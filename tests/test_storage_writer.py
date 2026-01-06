"""Tests for StorageWriter destination key formatting."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from unittest.mock import MagicMock

import pytest

from apps.ingestion.core import storage_writer as storage_writer_module
from apps.ingestion.core.storage_writer import StorageWriter


class FixedDateTime(datetime):
    @classmethod
    def now(cls) -> "FixedDateTime":
        return cls(2024, 1, 2, 3, 4, 5)


@pytest.mark.asyncio
async def test_store_builds_destination_key(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(storage_writer_module, "datetime", FixedDateTime)
    monkeypatch.setattr(storage_writer_module, "_store_derivatives_sync", lambda *args: None)

    backend = MagicMock()
    backend.store_file.return_value = "stored/path"

    writer = StorageWriter(backend=backend)
    result = await writer.store("/tmp/poster.png", "abcdef1234567890")

    assert result == "stored/path"
    backend.store_file.assert_called_once_with(
        "/tmp/poster.png",
        "accepted/20240102_030405_abcdef123456.png",
    )


def test_build_derivative_key() -> None:
    key = storage_writer_module._build_derivative_key("accepted/poster.jpg", 640)
    assert key == "accepted/derivatives/640/poster.jpg"


@pytest.mark.parametrize(
    ("suffix", "expected"),
    [(".jpg", "JPEG"), (".jpeg", "JPEG"), (".png", "PNG"), (".webp", "WEBP"), (".tif", "JPEG")],
)
def test_infer_format_from_suffix(suffix: str, expected: str) -> None:
    assert storage_writer_module._infer_format(suffix) == expected


def test_save_derivative_image_converts_rgba(tmp_path: Path) -> None:
    from PIL import Image

    image = Image.new("RGBA", (10, 10), (255, 0, 0, 128))
    output_path = tmp_path / "out.jpg"

    storage_writer_module._save_derivative_image(image, str(output_path), ".jpg")

    assert output_path.exists()
