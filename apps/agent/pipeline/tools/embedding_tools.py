from __future__ import annotations

import hashlib
import os
from typing import Any

import aiofiles

from apps.agent.util import run_artifacts
from apps.ingestion.core.embedding_service import EmbeddingService, EmbeddingServiceConfig
from apps.shared.settings import settings


async def embed_media(
    *,
    file_path: str,
    min_similarity: float | None = None,
    top_n: int | None = None,
    run_id: str | None = None,
) -> dict[str, Any]:
    if not file_path:
        raise ValueError("file_path is required")

    async with aiofiles.open(file_path, "rb") as handle:
        content = await handle.read()

    embedding_service = EmbeddingService(
        EmbeddingServiceConfig(
            base_url=settings.model_service_url,
            timeout_seconds=settings.model_service_timeout_seconds,
            min_similarity=min_similarity
            if min_similarity is not None
            else settings.sscd_threshold,
            top_n=top_n if top_n is not None else settings.top_n_similar,
        )
    )

    result = await embedding_service.fetch_embedding(
        file_path,
        image_bytes=content,
    )
    if result is None:
        raise ValueError("Model service unavailable")

    embedding_bytes = result.embedding.tobytes()
    text_hash = hashlib.md5(embedding_bytes, usedforsecurity=False).hexdigest()
    embedding_vector = result.embedding.tolist()
    embedding_model = settings.model_name or settings.default_embedding_model
    embedding_dim = len(embedding_vector)

    resolved_run_id = run_id or os.getenv("RUN_ID")
    artifact_name = None
    if resolved_run_id:
        try:
            run_dir = run_artifacts.ensure_run_dir(resolved_run_id)
            artifact_name = "embedding_payload.json"
            await run_artifacts.write_json(
                run_dir / artifact_name,
                {
                    "embedding_vector": embedding_vector,
                    "embedding_model": embedding_model,
                    "embedding_dim": embedding_dim,
                    "text_hash": text_hash,
                    "similarity_matches": result.similar_posters,
                    "processing_time": result.processing_time,
                },
            )
        except Exception as exc:  # pragma: no cover - defensive
            raise RuntimeError("Failed to persist embedding payload") from exc

    if resolved_run_id:
        return {
            "embedding_dim": embedding_dim,
            "embedding_model": embedding_model,
            "embedding_artifact": artifact_name,
            "similar_posters": result.similar_posters,
            "processing_time": result.processing_time,
            "text_hash": text_hash,
        }

    return {
        "embedding": embedding_vector,
        "similar_posters": result.similar_posters,
        "processing_time": result.processing_time,
        "text_hash": text_hash,
        "embedding_model": embedding_model,
    }


__all__ = ["embed_media"]
