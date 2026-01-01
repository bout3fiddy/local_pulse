"""Tests for model_service upload helpers."""

from io import BytesIO
from unittest.mock import AsyncMock, patch

import numpy as np
import pytest
from fastapi import HTTPException
from PIL import Image
from starlette.datastructures import Headers, UploadFile

from apps.model_service.extractors.mobilenet_extractor import EmbeddingResult
from apps.model_service.main import read_image_upload
from apps.shared.image_validator import ImageValidationError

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


@pytest.mark.asyncio
async def test_read_image_upload_handles_oversized_file() -> None:
    file = UploadFile(
        BytesIO(b"x" * 10),
        filename="poster.png",
        headers=Headers({"content-type": "image/png"}),
    )

    with patch(
        "apps.model_service.main.validate_image_upload",
        side_effect=ImageValidationError("File too large (25.0MB)."),
    ):
        with pytest.raises(HTTPException) as exc:
            await read_image_upload(file)

    assert exc.value.status_code == BAD_REQUEST_STATUS
    assert "too large" in str(exc.value.detail).lower()


@pytest.mark.asyncio
async def test_read_image_upload_rejects_invalid_mime() -> None:
    file = UploadFile(
        BytesIO(b"x" * 200),
        filename="poster.png",
        headers=Headers({"content-type": "text/plain"}),
    )

    with patch(
        "apps.model_service.main.validate_image_upload",
        side_effect=ImageValidationError("File type 'text/plain' not allowed."),
    ):
        with pytest.raises(HTTPException) as exc:
            await read_image_upload(file)

    assert exc.value.status_code == BAD_REQUEST_STATUS
    assert "not allowed" in str(exc.value.detail).lower()


@pytest.mark.asyncio
async def test_embed_endpoint_returns_empty_similar_when_db_unavailable(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from apps.model_service import main as model_service_main

    dummy_embedding = np.array([0.1, 0.2, 0.3], dtype=np.float32)
    dummy_result = EmbeddingResult(
        embedding=dummy_embedding,
        processing_time=0.01,
        model_name="mobilenet",
    )

    class DummyExtractor:
        def extract_embedding(self, _image_bytes: bytes) -> EmbeddingResult:
            return dummy_result

    monkeypatch.setattr(model_service_main, "extractor", DummyExtractor())
    monkeypatch.setattr(model_service_main, "db_manager", None)

    file = UploadFile(
        BytesIO(b"data" * 200),
        filename="poster.png",
        headers=Headers({"content-type": "image/png"}),
    )

    with patch(
        "apps.model_service.main.read_image_upload",
        new=AsyncMock(return_value=b"image-bytes"),
    ):
        response = await model_service_main.extract_embedding(file)

    assert response.similar_posters == []
    assert len(response.embedding) == 3


@pytest.mark.asyncio
async def test_embed_endpoint_handles_model_not_initialized(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from apps.model_service import main as model_service_main

    monkeypatch.setattr(model_service_main, "extractor", None)

    file = UploadFile(
        BytesIO(b"data" * 200),
        filename="poster.png",
        headers=Headers({"content-type": "image/png"}),
    )

    with pytest.raises(HTTPException) as exc:
        await model_service_main.extract_embedding(file)

    assert exc.value.status_code == 503
