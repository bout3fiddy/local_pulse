"""Tests for model service FastAPI helpers."""

from __future__ import annotations

import io
from types import SimpleNamespace
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest
from fastapi import HTTPException, UploadFile

from apps.model_service import main as model_main
from apps.shared.image_validator import ImageValidationError

MODEL_NAME = "mobilenet"
EMBEDDING_DIM = 2
SIMILARITY_THRESHOLD = 0.5
TOP_N = 3
DATABASE_URL = "postgresql://user:pass@host/db"
IMAGE_BYTES = b"image"
POSTER_ID = "poster-123"
FILE_PATH = "posters/1.jpg"
SIMILARITY_SCORE = 0.9


@pytest.mark.asyncio
async def test_lifespan_initializes_and_closes_database() -> None:
    dummy_manager = MagicMock()
    dummy_manager.initialize = AsyncMock()
    dummy_manager.close = AsyncMock()

    config = SimpleNamespace(
        model_name=MODEL_NAME,
        embedding_dim=EMBEDDING_DIM,
        similarity_threshold=SIMILARITY_THRESHOLD,
        database_url=DATABASE_URL,
        top_n_similar=TOP_N,
        model_cache_dir="/tmp/test-model-cache",
    )

    with (
        patch.object(model_main, "config", config),
        patch("apps.model_service.main.MobileNetExtractor", return_value=MagicMock()),
        patch("apps.model_service.main.DatabaseManager", return_value=dummy_manager),
    ):
        async with model_main.lifespan(model_main.app):
            pass

    dummy_manager.initialize.assert_awaited_once_with(expected_dim=EMBEDDING_DIM)
    dummy_manager.close.assert_awaited_once()


@pytest.mark.asyncio
async def test_lifespan_skips_database_when_missing_url() -> None:
    config = SimpleNamespace(
        model_name=MODEL_NAME,
        embedding_dim=EMBEDDING_DIM,
        similarity_threshold=SIMILARITY_THRESHOLD,
        database_url=None,
        top_n_similar=TOP_N,
        model_cache_dir="/tmp/test-model-cache",
    )

    with (
        patch.object(model_main, "config", config),
        patch("apps.model_service.main.MobileNetExtractor", return_value=MagicMock()),
        patch("apps.model_service.main.DatabaseManager") as mock_db_manager,
    ):
        async with model_main.lifespan(model_main.app):
            pass

    mock_db_manager.assert_not_called()


@pytest.mark.asyncio
async def test_read_image_upload_raises_http_exception() -> None:
    file = UploadFile(filename="image.jpg", file=io.BytesIO(IMAGE_BYTES))

    with patch(
        "apps.model_service.main.validate_image_upload",
        new=AsyncMock(side_effect=ImageValidationError("bad")),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await model_main.read_image_upload(file)

    assert exc_info.value.status_code == 400


@pytest.mark.asyncio
async def test_extract_embedding_requires_initialized_model() -> None:
    model_main.extractor = None

    file = UploadFile(filename="image.jpg", file=io.BytesIO(IMAGE_BYTES))

    with pytest.raises(HTTPException) as exc_info:
        await model_main.extract_embedding(file=file, min_similarity=None, top_n=None)

    assert exc_info.value.status_code == 503


@pytest.mark.asyncio
async def test_extract_embedding_returns_similar_posters() -> None:
    dummy_result = SimpleNamespace(embedding=np.array([0.1, 0.2], dtype=np.float32))
    model_main.extractor = MagicMock()
    model_main.db_manager = MagicMock()
    model_main.db_manager.find_similar_posters = AsyncMock(
        return_value=[{"poster_id": POSTER_ID, "similarity": SIMILARITY_SCORE, "file_path": FILE_PATH}]
    )

    config = SimpleNamespace(
        model_name=MODEL_NAME,
        embedding_dim=EMBEDDING_DIM,
        similarity_threshold=SIMILARITY_THRESHOLD,
        top_n_similar=TOP_N,
    )

    file = UploadFile(filename="image.jpg", file=io.BytesIO(IMAGE_BYTES))

    with (
        patch.object(model_main, "config", config),
        patch("apps.model_service.main.read_image_upload", new=AsyncMock(return_value=IMAGE_BYTES)),
        patch("apps.model_service.main.asyncio.to_thread", new=AsyncMock(return_value=dummy_result)),
    ):
        response = await model_main.extract_embedding(file=file, min_similarity=None, top_n=None)

    assert response.similar_posters[0].poster_id == POSTER_ID


@pytest.mark.asyncio
async def test_extract_embedding_handles_unexpected_error() -> None:
    model_main.extractor = MagicMock()
    file = UploadFile(filename="image.jpg", file=io.BytesIO(IMAGE_BYTES))

    with patch(
        "apps.model_service.main.read_image_upload",
        new=AsyncMock(side_effect=RuntimeError("boom")),
    ):
        with pytest.raises(HTTPException) as exc_info:
            await model_main.extract_embedding(file=file, min_similarity=None, top_n=None)

    assert exc_info.value.status_code == 500


@pytest.mark.asyncio
async def test_health_check_reports_database_status() -> None:
    model_main.db_manager = MagicMock()
    model_main.db_manager.health_check = AsyncMock(return_value=True)

    response = await model_main.health_check()

    assert response.database_connected is True


@pytest.mark.asyncio
async def test_root_returns_status() -> None:
    response = await model_main.root()

    assert response["status"] == "running"


@pytest.mark.asyncio
async def test_global_exception_handler_returns_500() -> None:
    response = await model_main.global_exception_handler(MagicMock(), Exception("boom"))

    assert response.status_code == 500
