"""Tests for ImageLoader utilities."""

from __future__ import annotations

import io
from pathlib import Path

import pytest
from PIL import Image

from local_pulse.shared import image_loader as image_loader_module
from local_pulse.shared.image_errors import ImageLoadError
from local_pulse.shared.image_loader import ImageLoader
from local_pulse.shared.url_validator import URLValidationError


class DummyResponse:
    def __init__(self, content: bytes, headers: dict[str, str] | None = None) -> None:
        self.content = content
        self.headers = headers or {}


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


def test_load_from_url_success(monkeypatch: pytest.MonkeyPatch) -> None:
    content = build_png_bytes()

    monkeypatch.setattr(
        image_loader_module,
        "safe_fetch",
        lambda *args, **kwargs: DummyResponse(content, {"content-type": "image/png"}),
    )

    loader = ImageLoader()
    image = loader.load("https://example.com/image.png")

    assert image.size == (32, 32)


def test_load_from_url_blocks_ssrf(monkeypatch: pytest.MonkeyPatch) -> None:
    def _raise_ssrf(*args: object, **kwargs: object) -> DummyResponse:
        raise URLValidationError("blocked")

    monkeypatch.setattr(image_loader_module, "safe_fetch", _raise_ssrf)

    loader = ImageLoader()

    with pytest.raises(ImageLoadError, match="URL not allowed"):
        loader.load("https://example.com/image.png")


def test_load_from_url_invalid_image(monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(
        image_loader_module,
        "safe_fetch",
        lambda *args, **kwargs: DummyResponse(b"not-an-image"),
    )

    loader = ImageLoader()

    with pytest.raises(ImageLoadError, match="Failed to decode image"):
        loader.load("https://example.com/image.png")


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
