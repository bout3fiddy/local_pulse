"""Tests for model service QR response helper."""

from io import BytesIO
from unittest.mock import AsyncMock, patch

import pytest
from starlette.datastructures import Headers, UploadFile

from apps.model_service.main import build_qr_response, decode_qr


def test_build_qr_response_computes_processing_time() -> None:
    start_time = 100.0

    with patch("apps.model_service.main.time.time", return_value=105.5):
        response = build_qr_response(start_time, url="https://example.com", success=True)

    assert response.url == "https://example.com"
    assert response.success is True
    assert response.processing_time == 5.5


def test_build_qr_response_handles_none_url() -> None:
    start_time = 200.0

    with patch("apps.model_service.main.time.time", return_value=200.2):
        response = build_qr_response(start_time, success=False)

    assert response.url is None
    assert response.success is False
    assert response.processing_time == pytest.approx(0.2)


@pytest.mark.asyncio
async def test_decode_qr_raises_on_missing_qreader() -> None:
    """ImportError must propagate - silent failures cause data loss."""
    file = UploadFile(
        BytesIO(b"data" * 200),
        filename="poster.jpg",
        headers=Headers({"content-type": "image/jpeg"}),
    )

    with (
        patch(
            "apps.model_service.main.read_image_upload",
            new=AsyncMock(return_value=b"image-bytes"),
        ),
        patch(
            "apps.model_service.main.asyncio.to_thread",
            new=AsyncMock(side_effect=ImportError("qreader missing")),
        ),
        pytest.raises(ImportError, match="qreader missing"),
    ):
        await decode_qr(file)


@pytest.mark.asyncio
async def test_decode_qr_returns_success_false_when_no_qr() -> None:
    file = UploadFile(
        BytesIO(b"data" * 200),
        filename="poster.jpg",
        headers=Headers({"content-type": "image/jpeg"}),
    )

    with (
        patch(
            "apps.model_service.main.read_image_upload",
            new=AsyncMock(return_value=b"image-bytes"),
        ),
        patch(
            "apps.model_service.main.asyncio.to_thread",
            new=AsyncMock(return_value=(False, None)),
        ),
    ):
        response = await decode_qr(file)

    assert response.success is False
    assert response.url is None
