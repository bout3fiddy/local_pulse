"""MCP apply-draft orchestration service.

Higher-level service that ingest_apply_draft_handler delegates to.
Coordinates repositories, policy, and the canonical UploadService.
"""

import json
import logging
from dataclasses import dataclass
from io import BytesIO
from pathlib import Path
from typing import Any, Literal
from urllib.parse import urlparse
from uuid import UUID

from fastapi import UploadFile

from local_pulse.mcp.repositories.draft_repository import (
    compute_draft_publishability,
    sync_processing_run_from_poster_state,
)
from local_pulse.mcp.repositories.ingest_run_repository import (
    RUN_STATUS_PROCESSING,
    serialize_ingest_run_row,
)
from local_pulse.mcp.services._handler_helpers import (
    _fetch_draft_for_owner,
    _require_pool,
    _serialize_draft_row,
)
from local_pulse.mcp.services.ingest_policy import (
    build_ingest_response,
)
from local_pulse.mcp.services.url_builder import build_draft_editor_url
from local_pulse.shared.http_client import async_http_client
from local_pulse.shared.path_utils import normalize_storage_key
from local_pulse.shared.r2_client import create_signed_storage_url
from local_pulse.shared.settings import settings

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Dataclasses for media preparation
# ---------------------------------------------------------------------------


@dataclass
class DraftMediaSpec:
    """Normalized draft media shape consumed by upload preparation."""

    media_type: Literal["image", "video"]
    storage_path: str
    sort_order: int
    is_primary: bool


@dataclass
class ResolvedMediaUpload:
    """Materialized media payload used to build ingestion upload inputs."""

    media_type: Literal["image", "video"]
    sort_order: int
    is_primary: bool
    file: UploadFile


@dataclass(frozen=True)
class IngestionUploadInputs:
    """Typed payload consumed by ingestion upload handoff."""

    primary_file: UploadFile | None
    primary_media_type: Literal["image", "video"] | None
    primary_sort_order: int | None
    additional_files: list[UploadFile]
    media_types_json: str | None
    media_order_json: str | None


# ---------------------------------------------------------------------------
# Storage / media helpers
# ---------------------------------------------------------------------------


def _normalize_draft_media_storage_path(path: str) -> str:
    raw = path.strip()
    if not raw:
        raise ValueError("Draft media storage path is empty")

    if raw.startswith(("r2://", "http://", "https://")):
        return raw

    drafts_bucket = settings.drafts_bucket_name
    if not drafts_bucket:
        raise ValueError("Draft media bucket is not configured")

    normalized_path = normalize_storage_key(raw)
    return f"r2://{drafts_bucket}/{normalized_path}"


def _parse_storage_uri(uri: str) -> tuple[str, str]:
    """Parse a storage URI of the form r2://bucket/object-path."""
    prefix = "r2://"
    if not uri.startswith(prefix):
        raise ValueError("storage uri must start with r2://")
    remainder = uri[len(prefix) :]
    if "/" not in remainder:
        raise ValueError("storage uri missing object path")
    bucket, object_path = remainder.split("/", 1)
    bucket_name = bucket.strip()
    if not bucket_name:
        raise ValueError("storage uri missing bucket")
    return bucket_name, normalize_storage_key(object_path)


async def _create_draft_media_read_url(storage_path: str) -> str:
    raw_path = storage_path.strip()
    if not raw_path:
        raise ValueError("Draft media storage path is empty")

    if raw_path.startswith(("http://", "https://")):
        return raw_path

    if raw_path.startswith("r2://"):
        bucket, object_path = _parse_storage_uri(raw_path)
        return await create_signed_storage_url(bucket, object_path)

    bucket = settings.drafts_bucket_name
    if not bucket:
        raise ValueError("Draft media bucket is not configured")
    object_path = normalize_storage_key(raw_path)
    return await create_signed_storage_url(bucket, object_path)


async def _download_draft_media_bytes(storage_path: str) -> bytes:
    media_url = await _create_draft_media_read_url(storage_path)
    async with async_http_client(timeout=60.0) as client:
        response = await client.get(media_url)
        response.raise_for_status()
        return response.content


def _filename_for_storage_path(storage_path: str, *, fallback: str) -> str:
    parsed = urlparse(storage_path)
    candidate_path = parsed.path if parsed.path else storage_path
    filename = Path(candidate_path).name.strip()
    return filename or fallback


def _upload_filename_for_media(storage_path: str, *, media_type: str, index: int) -> str:
    fallback = f"draft-media-{index}"
    filename = _filename_for_storage_path(storage_path, fallback=fallback)
    if Path(filename).suffix:
        return filename
    extension = ".mp4" if media_type == "video" else ".jpg"
    return f"{filename}{extension}"


def _build_upload_file(
    *,
    filename: str,
    content: bytes,
) -> UploadFile:
    return UploadFile(
        file=BytesIO(content),
        filename=filename,
        size=len(content),
    )


# ---------------------------------------------------------------------------
# Media spec building
# ---------------------------------------------------------------------------


def build_prepare_media_specs(
    *,
    media_rows: list[dict[str, Any]],
    draft_row: dict[str, Any],
) -> list[DraftMediaSpec]:
    media_specs: list[DraftMediaSpec] = []
    for row in media_rows:
        raw_storage_path = str(row.get("storage_path") or "").strip()
        if not raw_storage_path:
            continue
        media_type = str(row.get("media_type") or "image").strip().lower()
        if media_type not in {"image", "video"}:
            media_type = "image"
        sort_order = row.get("sort_order")
        if isinstance(sort_order, (int, str)):
            try:
                sort_order_int = int(sort_order)
            except ValueError:
                sort_order_int = 0
        else:
            sort_order_int = 0
        sort_order_int = max(sort_order_int, 0)

        storage_path = _normalize_draft_media_storage_path(raw_storage_path)
        media_specs.append(
            DraftMediaSpec(
                media_type="video" if media_type == "video" else "image",
                storage_path=storage_path,
                sort_order=sort_order_int,
                is_primary=bool(row.get("is_primary")),
            )
        )

    if not media_specs:
        legacy_path = str(draft_row.get("image_storage_path") or "").strip()
        if legacy_path:
            normalized_path = _normalize_draft_media_storage_path(legacy_path)
            media_specs.append(
                DraftMediaSpec(
                    media_type="image",
                    storage_path=normalized_path,
                    sort_order=0,
                    is_primary=True,
                )
            )

    if not media_specs:
        return []

    if not any(item.is_primary for item in media_specs):
        first = media_specs[0]
        media_specs[0] = DraftMediaSpec(
            media_type=first.media_type,
            storage_path=first.storage_path,
            sort_order=first.sort_order,
            is_primary=True,
        )

    return media_specs


# ---------------------------------------------------------------------------
# Upload input building
# ---------------------------------------------------------------------------


async def build_ingestion_upload_inputs(
    *,
    media_specs: list[DraftMediaSpec],
) -> IngestionUploadInputs:
    """Build upload payload expected by ingestion /upload route."""

    def _empty_inputs() -> IngestionUploadInputs:
        return IngestionUploadInputs(
            primary_file=None,
            primary_media_type=None,
            primary_sort_order=None,
            additional_files=[],
            media_types_json=None,
            media_order_json=None,
        )

    if not media_specs:
        return _empty_inputs()

    resolved_media: list[ResolvedMediaUpload] = []
    for index, item in enumerate(media_specs):
        storage_path = item.storage_path.strip()
        if not storage_path:
            continue
        media_type: Literal["image", "video"] = "video" if item.media_type == "video" else "image"
        sort_order_raw = item.sort_order
        try:
            sort_order = int(sort_order_raw) if sort_order_raw is not None else index
        except (TypeError, ValueError):
            sort_order = index
        filename = _upload_filename_for_media(
            storage_path,
            media_type=media_type,
            index=index,
        )
        content = await _download_draft_media_bytes(storage_path)
        resolved_media.append(
            ResolvedMediaUpload(
                media_type=media_type,
                sort_order=max(sort_order, 0),
                is_primary=item.is_primary,
                file=_build_upload_file(filename=filename, content=content),
            )
        )

    if not resolved_media:
        return _empty_inputs()

    primary = next((item for item in resolved_media if item.is_primary), resolved_media[0])
    additional = [item for item in resolved_media if item is not primary]
    return IngestionUploadInputs(
        primary_file=primary.file,
        primary_media_type=primary.media_type,
        primary_sort_order=int(primary.sort_order),
        additional_files=[item.file for item in additional],
        media_types_json=(
            json.dumps([item.media_type for item in additional]) if additional else None
        ),
        media_order_json=(
            json.dumps([item.sort_order for item in additional]) if additional else None
        ),
    )


# ---------------------------------------------------------------------------
# Ingestion upload via canonical UploadService
# ---------------------------------------------------------------------------


async def invoke_ingestion_upload(
    *,
    primary_file: UploadFile,
    additional_files: list[UploadFile],
    primary_media_type: str,
    primary_sort_order: int,
    media_types_json: str | None,
    media_order_json: str | None,
    user_provided_urls: list[str],
    location_hint: str | None,
    venue_place_id: str | None,
    extra_context: str | None,
    ticketing_url: str | None,
    event_title: str | None,
    event_datetime: str | None,
    venue_name: str | None,
    venue_city: str | None,
    draft_id: str,
    user_email: str,
) -> dict[str, Any]:
    from local_pulse.ingestion.api.config import CombinedConfig
    from local_pulse.ingestion.api.routes import upload_poster
    from local_pulse.ingestion.core.combined_processor import CombinedProcessor
    from local_pulse.ingestion.core.upload_service import UploadService

    db_pool = _require_pool()
    processor = CombinedProcessor(db_pool=db_pool, config=CombinedConfig())
    service = UploadService(processor=processor, db_pool=db_pool)
    response = await upload_poster(
        file=primary_file,
        user_provided_urls=json.dumps(user_provided_urls) if user_provided_urls else None,
        location_hint=location_hint,
        venue_place_id=venue_place_id,
        extra_context=extra_context,
        ticketing_url=ticketing_url,
        event_title=event_title,
        event_datetime=event_datetime,
        venue_name=venue_name,
        venue_city=venue_city,
        draft_id=draft_id,
        primary_media_type=primary_media_type,
        primary_sort_order=primary_sort_order,
        media_files=additional_files or None,
        media_types=media_types_json,
        media_order=media_order_json,
        service=service,
        user_email=user_email,
    )
    if hasattr(response, "model_dump"):
        return response.model_dump(mode="json")
    if isinstance(response, dict):
        return response
    return {}


# ---------------------------------------------------------------------------
# Finalize successful upload response
# ---------------------------------------------------------------------------


async def finalize_successful_upload_response(
    *,
    draft_id: UUID,
    owner_email: str,
    run_row: dict[str, Any],
    draft_row: dict[str, Any],
    args: Any,
    poster_id: str,
    event_url: str | None,
    quality_warnings: list[str],
    persist_run_and_draft_state: Any,
    editor_url: str,
) -> dict[str, Any]:
    updated = await persist_run_and_draft_state(
        run_status=RUN_STATUS_PROCESSING,
        draft_status="processing",
        error_message=None,
        blockers=[],
        poster_id=poster_id,
        event_url=event_url,
    )
    synced_row = await sync_processing_run_from_poster_state(
        run_row=updated or run_row,
        owner_email=owner_email,
    )
    serialized = serialize_ingest_run_row(synced_row)
    draft = _serialize_draft_row(
        await _fetch_draft_for_owner(
            draft_id=draft_id,
            user_email=owner_email,
        )
        or draft_row
    )
    readiness = await compute_draft_publishability(
        draft_id=draft_id,
        draft_payload=draft,
        user_email=owner_email,
    )
    return build_ingest_response(
        run_payload=serialized,
        editor_url=editor_url,
        publish_ready=bool(readiness.get("publish_ready")),
        idempotency_hit=False,
        quality_warnings=quality_warnings,
        quality_failures=[],
        owner_review_url=build_draft_editor_url(args.draft_id),
    )
