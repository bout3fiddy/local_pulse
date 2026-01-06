"""Tests for embedding service response validation."""

from __future__ import annotations

from dataclasses import dataclass
from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from apps.ingestion.core.embedding_service import (
    EmbeddingService,
    EmbeddingServiceConfig,
    ModelServiceResponseError,
)


@dataclass(frozen=True)
class DummyResponse:
    payload: dict[str, object]

    def raise_for_status(self) -> None:
        return None

    def json(self) -> dict[str, object]:
        return self.payload


class DummyAsyncClient:
    async def __aenter__(self) -> MagicMock:
        return MagicMock()

    async def __aexit__(self, exc_type, exc, tb) -> None:
        return None


@pytest.fixture
def config() -> EmbeddingServiceConfig:
    return EmbeddingServiceConfig(
        base_url="http://model-service",
        timeout_seconds=10.0,
        min_similarity=0.7,
        top_n=5,
    )


@pytest.mark.asyncio
async def test_fetch_embedding_raises_on_invalid_schema(config: EmbeddingServiceConfig) -> None:
    service = EmbeddingService(config)
    payload = {"similar_posters": [], "processing_time": 0.1}

    with (
        patch(
            "apps.ingestion.core.embedding_service.async_http_client",
            return_value=DummyAsyncClient(),
        ),
        patch(
            "apps.ingestion.core.embedding_service.upload_file_with_auth",
            new=AsyncMock(return_value=DummyResponse(payload)),
        ),
    ):
        with pytest.raises(ModelServiceResponseError):
            await service.fetch_embedding(image_bytes=b"test")


@pytest.mark.asyncio
async def test_fetch_embedding_parses_valid_schema(config: EmbeddingServiceConfig) -> None:
    service = EmbeddingService(config)
    payload = {
        "embedding": [0.1, 0.2, 0.3],
        "similar_posters": [
            {"poster_id": "poster-1", "similarity": 0.95, "file_path": "gs://bucket/a.jpg"}
        ],
        "processing_time": 0.2,
        "model_version": "v1",
    }

    with (
        patch(
            "apps.ingestion.core.embedding_service.async_http_client",
            return_value=DummyAsyncClient(),
        ),
        patch(
            "apps.ingestion.core.embedding_service.upload_file_with_auth",
            new=AsyncMock(return_value=DummyResponse(payload)),
        ),
    ):
        result = await service.fetch_embedding(image_bytes=b"test")

    assert result is not None
    assert isinstance(result.embedding, np.ndarray)
    assert result.similar_posters[0]["poster_id"] == "poster-1"
    assert result.processing_time == 0.2
