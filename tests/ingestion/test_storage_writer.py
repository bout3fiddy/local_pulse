"""Tests for StorageWriter destination key formatting."""


from datetime import datetime
import logging
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock

import pytest

from local_pulse.ingestion.core import storage_writer as storage_writer_module
from local_pulse.ingestion.core.storage_writer import DerivativeGenerationError, StorageWriter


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


def test_build_derivative_key_uses_webp_extension() -> None:
    key = storage_writer_module._build_derivative_key("accepted/poster.jpg", 640)
    assert key == "accepted/derivatives/640/poster.webp"


def test_build_derivative_key_converts_png_to_webp() -> None:
    key = storage_writer_module._build_derivative_key("accepted/poster.png", 480)
    assert key == "accepted/derivatives/480/poster.webp"


def test_save_derivative_image_outputs_webp(tmp_path: Path) -> None:
    from PIL import Image

    image = Image.new("RGB", (10, 10), (255, 0, 0))
    output_path = tmp_path / "out.webp"

    storage_writer_module._save_derivative_image(image, str(output_path))

    assert output_path.exists()
    with Image.open(output_path) as saved:
        assert saved.format == "WEBP"


def test_save_derivative_image_converts_rgba(tmp_path: Path) -> None:
    from PIL import Image

    image = Image.new("RGBA", (10, 10), (255, 0, 0, 128))
    output_path = tmp_path / "out.webp"

    storage_writer_module._save_derivative_image(image, str(output_path))

    assert output_path.exists()
    with Image.open(output_path) as saved:
        assert saved.format == "WEBP"


@pytest.mark.asyncio
async def test_store_derivatives_logs_warning_on_expected_failure(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.WARNING)
    monkeypatch.setattr(
        storage_writer_module.asyncio,
        "to_thread",
        AsyncMock(side_effect=DerivativeGenerationError("invalid image")),
    )

    writer = StorageWriter(backend=MagicMock())

    await writer._store_derivatives("/tmp/poster.jpg", "accepted/poster.jpg")

    assert "Poster derivative generation failed" in caplog.text


@pytest.mark.asyncio
async def test_store_derivatives_reraises_unexpected_failure(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture
) -> None:
    caplog.set_level(logging.ERROR)
    monkeypatch.setattr(
        storage_writer_module.asyncio,
        "to_thread",
        AsyncMock(side_effect=RuntimeError("boom")),
    )

    writer = StorageWriter(backend=MagicMock())

    with pytest.raises(RuntimeError, match="boom"):
        await writer._store_derivatives("/tmp/poster.jpg", "accepted/poster.jpg")

    assert "Unexpected poster derivative failure for /tmp/poster.jpg" in caplog.text


def test_store_derivatives_sync_logs_on_image_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(storage_writer_module.Image, "open", MagicMock(side_effect=OSError("nope")))

    with pytest.raises(DerivativeGenerationError, match="Failed to build poster derivatives"):
        storage_writer_module._store_derivatives_sync(
            "/tmp/missing.jpg", "accepted/poster.jpg", MagicMock()
        )


def test_render_and_store_derivatives_creates_all_sizes() -> None:
    from PIL import Image

    backend = MagicMock()
    image = Image.new("RGB", (100, 50), (255, 255, 255))

    storage_writer_module._render_and_store_derivatives(
        image,
        "accepted/poster.jpg",
        backend,
    )

    stored_keys = {call.args[1] for call in backend.store_file.call_args_list}
    assert stored_keys == {
        "accepted/derivatives/320/poster.webp",
        "accepted/derivatives/480/poster.webp",
        "accepted/derivatives/640/poster.webp",
    }


def test_write_derivative_returns_none_for_invalid_dimensions(tmp_path: Path) -> None:
    tiny_image = SimpleNamespace(width=0, height=10)

    result = storage_writer_module._write_derivative(
        tiny_image, 320, tmp_path.as_posix()
    )

    assert result is None
