"""Tests for ImageLoader utilities."""


import io
from pathlib import Path

import pytest
from PIL import Image

from local_pulse.shared.image_errors import ImageLoadError
from local_pulse.shared.image_loader import ImageLoader


def build_png_bytes(size: int = 32) -> bytes:
    image = Image.new("RGB", (size, size), color=(40, 50, 60))
    buffer = io.BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_load_from_path_success(tmp_path: Path) -> None:
    image_path = tmp_path / "image.png"
    image_path.write_bytes(build_png_bytes())

    loader = ImageLoader()
    image = loader.load(str(image_path))

    assert image.size == (32, 32)


def test_load_from_path_missing(tmp_path: Path) -> None:
    missing_path = tmp_path / "missing.png"

    loader = ImageLoader()

    with pytest.raises(ImageLoadError, match="File not found"):
        loader.load(str(missing_path))


def test_load_bytes_success() -> None:
    loader = ImageLoader()

    image = loader.load_bytes(build_png_bytes())

    assert image.size == (32, 32)


def test_load_bytes_rejects_empty_payload() -> None:
    loader = ImageLoader()

    with pytest.raises(ImageLoadError, match="payload is empty"):
        loader.load_bytes(b"")


def test_load_bytes_rejects_invalid_payload() -> None:
    loader = ImageLoader()

    with pytest.raises(ImageLoadError, match="Unsupported image format"):
        loader.load_bytes(b"not-an-image")
