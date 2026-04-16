"""Tests for draft media preview generation."""

from io import BytesIO

from PIL import Image

from local_pulse.public_runtime.services.draft_media_preview import (
    DRAFT_PREVIEW_CONTENT_TYPE,
    DRAFT_PREVIEW_MAX_DIMENSION,
    DRAFT_PREVIEW_SUFFIX,
    build_draft_image_preview,
)


def _png_bytes(width: int, height: int) -> bytes:
    image = Image.new("RGB", (width, height), (200, 150, 100))
    buffer = BytesIO()
    image.save(buffer, format="PNG")
    return buffer.getvalue()


def test_build_draft_image_preview_returns_small_webp() -> None:
    original = _png_bytes(3200, 2400)

    preview = build_draft_image_preview(original)

    assert preview is not None
    assert preview.content_type == DRAFT_PREVIEW_CONTENT_TYPE
    assert preview.suffix == DRAFT_PREVIEW_SUFFIX
    assert len(preview.content) < len(original)

    decoded = Image.open(BytesIO(preview.content))
    assert decoded.format == "WEBP"
    assert max(decoded.size) <= DRAFT_PREVIEW_MAX_DIMENSION


def test_build_draft_image_preview_returns_none_for_invalid_bytes() -> None:
    assert build_draft_image_preview(b"not-an-image") is None


def test_build_draft_image_preview_preserves_small_images() -> None:
    original = _png_bytes(120, 80)

    preview = build_draft_image_preview(original)

    assert preview is not None
    decoded = Image.open(BytesIO(preview.content))
    assert decoded.size == (120, 80)
