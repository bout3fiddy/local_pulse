"""Tests for model_service upload helpers."""

from io import BytesIO

import pytest
from fastapi import HTTPException
from PIL import Image
from starlette.datastructures import Headers, UploadFile

from apps.model_service.main import read_image_upload

BAD_REQUEST_STATUS = 400


@pytest.mark.asyncio
async def test_read_image_upload_rejects_non_image_extension() -> None:
    file = UploadFile(
        BytesIO(b"data" * 100),
        filename="notes.txt",
        headers=Headers({"content-type": "text/plain"}),
    )

    with pytest.raises(HTTPException) as exc:
        await read_image_upload(file)

    assert exc.value.status_code == BAD_REQUEST_STATUS
    assert "not allowed" in str(exc.value.detail).lower()


@pytest.mark.asyncio
async def test_read_image_upload_rejects_missing_filename() -> None:
    file = UploadFile(
        BytesIO(b"data"),
        filename="",
        headers=Headers({"content-type": "image/png"}),
    )

    with pytest.raises(HTTPException) as exc:
        await read_image_upload(file)

    assert exc.value.status_code == BAD_REQUEST_STATUS
    assert "missing filename" in str(exc.value.detail).lower()


@pytest.mark.asyncio
async def test_read_image_upload_rejects_too_small_file() -> None:
    file = UploadFile(
        BytesIO(b"x" * 10),
        filename="poster.png",
        headers=Headers({"content-type": "image/png"}),
    )

    with pytest.raises(HTTPException) as exc:
        await read_image_upload(file)

    assert exc.value.status_code == BAD_REQUEST_STATUS
    assert "too small" in str(exc.value.detail).lower()


@pytest.mark.asyncio
async def test_read_image_upload_reads_valid_image_bytes() -> None:
    img = Image.new("RGB", (128, 128), color="red")
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)
    payload = buffer.getvalue()

    file = UploadFile(
        BytesIO(payload),
        filename="poster.png",
        headers=Headers({"content-type": "image/png"}),
    )

    data = await read_image_upload(file)

    assert data == payload
    assert data.startswith(b"\x89PNG")


@pytest.mark.asyncio
async def test_read_image_upload_rejects_spoofed_image_content() -> None:
    payload = b"x" * 200
    file = UploadFile(
        BytesIO(payload),
        filename="poster.png",
        headers=Headers({"content-type": "image/png"}),
    )

    with pytest.raises(HTTPException) as exc:
        await read_image_upload(file)

    assert exc.value.status_code == BAD_REQUEST_STATUS
    assert "not a valid image" in str(exc.value.detail).lower()
