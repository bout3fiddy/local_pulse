from __future__ import annotations

import hashlib
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import aiofiles
import asyncpg

from apps.agentic_gateway.util.errors import ExternalToolError
from apps.ingestion.core.duplicate_checker import DuplicateChecker
from apps.ingestion.core.embedding_service import EmbeddingService, EmbeddingServiceConfig
from apps.ingestion.core.poster_media_repository import PosterMediaInsert, PosterMediaRepository
from apps.ingestion.core.poster_repository import PosterRepository
from apps.ingestion.core.storage import get_storage_backend
from apps.ingestion.core.storage_writer import StorageWriter
from apps.ingestion.core.types import IngestionMetadata
from apps.shared.constants import POSTER_MEDIA_TYPE_IMAGE
from apps.shared.settings import settings

logger = logging.getLogger(__name__)


try:
    from PIL import Image
except Exception:  # pragma: no cover
    Image = None  # type: ignore


@dataclass(frozen=True)
class CreatePosterResult:
    poster_id: str | None
    duplicate: bool
    existing_poster_id: str | None
    similarity: float | None
    poster_url: str | None
    qr_url: str | None
    similar_posters: list[dict[str, Any]] | None
    status: str | None


def _sha256_hex(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def _try_get_image_dimensions(image_path: str) -> tuple[int | None, int | None]:
    if Image is None:
        return None, None
    try:
        with Image.open(image_path) as img:
            w, h = img.size
        return int(w), int(h)
    except Exception:
        return None, None


async def _build_duplicate_result(
    poster_repo: PosterRepository,
    *,
    existing_poster_id: str | None,
    similarity: float | None,
    similar_posters: list[dict[str, Any]] | None,
    status: str | None,
    qr_url: str | None = None,
) -> CreatePosterResult:
    poster_url = (
        await poster_repo.get_public_url(existing_poster_id) if existing_poster_id else None
    )
    return CreatePosterResult(
        poster_id=None,
        duplicate=True,
        existing_poster_id=existing_poster_id,
        similarity=similarity,
        poster_url=poster_url,
        qr_url=qr_url,
        similar_posters=similar_posters,
        status=status,
    )


async def create_poster_from_image(
    *,
    pool: asyncpg.Pool,
    image_path: str,
    uploaded_by: str,
    published: bool = False,
    similarity_threshold: float | None = None,
    force_new: bool = False,
    user_provided_urls: list[str] | None = None,
    location_hint: str | None = None,
    venue_place_id: str | None = None,
    extra_context: str | None = None,
    ticketing_url: str | None = None,
    vision_model: str | None = None,
) -> CreatePosterResult:
    """Create a poster row + primary poster_media entry *without* triggering enrichment.

    This is the key deterministic entrypoint for the admin-only agentic pipeline.

    Flow:
      1) compute embedding + similarity search (model_service)
      2) optional duplicate check (SSCD / MobileNet)
      3) store image (same storage backend as prod)
      4) insert posters row
      5) insert poster_media row (primary)
    """

    start_time = time.time()
    image_path_obj = Path(image_path)
    if not image_path_obj.exists():
        raise FileNotFoundError(f"Image not found: {image_path}")

    image_path = str(image_path_obj)
    async with aiofiles.open(image_path_obj, "rb") as handle:
        image_bytes = await handle.read()
    content_hash = _sha256_hex(image_bytes)

    storage_backend = get_storage_backend()
    poster_repo = PosterRepository(pool, storage_backend)

    # 1) embedding + similarity
    threshold = (
        similarity_threshold if similarity_threshold is not None else settings.sscd_threshold
    )
    embedding_service = EmbeddingService(
        config=EmbeddingServiceConfig(
            base_url=settings.model_service_url or "",
            timeout_seconds=settings.model_service_timeout_seconds,
            min_similarity=float(threshold),
            top_n=settings.top_n_similar,
        )
    )
    model_result = await embedding_service.fetch_embedding(image_path, image_bytes=image_bytes)
    if model_result is None:
        raise ExternalToolError("Model service unavailable for embedding extraction")

    # 2) duplicate check
    duplicate_checker = DuplicateChecker()
    match = duplicate_checker.find_best_match(
        model_result.similar_posters, min_similarity=float(threshold)
    )

    if match and not force_new:
        logger.info(
            "Duplicate poster detected (agentic gateway) - skipping insert",
            extra={"existing_poster_id": match.poster_id, "similarity": match.similarity},
        )
        return await _build_duplicate_result(
            poster_repo,
            existing_poster_id=match.poster_id,
            similarity=match.similarity,
            similar_posters=model_result.similar_posters,
            status=None,
        )

    # 3) store
    storage_writer = StorageWriter(storage_backend=storage_backend)
    stored_path = await storage_writer.store(image_path=image_path, content_hash=content_hash)

    # 4) QR decode removed (user-provided URLs only)
    qr_url = None

    # 4) insert posters
    metadata = IngestionMetadata(
        user_provided_urls=user_provided_urls,
        location_hint=location_hint,
        venue_place_id=venue_place_id,
        extra_context=extra_context,
        ticketing_url=ticketing_url,
        uploaded_by=uploaded_by,
    )
    insert_result = await poster_repo.insert_poster(
        stored_path=stored_path,
        embedding=model_result.embedding,
        qr_url=qr_url,
        metadata=metadata,
        processing_time=time.time() - start_time,
        vision_model=vision_model or "agentic_gateway",
        embedding_model=settings.model_name,
        published=published,
    )

    if insert_result.should_skip_enrichment and not force_new:
        return await _build_duplicate_result(
            poster_repo,
            existing_poster_id=insert_result.poster_id,
            similarity=None,
            similar_posters=model_result.similar_posters,
            status=insert_result.status,
            qr_url=qr_url,
        )

    # 5) insert poster_media (only if new)
    if insert_result.is_new:
        poster_media_repo = PosterMediaRepository(pool)
        width, height = _try_get_image_dimensions(image_path)
        await poster_media_repo.insert_media(
            [
                PosterMediaInsert(
                    poster_id=insert_result.poster_id,
                    media_type=POSTER_MEDIA_TYPE_IMAGE,
                    storage_path=stored_path,
                    preview_path=None,
                    sort_order=0,
                    is_primary=True,
                    width=width,
                    height=height,
                    duration_seconds=None,
                )
            ]
        )

    return CreatePosterResult(
        poster_id=insert_result.poster_id,
        duplicate=False,
        existing_poster_id=None,
        similarity=None,
        poster_url=stored_path,
        qr_url=qr_url,
        similar_posters=model_result.similar_posters,
        status=insert_result.status,
    )
