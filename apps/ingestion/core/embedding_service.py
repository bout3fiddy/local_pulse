"""Model service client for embedding extraction."""

from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

import aiofiles
import httpx
import numpy as np
from pydantic import BaseModel, ConfigDict, Field, ValidationError

from apps.shared.http_client import async_http_client, upload_file_with_auth

logger = logging.getLogger(__name__)

MODEL_SERVICE_UPLOAD_FILENAME = "poster.jpg"
MODEL_SERVICE_CONTENT_TYPE = "image/jpeg"


class ModelServiceResponseError(RuntimeError):
    """Raised when the model service response schema is invalid."""


class SimilarPosterPayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    poster_id: str
    similarity: float
    file_path: str | None = None


class EmbedResponsePayload(BaseModel):
    model_config = ConfigDict(extra="ignore")
    embedding: list[float]
    similar_posters: list[SimilarPosterPayload] = Field(default_factory=list)
    processing_time: float = 0.0
    model_version: str | None = None


@dataclass(frozen=True)
class ModelServiceResult:
    """Parsed model service response."""

    embedding: np.ndarray
    similar_posters: list[dict[str, Any]]
    processing_time: float


@dataclass(frozen=True)
class EmbeddingServiceConfig:
    """Configuration for calling the model service."""

    base_url: str
    timeout_seconds: float
    min_similarity: float
    top_n: int


class EmbeddingService:
    """Fetch embeddings and similarity matches from the model service."""

    def __init__(self, config: EmbeddingServiceConfig) -> None:
        self._config = config

    async def fetch_embedding(
        self,
        image_path: str | None = None,
        *,
        image_bytes: bytes | None = None,
    ) -> ModelServiceResult | None:
        """Return embeddings and similar posters from the model service."""
        if not self._config.base_url:
            logger.error(
                "MODEL_SERVICE_URL not configured. "
                "Start model service and set MODEL_SERVICE_URL=http://localhost:8082"
            )
            return None

        try:
            if image_bytes is None:
                if not image_path:
                    logger.error("Image path is required when image_bytes is not provided")
                    return None
                async with aiofiles.open(image_path, "rb") as file_handle:
                    content = await file_handle.read()
            else:
                content = image_bytes

            async with async_http_client(timeout=self._config.timeout_seconds) as client:
                response = await upload_file_with_auth(
                    client,
                    f"{self._config.base_url}/embed",
                    content,
                    filename=MODEL_SERVICE_UPLOAD_FILENAME,
                    content_type=MODEL_SERVICE_CONTENT_TYPE,
                    target_url=self._config.base_url,
                    params={
                        "min_similarity": self._config.min_similarity,
                        "top_n": self._config.top_n,
                    },
                )
                response.raise_for_status()
                payload = response.json()

            try:
                parsed = EmbedResponsePayload.model_validate(payload)
            except ValidationError as exc:
                logger.error("Model service response validation failed: %s", exc)
                raise ModelServiceResponseError("Model service response schema is invalid") from exc

            embedding = np.array(parsed.embedding, dtype=np.float32)
            similar_posters = [poster.model_dump() for poster in parsed.similar_posters]
            processing_time = float(parsed.processing_time)

            return ModelServiceResult(
                embedding=embedding,
                similar_posters=similar_posters,
                processing_time=processing_time,
            )
        except httpx.RequestError as exc:
            # Safe fallback: caller returns a user-friendly failure response.
            logger.error("Model service request failed: %s", exc)
            return None
        except httpx.HTTPStatusError as exc:
            # Safe fallback: caller returns a user-friendly failure response.
            logger.error("Model service returned error: %s", exc.response.status_code)
            return None
