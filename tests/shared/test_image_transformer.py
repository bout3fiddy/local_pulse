"""Tests for ImageTransformer encoding helpers."""

from __future__ import annotations

import base64
import io

import pytest
from PIL import Image

from local_pulse.shared.image_errors import ImageProcessingError
from local_pulse.shared.image_transformer import ImageCompressionPolicy, ImageTransformer


def build_image(mode: str, size: tuple[int, int]) -> Image.Image:
    return Image.new(mode, size, color=(120, 130, 140, 200) if mode == "RGBA" else (120, 130, 140))


def test_encode_base64_resizes_and_converts_rgb() -> None:
    transformer = ImageTransformer(resize_max_dimension=128)
    image = build_image("RGBA", (400, 200))

    encoded = transformer.encode_base64(image)
    decoded = base64.b64decode(encoded)
    decoded_image = Image.open(io.BytesIO(decoded))

    assert decoded_image.mode == "RGB"
    assert max(decoded_image.size) <= 128


def test_encode_base64_uses_fallback_quality(monkeypatch: pytest.MonkeyPatch) -> None:
    transformer = ImageTransformer(max_image_size=10)
    image = build_image("RGB", (20, 20))

    def _fake_serialize(
        self: ImageTransformer,
        _image: Image.Image,
        *,
        quality: int,
        progressive: bool = False,
    ) -> bytes:
        _ = progressive
        if quality == transformer.jpeg_quality:
            return b"a" * (transformer.max_image_size + 1)
        return b"a" * (transformer.max_image_size - 1)

    monkeypatch.setattr(ImageTransformer, "_serialize_jpeg", _fake_serialize)

    encoded = transformer.encode_base64(image)

    assert encoded


def test_encode_base64_raises_when_still_too_large(monkeypatch: pytest.MonkeyPatch) -> None:
    transformer = ImageTransformer(max_image_size=10)
    image = build_image("RGB", (20, 20))

    def _fake_serialize(
        self: ImageTransformer,
        _image: Image.Image,
        *,
        quality: int,
        progressive: bool = False,
    ) -> bytes:
        _ = quality, progressive
        return b"a" * (transformer.max_image_size + 1)

    monkeypatch.setattr(ImageTransformer, "_serialize_jpeg", _fake_serialize)

    with pytest.raises(ImageProcessingError, match="Image too large"):
        transformer.encode_base64(image)


def test_compress_to_policy_respects_target_and_max_limits(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    transformer = ImageTransformer()
    image = build_image("RGB", (20, 20))
    policy = ImageCompressionPolicy(
        quality_start=90,
        quality_min=80,
        quality_step=10,
        target_size_bytes=85,
        max_size_bytes=120,
    )

    def _fake_serialize(
        self: ImageTransformer,
        _image: Image.Image,
        *,
        quality: int,
        progressive: bool = False,
    ) -> bytes:
        _ = self, progressive
        return b"a" * (90 if quality == 90 else 80)

    monkeypatch.setattr(ImageTransformer, "_serialize_jpeg", _fake_serialize)

    bytes_result = transformer.compress_to_policy(image, policy=policy)

    assert len(bytes_result) == 80
