"""Prepare/apply pipeline helpers for agentic runs (no canonical writes in Prepare)."""

from __future__ import annotations

import asyncio
import hashlib
import io
import json
import logging
import os
import re
import shutil
import tempfile
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from urllib.parse import quote, urlparse
from uuid import uuid4

import aiofiles
import asyncpg
import httpx
import numpy as np
from PIL import Image

from apps.agent.pipeline.context_doc import (
    build_context_doc_from_inputs,
    update_context_doc_with_enrichment_async,
)
from apps.agent.pipeline.enrich_entities import (
    InMemoryEntityCache,
    build_provider_registry,
)
from apps.agent.pipeline.pi_text_client import PiTextClient
from apps.agent.pipeline.prepared_bundle_schema import PREPARED_BUNDLE_SCHEMA_VERSION
from apps.agent.pipeline.pulse_script_verifier import (
    VerifierResult,
    build_verifier_guidance,
    verify_pulse_script,
)
from apps.agent.pipeline.scrape_websites import scrape_websites
from apps.agent.pipeline.validate_pulse import validate_pulse_script
from apps.agent.pipeline.vision_tool import run_vision_analysis
from apps.agent.settings import get_agentic_settings
from apps.agent.util import run_artifacts
from apps.agent.util.url_normalization import normalize_url, normalize_urls
from apps.ingestion.core.duplicate_checker import DuplicateChecker, DuplicateMatch
from apps.ingestion.core.embedding_service import EmbeddingService, EmbeddingServiceConfig
from apps.ingestion.core.poster_media_repository import PosterMediaInsert, PosterMediaRepository
from apps.ingestion.core.poster_repository import PosterRepository
from apps.ingestion.core.storage import (
    StorageBackendProtocol,
    get_storage_backend,
    validate_destination_key,
)
from apps.ingestion.core.storage_writer import StorageWriter
from apps.ingestion.core.types import IngestionMetadata
from apps.ingestion.core.video_processor import (
    VideoProcessingError,
    extract_poster_frame,
    probe_video_metadata,
    transcode_video,
)
from apps.pipeline.enrichment.compiler.pulse_compiler import (
    ENTITY_SEPARATOR,
    HEADLINER_SECTION_PATTERN,
    SPOTIFY_URL_PATTERN,
    OutputCleaner,
    PromptLoader,
)
from apps.pipeline.enrichment.compiler.spotify_dedupe import (
    collect_spotify_variants,
    dedupe_url_lines,
    insert_headliner_url,
    strip_non_headliner_spotify,
)
from apps.pipeline.enrichment.config import COMPILER_TEMPERATURE, load_config
from apps.pipeline.enrichment.protocols import EnrichmentProviderRegistry
from apps.pipeline.enrichment.repositories.base_repository import StatusUpdater
from apps.pipeline.enrichment.repositories.compiler_repository import CompilerRepository
from apps.pipeline.enrichment.repositories.event_repository import EventRepository
from apps.pipeline.enrichment.scrapers.website_scraper import ScrapeBatchResult
from apps.pipeline.enrichment.services.content_moderator import ContentModerator
from apps.pipeline.enrichment.services.enriched_entity_store import EnrichedEntityStore
from apps.pipeline.enrichment.services.entity_enrichment_runner import EntityEnrichmentRunner
from apps.pipeline.enrichment.services.entity_ranker import EntityRanker
from apps.pipeline.enrichment.services.entity_validator import EntityValidator
from apps.pipeline.enrichment.services.venue_resolver import VenueResolver
from apps.pipeline.enrichment.services.vision_storage import VisionResultStorage, VisionStorageInput
from apps.pipeline.enrichment.utils.llm_schema import normalize_vision_response
from apps.pipeline.enrichment.utils.metrics import increment_metric
from apps.shared.constants import (
    UNKNOWN_REGION,
    VISION_CONTEXT_SCRAPE_TIMEOUT_SECONDS,
)
from apps.shared.image_validator import (
    sanitize_filename,
    validate_extension,
    verify_image_content,
)
from apps.shared.locale_data import get_country_code
from apps.shared.maps_url_builder import build_google_maps_url
from apps.shared.path_utils import normalize_storage_key
from apps.shared.settings import settings
from apps.shared.url_validator import URLValidationError, validate_url_safe
from apps.shared.video_validator import (
    VideoValidationError,
    _validate_mime_type,
    _validate_video_size,
    _verify_video_signature,
    validate_video_extension,
)

logger = logging.getLogger(__name__)

SCRAPER_MODE_STRUCTURED = "structured"
ALLOWED_SCRAPER_MODES = {SCRAPER_MODE_STRUCTURED}
MAX_VERIFIER_ATTEMPTS = 2
URL_EXTRACT_PATTERN = re.compile(r"https?://[^\s)]+", re.IGNORECASE)
TRAILING_URL_PUNCTUATION = ".,;:!?)\\\"]'>"
SUPABASE_STAGED_PATH_PREFIX = "supabase://"


@dataclass(frozen=True)
class StagedMedia:
    media_type: str
    storage_path: str
    preview_path: str | None
    sort_order: int
    is_primary: bool
    width: int | None
    height: int | None
    duration_seconds: float | None
    suffix: str


@dataclass(frozen=True)
class PrepareResult:
    status: str
    prepared_bundle: dict[str, Any] | None
    prepared_bundle_summary: dict[str, Any] | None
    staged_media_path: str | None
    duplicate_of: dict[str, Any] | None
    warnings: list[str]
    error_message: str | None = None


@dataclass(frozen=True)
class ApplyResult:
    status: str
    poster_id: str | None
    event_url: str | None
    existing_poster_id: str | None = None
    applied_at: str | None = None
    errors: list[str] | None = None


@dataclass(frozen=True)
class IncomingMedia:
    filename: str
    content_type: str
    media_type: str
    content: bytes
    sort_order: int
    is_primary: bool


def _now_iso() -> str:
    return datetime.now(timezone.utc).isoformat()


class _ApplyAbortError(Exception):
    def __init__(self, result: ApplyResult) -> None:
        super().__init__(result.status)
        self.result = result


def _vision_has_extractable_event_data(vision_result: dict[str, Any]) -> bool:
    poster_text = str(vision_result.get("poster_text") or "").strip()
    if poster_text:
        return True

    events = vision_result.get("events")
    if isinstance(events, list):
        for event in events:
            if not isinstance(event, dict):
                continue
            # Treat any of these as "real" extracted content; otherwise we're likely looking at
            # a UI asset / wrong screenshot / icon strip, and downstream work will be garbage.
            if str(event.get("title") or "").strip():
                return True
            if str(event.get("datetime") or "").strip():
                return True
            if str(event.get("location") or "").strip():
                return True
            performers = event.get("performers")
            if isinstance(performers, list) and any(str(p or "").strip() for p in performers):
                return True
            datetimes = event.get("datetimes")
            if isinstance(datetimes, list) and any(str(dt or "").strip() for dt in datetimes):
                return True
    return False


def _parse_structured_sections(structured_content: str) -> dict[str, str]:
    if not structured_content:
        return {}
    sections: dict[str, str] = {}
    current_url: str | None = None
    current_lines: list[str] = []
    for line in structured_content.splitlines():
        if line.startswith("=== FROM: ") and line.endswith(" ==="):
            if current_url is not None:
                sections[current_url] = "\n".join(current_lines).strip()
            current_url = line[len("=== FROM: ") : -4].strip()
            current_lines = []
            continue
        current_lines.append(line)
    if current_url is not None:
        sections[current_url] = "\n".join(current_lines).strip()
    return sections


def _extract_snippets(text: str, *, max_snippets: int = 3, max_chars: int = 280) -> list[str]:
    if not text:
        return []
    lines = [line.strip() for line in text.splitlines() if line.strip()]
    snippets: list[str] = []
    for line in lines[:max_snippets]:
        snippet = line if len(line) <= max_chars else f"{line[: max_chars - 3].rstrip()}..."
        snippets.append(snippet)
    return snippets


def _build_vision_context_hint(
    *,
    location_hint: str | None,
    extra_context: str | None,
    ticketing_url: str | None,
    normalized_urls: list[str],
) -> str:
    lines: list[str] = []
    if location_hint:
        lines.append(f"Location hint: {location_hint}")
    if extra_context:
        lines.append(f"Extra context: {extra_context}")
    if ticketing_url:
        lines.append(f"Ticketing URL: {ticketing_url}")
    if normalized_urls:
        preview_urls = ", ".join(normalized_urls[:5])
        lines.append(f"User-provided URLs: {preview_urls}")
    return "\n".join(lines)


def _extract_vision_override(
    pre_input_outputs: dict[str, Any] | None,
) -> tuple[dict[str, Any] | None, float | None]:
    if not pre_input_outputs:
        return None, None
    override = pre_input_outputs.get("vision_result")
    if not isinstance(override, dict):
        return None, None
    if override.get("success") is False:
        return None, None
    vision_payload = override.get("vision_result")
    if not isinstance(vision_payload, dict):
        return None, None
    processing_time = override.get("processing_time")
    processing = float(processing_time) if isinstance(processing_time, (int, float)) else None
    return vision_payload, processing


async def _await_scrape_for_vision(
    scrape_task: asyncio.Task[ScrapeBatchResult],
) -> ScrapeBatchResult | None:
    try:
        return await asyncio.wait_for(
            asyncio.shield(scrape_task),
            timeout=VISION_CONTEXT_SCRAPE_TIMEOUT_SECONDS,
        )
    except asyncio.TimeoutError:
        return None
    except Exception as exc:
        logger.warning("Scrape failed before vision: %s", exc)
        return None


def _build_evidence_bundle(scrape_result: ScrapeBatchResult) -> list[dict[str, Any]]:
    sections = _parse_structured_sections(scrape_result.structured_content)
    urls = scrape_result.urls or list(sections.keys())
    evidence: list[dict[str, Any]] = []
    for url in urls:
        extract = sections.get(url, "")
        snippets = _extract_snippets(extract) or _extract_snippets(scrape_result.summary)
        evidence.append(
            {
                "url": url,
                "source": "scrape",
                "snippets": snippets,
                "structured_extract": extract,
            }
        )
    return evidence


def _build_duplicate_info(match: DuplicateMatch | None, *, reason: str) -> dict[str, Any] | None:
    if not match:
        return None
    event_url = f"{settings.site_url.rstrip('/')}/event/{match.poster_id}/"
    return {
        "poster_id": match.poster_id,
        "event_url": event_url,
        "reason": reason,
        "confidence": match.similarity,
    }


def _provider_names(registry: EnrichmentProviderRegistry | None) -> list[str]:
    if not registry:
        return []
    return sorted(
        {
            provider.provider_name
            for provider in registry.get_all_providers()
            if provider.provider_name
        }
    )


def _allow_local_staging_urls() -> bool:
    return settings.local_mode or settings.allow_local_urls


def _allowed_supabase_buckets() -> set[str]:
    return {
        bucket_name
        for bucket_name in (settings.drafts_bucket_name, settings.supabase_storage_bucket)
        if bucket_name
    }


def _build_supabase_staged_path(bucket: str, object_path: str) -> str:
    safe_path = normalize_storage_key(object_path)
    return f"{SUPABASE_STAGED_PATH_PREFIX}{bucket}/{safe_path}"


def _parse_supabase_staged_path(path: str) -> tuple[str, str]:
    if not path.startswith(SUPABASE_STAGED_PATH_PREFIX):
        raise ValueError("Supabase staged path missing supabase:// prefix")
    remainder = path[len(SUPABASE_STAGED_PATH_PREFIX) :]
    if not remainder or "/" not in remainder:
        raise ValueError("Supabase staged path missing bucket or object key")
    bucket, object_path = remainder.split("/", 1)
    if not bucket:
        raise ValueError("Supabase staged path bucket missing")
    safe_path = normalize_storage_key(object_path)
    return bucket, safe_path


def _extract_required_fields(search_blob: dict[str, Any] | None) -> list[str]:
    missing: list[str] = []
    if not search_blob or not search_blob.get("title"):
        missing.append("title")
    if search_blob is None:
        missing.append("date")
        missing.append("venue")
        return missing
    if not (search_blob.get("date") or search_blob.get("event_datetime")):
        missing.append("date")
    if not search_blob.get("venue_name"):
        missing.append("venue")
    return missing


def _load_embedding_payload(run_id: str | None) -> dict[str, Any] | None:
    if not run_id:
        return None
    try:
        run_dir = run_artifacts.ensure_run_dir(run_id)
    except ValueError:
        return None
    path = run_dir / "embedding_payload.json"
    if not path.exists():
        return None
    try:
        return json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None


def _apply_overrides(search_blob: dict[str, Any], overrides: dict[str, Any]) -> dict[str, Any]:
    if not overrides:
        return search_blob
    updated = dict(search_blob)
    for key, value in overrides.items():
        if value is None:
            continue
        updated[key] = value
    return updated


def _coerce_non_empty_str(value: Any) -> str | None:
    if not isinstance(value, str):
        return None
    normalized = value.strip()
    return normalized or None


def _coerce_dict(value: Any) -> dict[str, Any]:
    if isinstance(value, dict):
        return value
    return {}


def _coerce_str_list(value: Any, *, max_items: int = 25) -> list[str]:
    if not isinstance(value, list):
        return []
    normalized: list[str] = []
    for item in value:
        if not isinstance(item, str):
            continue
        cleaned = item.strip()
        if not cleaned or cleaned in normalized:
            continue
        normalized.append(cleaned)
        if len(normalized) >= max_items:
            break
    return normalized


def _canonical_event_from_search_blob(
    *,
    search_blob: dict[str, Any] | None,
    fallback_event: dict[str, Any] | None,
) -> dict[str, Any] | None:
    if not isinstance(search_blob, dict):
        return None
    fallback = fallback_event if isinstance(fallback_event, dict) else {}

    title = _coerce_non_empty_str(search_blob.get("title")) or _coerce_non_empty_str(
        fallback.get("title")
    )
    if not title:
        return None

    date_value = _coerce_non_empty_str(search_blob.get("date"))
    time_value = _coerce_non_empty_str(search_blob.get("time"))
    event_datetime = _coerce_non_empty_str(
        search_blob.get("event_datetime")
    ) or _coerce_non_empty_str(fallback.get("datetime"))
    parsed_datetimes = _coerce_str_list(search_blob.get("event_datetimes")) or _coerce_str_list(
        fallback.get("datetimes")
    )

    venue_name = _coerce_non_empty_str(search_blob.get("venue_name"))
    venue_address = _coerce_non_empty_str(search_blob.get("venue_address"))
    location = ", ".join(part for part in (venue_name, venue_address) if part).strip()
    if not location:
        location = _coerce_non_empty_str(fallback.get("location")) or ""

    schedule = _coerce_str_list([date_value] if date_value else [])
    if not schedule:
        schedule = _coerce_str_list(fallback.get("schedule"))

    time_info = _coerce_str_list([time_value] if time_value else [])
    for fallback_time in _coerce_str_list(fallback.get("time_info")):
        if fallback_time not in time_info:
            time_info.append(fallback_time)

    performers = _coerce_str_list(search_blob.get("participants"))
    if not performers:
        performers = _coerce_str_list(search_blob.get("artists"))
    if not performers:
        performers = _coerce_str_list(fallback.get("performers"))

    is_recurring = (
        bool(search_blob.get("is_recurring"))
        if "is_recurring" in search_blob
        else bool(fallback.get("is_recurring"))
    )
    recurrence_pattern = _coerce_non_empty_str(
        search_blob.get("recurrence_pattern")
    ) or _coerce_non_empty_str(fallback.get("recurrence_pattern"))
    pricing = _coerce_dict(search_blob.get("pricing")) or _coerce_dict(fallback.get("pricing"))
    description = _coerce_non_empty_str(search_blob.get("description")) or _coerce_non_empty_str(
        fallback.get("description")
    )

    return {
        "title": title,
        "description": description or "",
        "schedule": schedule,
        "time_info": time_info,
        "location": location,
        "performers": performers,
        "datetime": event_datetime,
        "datetimes": parsed_datetimes,
        "pricing": pricing,
        "is_recurring": is_recurring,
        "recurrence_pattern": recurrence_pattern,
    }


def _canonical_events_for_apply(
    *,
    vision_result: dict[str, Any],
    search_blob: dict[str, Any] | None,
) -> list[dict[str, Any]]:
    raw_events = vision_result.get("events") if isinstance(vision_result, dict) else []
    fallback_event = raw_events[0] if isinstance(raw_events, list) and raw_events else None
    canonical = _canonical_event_from_search_blob(
        search_blob=search_blob if isinstance(search_blob, dict) else None,
        fallback_event=fallback_event if isinstance(fallback_event, dict) else None,
    )
    if canonical:
        return [canonical]
    if not isinstance(raw_events, list):
        return []
    return [event for event in raw_events if isinstance(event, dict)]


def _event_type_for_apply(
    *,
    search_blob: dict[str, Any] | None,
    vision_result: dict[str, Any],
) -> str | None:
    if isinstance(search_blob, dict):
        event_type = _coerce_non_empty_str(search_blob.get("event_type"))
        if event_type:
            return event_type
        type_tags = _coerce_str_list(search_blob.get("type_tags"), max_items=1)
        if type_tags:
            return type_tags[0]

    vision_context = vision_result.get("vision_context") if isinstance(vision_result, dict) else {}
    if not isinstance(vision_context, dict):
        return None
    return _coerce_non_empty_str(vision_context.get("event_type"))


def _parse_sort_order(value: Any, *, field_name: str) -> int:
    if value is None:
        return 0
    try:
        parsed = int(value)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"{field_name} must be an integer") from exc
    if parsed < 0:
        raise ValueError(f"{field_name} must be >= 0")
    return parsed


def _validate_media_items(media_items: Any) -> tuple[list[dict[str, Any]], dict[str, Any]]:
    if not isinstance(media_items, list):
        raise ValueError("media_items must be a list")
    validated: list[dict[str, Any]] = []
    primary_item: dict[str, Any] | None = None
    for idx, raw in enumerate(media_items):
        if not isinstance(raw, dict):
            raise ValueError(f"media_items[{idx}] must be an object")
        media_type = raw.get("media_type")
        if media_type not in {"image", "video"}:
            raise ValueError(f"media_items[{idx}].media_type must be 'image' or 'video'")
        sort_order = _parse_sort_order(
            raw.get("sort_order"), field_name=f"media_items[{idx}].sort_order"
        )
        item = dict(raw)
        item["sort_order"] = sort_order
        validated.append(item)
        if item.get("is_primary") and primary_item is None:
            primary_item = item
    if not primary_item:
        raise ValueError("Primary media missing from prepared bundle")
    return validated, primary_item


def _validate_image_bytes(
    *,
    filename: str,
    content: bytes,
) -> str:
    safe_name = sanitize_filename(filename)
    ext = validate_extension(safe_name)
    verify_image_content(content)
    return ext


def _validate_video_bytes(
    *,
    filename: str,
    content_type: str | None,
    content: bytes,
) -> str:
    safe_name = sanitize_filename(filename)
    ext = validate_video_extension(safe_name)
    _validate_mime_type(content_type)
    _validate_video_size(content)
    _verify_video_signature(content)
    return ext


def _image_dimensions(content: bytes) -> tuple[int | None, int | None]:
    try:
        with Image.open(io.BytesIO(content)) as image:
            return image.width, image.height
    except Exception:
        return None, None


async def _write_temp_file(suffix: str, content: bytes) -> str:
    fd, path = await asyncio.to_thread(tempfile.mkstemp, suffix=suffix, dir=tempfile.gettempdir())
    await asyncio.to_thread(os.close, fd)
    async with aiofiles.open(path, "wb") as handle:
        await handle.write(content)
    return path


async def _remove_temp_file(path: str | None) -> None:
    if not path:
        return
    if await asyncio.to_thread(os.path.exists, path):
        await asyncio.to_thread(os.remove, path)


async def _temp_dir() -> str:
    return await asyncio.to_thread(tempfile.mkdtemp)


async def _remove_dir(path: str | None) -> None:
    if not path:
        return

    def _cleanup() -> None:
        target = Path(path)
        if target.exists() and target.is_dir():
            shutil.rmtree(target, ignore_errors=True)

    await asyncio.to_thread(_cleanup)


async def write_temp_file(suffix: str, content: bytes) -> str:
    return await _write_temp_file(suffix, content)


async def remove_temp_file(path: str | None) -> None:
    await _remove_temp_file(path)


async def create_temp_dir() -> str:
    return await _temp_dir()


async def remove_dir(path: str | None) -> None:
    await _remove_dir(path)


async def _cleanup_storage_paths(
    storage_backend: StorageBackendProtocol,
    paths: Iterable[str],
) -> None:
    unique = [path for path in dict.fromkeys(paths) if path]
    for path in unique:
        try:
            await asyncio.to_thread(storage_backend.delete_file, path)
        except Exception as exc:
            logger.warning("Failed to cleanup storage path %s: %s", path, exc)


def _staging_backend() -> tuple[StorageBackendProtocol, str]:
    if settings.supabase_storage_bucket:
        from apps.ingestion.core.supabase_storage import SupabaseStorageBackend

        bucket = settings.drafts_bucket_name or settings.supabase_storage_bucket
        return SupabaseStorageBackend(bucket_name=bucket), "agentic"
    if settings.gcs_bucket_name:
        from apps.ingestion.core.gcs_storage import GCSStorageBackend

        return GCSStorageBackend(settings.gcs_bucket_name), "drafts/agentic"
    if settings.local_mode:
        from apps.ingestion.core.local_storage import LocalStorageBackend

        base = Path(settings.poster_storage_dir) / "drafts"
        return LocalStorageBackend(str(base)), "agentic"
    return get_storage_backend(), "drafts/agentic"


def _validate_staged_media_path(path: str) -> str:
    if not isinstance(path, str) or not path:
        raise ValueError("Staged media path missing")
    if path.startswith(SUPABASE_STAGED_PATH_PREFIX):
        try:
            bucket, _object_path = _parse_supabase_staged_path(path)
        except ValueError as exc:
            raise ValueError("Supabase staged path invalid") from exc
        if bucket not in _allowed_supabase_buckets():
            raise ValueError("Supabase staged path bucket is not configured")
        return path
    if path.startswith("gs://"):
        bucket = settings.gcs_bucket_name
        if bucket and path.startswith(f"gs://{bucket}/"):
            return path
        raise ValueError("Staged media path is not in the configured GCS bucket")

    if path.startswith("http://") or path.startswith("https://"):
        try:
            validated = validate_url_safe(path, allow_local_urls=_allow_local_staging_urls())
        except URLValidationError as exc:
            raise ValueError("Staged media URL failed validation") from exc
        parsed = urlparse(validated)
        supabase_host = (
            urlparse(settings.supabase_url or "").netloc if settings.supabase_url else ""
        )
        if supabase_host and parsed.netloc == supabase_host:
            for bucket in _allowed_supabase_buckets():
                if f"/storage/v1/object/public/{bucket}/" in parsed.path:
                    return validated
        if (
            settings.gcs_bucket_name
            and parsed.netloc == "storage.googleapis.com"
            and parsed.path.startswith(f"/{settings.gcs_bucket_name}/")
        ):
            return validated
        raise ValueError("Staged media URL is not in configured storage")

    if settings.local_mode:
        resolved = Path(path).resolve()
        base = (Path(settings.poster_storage_dir) / "drafts").resolve()
        try:
            if resolved.is_relative_to(base):
                return str(resolved)
        except AttributeError:
            if str(resolved).startswith(str(base)):
                return str(resolved)
        raise ValueError("Staged media path is outside local drafts storage")

    raise ValueError("Unsupported staged media path")


def _validated_staged_media_path(path: Any, *, field_name: str) -> str:
    if not isinstance(path, str) or not path:
        raise ValueError(f"{field_name} missing")
    try:
        return _validate_staged_media_path(path)
    except Exception as exc:
        raise ValueError(f"{field_name} invalid: {exc}") from exc


def _stage_key(prefix: str, run_id: str, suffix: str) -> str:
    raw_key = f"{prefix}/{run_id}/{uuid4().hex}{suffix}"
    return validate_destination_key(raw_key)


def _is_supabase_backend(storage_backend: StorageBackendProtocol) -> bool:
    try:
        from apps.ingestion.core.supabase_storage import SupabaseStorageBackend
    except Exception:
        return False
    return isinstance(storage_backend, SupabaseStorageBackend)


def _staged_storage_path(
    storage_backend: StorageBackendProtocol,
    *,
    destination_key: str,
    stored_path: str,
) -> str:
    if _is_supabase_backend(storage_backend):
        bucket = getattr(storage_backend, "bucket_name", None)
        if not bucket:
            raise ValueError("Supabase storage backend missing bucket name")
        return _build_supabase_staged_path(bucket, destination_key)
    return stored_path


async def _download_to_temp(path_or_url: str, *, suffix: str) -> str:
    if path_or_url.startswith(SUPABASE_STAGED_PATH_PREFIX):
        return await _download_supabase(path_or_url, suffix=suffix)
    if path_or_url.startswith("gs://"):
        return await _download_gcs(path_or_url, suffix=suffix)
    if path_or_url.startswith("http://") or path_or_url.startswith("https://"):
        return await _download_http(path_or_url, suffix=suffix)
    exists = await asyncio.to_thread(os.path.exists, path_or_url)
    if exists:
        return path_or_url
    raise FileNotFoundError(f"Staged media not found: {path_or_url}")


async def _download_http(url: str, *, suffix: str) -> str:
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(url)
        response.raise_for_status()
        content = response.content
    temp_path = await _write_temp_file(suffix, content)
    return temp_path


async def _download_supabase(path_or_url: str, *, suffix: str) -> str:
    bucket, object_path = _parse_supabase_staged_path(path_or_url)
    if bucket not in _allowed_supabase_buckets():
        raise ValueError("Supabase staged path bucket is not configured")
    base_url = settings.supabase_url
    secret_key = settings.supabase_secret_key
    if not base_url or not secret_key:
        raise ValueError("Supabase URL or secret key missing")
    encoded_path = quote(object_path, safe="/")
    url = f"{base_url.rstrip('/')}/storage/v1/object/{bucket}/{encoded_path}"
    headers = {
        "apikey": secret_key,
        "Authorization": f"Bearer {secret_key}",
    }
    async with httpx.AsyncClient(timeout=30.0) as client:
        response = await client.get(url, headers=headers)
        response.raise_for_status()
        content = response.content
    temp_path = await _write_temp_file(suffix, content)
    return temp_path


async def _download_gcs(path_or_url: str, *, suffix: str) -> str:
    from google.cloud import storage

    if not path_or_url.startswith("gs://"):
        raise ValueError("GCS path must start with gs://")
    bucket_name, object_name = path_or_url[5:].split("/", 1)
    client = storage.Client()
    bucket = client.bucket(bucket_name)
    blob = bucket.blob(object_name)
    temp_path = await _write_temp_file(suffix, b"")
    await asyncio.to_thread(blob.download_to_filename, temp_path)
    return temp_path


async def _scrape_urls(
    urls: list[str],
    *,
    mode: str,
    poster_text: str | None,
    run_id: str,
) -> ScrapeBatchResult:
    def empty_scrape_result() -> ScrapeBatchResult:
        return ScrapeBatchResult(summary="", structured_content="", urls=[], used_llm=False)

    if not urls:
        return empty_scrape_result()

    if mode not in ALLOWED_SCRAPER_MODES:
        raise ValueError(f"Invalid scraper_mode: {mode}")

    try:
        result = await scrape_websites(
            urls,
            poster_text=poster_text,
            run_id=run_id,
            stage="scrape",
            mode=mode,
        )
        summary = result.get("summary", "")
        structured = result.get("structured_content", "")
        used_llm = bool(result.get("used_llm"))
        if summary or structured:
            return ScrapeBatchResult(
                summary=summary or structured,
                structured_content=structured,
                urls=result.get("urls", urls),
                used_llm=used_llm,
            )
    except Exception as exc:
        logger.warning("Scrape failed: %s", exc)
    return empty_scrape_result()


def _extract_region(location_hint: str | None) -> str:
    if not location_hint:
        return UNKNOWN_REGION

    parts = [part.strip() for part in location_hint.split(",") if part.strip()]
    for part in reversed(parts):
        code = get_country_code(part)
        if code:
            return code

    fallback = get_country_code(location_hint)
    return fallback or UNKNOWN_REGION


def _normalize_url(value: str) -> str:
    cleaned = value.strip()
    while cleaned and cleaned[-1] in TRAILING_URL_PUNCTUATION:
        cleaned = cleaned[:-1]
    return cleaned


def _extract_script_urls(pulse_script: str) -> set[str]:
    if not pulse_script:
        return set()
    matches = URL_EXTRACT_PATTERN.findall(pulse_script)
    return {_normalize_url(match) for match in matches if match}


def _build_compiler_prompt(
    *,
    system_prompt: str,
    context_doc: str,
    verifier_guidance: str | None,
) -> str:
    prompt = f"{system_prompt}\n\n---\n\n## CONTEXT DOCUMENT\n\n{context_doc}"
    if verifier_guidance:
        prompt = (
            f"{prompt}\n\n---\n\n## VERIFIER ISSUES\n{verifier_guidance}\n"
            "\nPlease fix the script to address the issues above while following the prompt rules."
        )
    return prompt


def _apply_spotify_dedupe(cleaned_script: str, headliner_spotify_url: str | None) -> str:
    if not headliner_spotify_url:
        return cleaned_script
    variants = collect_spotify_variants(headliner_spotify_url)
    if ENTITY_SEPARATOR not in cleaned_script:
        main_content = insert_headliner_url(cleaned_script, headliner_spotify_url)
        main_content = strip_non_headliner_spotify(main_content, variants)
        return dedupe_url_lines(main_content, variants, keep_first=True)
    main_content, entity_block = cleaned_script.split(ENTITY_SEPARATOR, 1)
    if not any(url in main_content for url in variants):
        main_content = insert_headliner_url(main_content, headliner_spotify_url)
    main_content = strip_non_headliner_spotify(main_content, variants)
    main_deduped = dedupe_url_lines(main_content, variants, keep_first=True)
    entity_deduped = dedupe_url_lines(
        f"{ENTITY_SEPARATOR}{entity_block}",
        variants,
        keep_first=False,
    )
    return main_deduped + entity_deduped


async def _update_context_document(
    db_pool: asyncpg.Pool,
    *,
    poster_id: str,
    context_document: str,
    conn: asyncpg.Connection | None = None,
) -> None:
    query = """
        UPDATE vision_analysis
        SET context_document = $1,
            updated_at = NOW()
        WHERE poster_id = $2
    """
    if conn is None:
        async with db_pool.acquire() as conn_ctx:
            await conn_ctx.execute(query, context_document, poster_id)
        return

    await conn.execute(query, context_document, poster_id)


async def prepare_bundle(
    *,
    run_id: str,
    primary_media: IncomingMedia,
    additional_media: list[IncomingMedia],
    user_provided_urls: list[str] | None,
    ticketing_url: str | None,
    location_hint: str | None,
    venue_place_id: str | None,
    extra_context: str | None,
    metadata: dict[str, Any] | None,
    pre_input_outputs: dict[str, Any] | None,
    budgets: dict[str, Any] | None,
    scraper_mode: str,
    allow_server_scraping: bool,
    enrichment_providers: set[str] | None,
    force_prepare: bool,
    dedupe_on_prepare: bool,
    db_pool: asyncpg.Pool,
) -> PrepareResult:
    warnings: list[str] = []
    config = load_config()
    pi_settings = get_agentic_settings()
    pi_text_client = PiTextClient(settings=pi_settings)
    duplicate_checker = DuplicateChecker()

    # Validate + prepare primary media
    primary_image_suffix: str | None = None
    if primary_media.media_type == "video":
        try:
            _validate_video_bytes(
                filename=primary_media.filename,
                content_type=primary_media.content_type,
                content=primary_media.content,
            )
        except VideoValidationError as exc:
            return PrepareResult(
                status="failed",
                prepared_bundle=None,
                prepared_bundle_summary=None,
                staged_media_path=None,
                duplicate_of=None,
                warnings=[],
                error_message=str(exc),
            )
    else:
        try:
            primary_image_suffix = _validate_image_bytes(
                filename=primary_media.filename,
                content=primary_media.content,
            )
        except Exception as exc:
            return PrepareResult(
                status="failed",
                prepared_bundle=None,
                prepared_bundle_summary=None,
                staged_media_path=None,
                duplicate_of=None,
                warnings=[],
                error_message=str(exc),
            )

    # Stage 1: embedding + dedupe (use poster frame for videos)
    embedding_input_bytes = primary_media.content
    embedding_source_suffix = primary_image_suffix or Path(primary_media.filename).suffix or ".jpg"
    poster_frame_path: str | None = None
    temp_video_dir: str | None = None
    temp_video_path: str | None = None
    temp_primary_path: str | None = None
    transcoded_primary_path: str | None = None
    video_metadata: dict[str, Any] | None = None
    model_result = None
    duplicate_match: DuplicateMatch | None = None
    text_hash: str | None = None

    try:
        if primary_media.media_type == "video":
            temp_video_dir = await _temp_dir()
            temp_video_path = await _write_temp_file(
                Path(primary_media.filename).suffix or ".mp4",
                primary_media.content,
            )
            try:
                transcoded_primary_path = await transcode_video(temp_video_path, temp_video_dir)
                poster_frame_path = await extract_poster_frame(
                    transcoded_primary_path, temp_video_dir
                )
                video_metadata = await probe_video_metadata(transcoded_primary_path)
            except VideoProcessingError as exc:
                return PrepareResult(
                    status="failed",
                    prepared_bundle=None,
                    prepared_bundle_summary=None,
                    staged_media_path=None,
                    duplicate_of=None,
                    warnings=warnings,
                    error_message=str(exc),
                )
            except Exception as exc:
                return PrepareResult(
                    status="failed",
                    prepared_bundle=None,
                    prepared_bundle_summary=None,
                    staged_media_path=None,
                    duplicate_of=None,
                    warnings=warnings,
                    error_message=str(exc),
                )
            if not poster_frame_path:
                return PrepareResult(
                    status="failed",
                    prepared_bundle=None,
                    prepared_bundle_summary=None,
                    staged_media_path=None,
                    duplicate_of=None,
                    warnings=warnings,
                    error_message="Failed to extract poster frame",
                )
            async with aiofiles.open(poster_frame_path, "rb") as poster_file:
                embedding_input_bytes = await poster_file.read()
            embedding_source_suffix = ".jpg"

        temp_primary_path = await _write_temp_file(embedding_source_suffix, embedding_input_bytes)

        embedding_service = EmbeddingService(
            EmbeddingServiceConfig(
                base_url=settings.model_service_url,
                timeout_seconds=settings.model_service_timeout_seconds,
                min_similarity=settings.sscd_threshold,
                top_n=settings.top_n_similar,
            )
        )
        try:
            model_result = await embedding_service.fetch_embedding(
                temp_primary_path,
                image_bytes=embedding_input_bytes,
            )
        except Exception as exc:
            return PrepareResult(
                status="failed",
                prepared_bundle=None,
                prepared_bundle_summary=None,
                staged_media_path=None,
                duplicate_of=None,
                warnings=warnings,
                error_message=str(exc),
            )
        if model_result is None:
            return PrepareResult(
                status="failed",
                prepared_bundle=None,
                prepared_bundle_summary=None,
                staged_media_path=None,
                duplicate_of=None,
                warnings=warnings,
                error_message="Model service unavailable",
            )

        if dedupe_on_prepare:
            duplicate_match = duplicate_checker.find_best_match(
                model_result.similar_posters,
                min_similarity=float(settings.sscd_threshold),
            )
            if duplicate_match and not force_prepare:
                duplicate_info = _build_duplicate_info(duplicate_match, reason="similarity_match")
                return PrepareResult(
                    status="duplicate",
                    prepared_bundle=None,
                    prepared_bundle_summary=None,
                    staged_media_path=None,
                    duplicate_of=duplicate_info,
                    warnings=warnings,
                )

        embedding_bytes = model_result.embedding.tobytes()
        text_hash = hashlib.md5(embedding_bytes, usedforsecurity=False).hexdigest()
        if dedupe_on_prepare:
            # Check text_hash duplicates against DB for parity
            async with db_pool.acquire() as conn:
                existing = await conn.fetchrow(
                    """
                    SELECT poster_id, status
                    FROM posters
                    WHERE text_hash = $1
                      AND published = TRUE
                    LIMIT 1
                    """,
                    text_hash,
                )
            if existing and not force_prepare:
                duplicate_info = _build_duplicate_info(
                    DuplicateMatch(
                        poster_id=str(existing["poster_id"]),
                        similarity=float(settings.sscd_threshold),
                    ),
                    reason="text_hash",
                )
                return PrepareResult(
                    status="duplicate",
                    prepared_bundle=None,
                    prepared_bundle_summary=None,
                    staged_media_path=None,
                    duplicate_of=duplicate_info,
                    warnings=warnings,
                )

        # Stage media to draft-style storage
        backend, prefix = _staging_backend()
        staged_items: list[StagedMedia] = []

        if primary_media.media_type == "video":
            if not transcoded_primary_path:
                return PrepareResult(
                    status="failed",
                    prepared_bundle=None,
                    prepared_bundle_summary=None,
                    staged_media_path=None,
                    duplicate_of=None,
                    warnings=warnings,
                    error_message="Transcoded video missing",
                )
            video_key = _stage_key(prefix, run_id, ".mp4")
            stored_video_path = await asyncio.to_thread(
                backend.store_file, transcoded_primary_path, video_key
            )
            video_storage_path = _staged_storage_path(
                backend,
                destination_key=video_key,
                stored_path=str(stored_video_path),
            )
            preview_key = _stage_key(prefix, run_id, ".jpg")
            stored_preview_path = await asyncio.to_thread(
                backend.store_file,
                poster_frame_path,
                preview_key,  # type: ignore[arg-type]
            )
            preview_storage_path = _staged_storage_path(
                backend,
                destination_key=preview_key,
                stored_path=str(stored_preview_path),
            )

            staged_items.append(
                StagedMedia(
                    media_type="video",
                    storage_path=video_storage_path,
                    preview_path=preview_storage_path,
                    sort_order=primary_media.sort_order,
                    is_primary=True,
                    width=video_metadata.get("width") if isinstance(video_metadata, dict) else None,
                    height=video_metadata.get("height")
                    if isinstance(video_metadata, dict)
                    else None,
                    duration_seconds=video_metadata.get("duration_seconds")
                    if isinstance(video_metadata, dict)
                    else None,
                    suffix=".mp4",
                )
            )
        else:
            primary_key = _stage_key(prefix, run_id, embedding_source_suffix)
            stored_primary_path = await asyncio.to_thread(
                backend.store_file, temp_primary_path, primary_key
            )
            primary_storage_path = _staged_storage_path(
                backend,
                destination_key=primary_key,
                stored_path=str(stored_primary_path),
            )
            width, height = _image_dimensions(primary_media.content)
            staged_items.append(
                StagedMedia(
                    media_type="image",
                    storage_path=primary_storage_path,
                    preview_path=None,
                    sort_order=primary_media.sort_order,
                    is_primary=True,
                    width=width,
                    height=height,
                    duration_seconds=None,
                    suffix=embedding_source_suffix,
                )
            )

        # Stage additional media
        for media in additional_media:
            if media.media_type == "video":
                try:
                    _validate_video_bytes(
                        filename=media.filename,
                        content_type=media.content_type,
                        content=media.content,
                    )
                except VideoValidationError as exc:
                    warnings.append(str(exc))
                    continue

                temp_dir = await _temp_dir()
                temp_path = await _write_temp_file(
                    Path(media.filename).suffix or ".mp4",
                    media.content,
                )
                try:
                    transcoded_path = await transcode_video(temp_path, temp_dir)
                    poster_frame = await extract_poster_frame(transcoded_path, temp_dir)
                    metadata_payload = await probe_video_metadata(transcoded_path)
                    video_key = _stage_key(prefix, run_id, ".mp4")
                    preview_key = _stage_key(prefix, run_id, ".jpg")
                    stored_video_path = await asyncio.to_thread(
                        backend.store_file, transcoded_path, video_key
                    )
                    stored_preview_path = await asyncio.to_thread(
                        backend.store_file, poster_frame, preview_key
                    )
                    video_storage_path = _staged_storage_path(
                        backend,
                        destination_key=video_key,
                        stored_path=str(stored_video_path),
                    )
                    preview_storage_path = _staged_storage_path(
                        backend,
                        destination_key=preview_key,
                        stored_path=str(stored_preview_path),
                    )
                    staged_items.append(
                        StagedMedia(
                            media_type="video",
                            storage_path=video_storage_path,
                            preview_path=preview_storage_path,
                            sort_order=media.sort_order,
                            is_primary=False,
                            width=metadata_payload.get("width")
                            if isinstance(metadata_payload, dict)
                            else None,
                            height=metadata_payload.get("height")
                            if isinstance(metadata_payload, dict)
                            else None,
                            duration_seconds=metadata_payload.get("duration_seconds")
                            if isinstance(metadata_payload, dict)
                            else None,
                            suffix=".mp4",
                        )
                    )
                except Exception as exc:
                    warnings.append(f"Skipped additional video: {exc}")
                finally:
                    await _remove_temp_file(temp_path)
                    await _remove_dir(temp_dir)
            else:
                try:
                    _validate_image_bytes(
                        filename=media.filename,
                        content=media.content,
                    )
                except Exception as exc:
                    warnings.append(str(exc))
                    continue
                temp_path = await _write_temp_file(
                    Path(media.filename).suffix or ".jpg",
                    media.content,
                )
                try:
                    img_key = _stage_key(prefix, run_id, Path(media.filename).suffix or ".jpg")
                    stored_path = await asyncio.to_thread(backend.store_file, temp_path, img_key)
                    image_storage_path = _staged_storage_path(
                        backend,
                        destination_key=img_key,
                        stored_path=str(stored_path),
                    )
                    width, height = _image_dimensions(media.content)
                    staged_items.append(
                        StagedMedia(
                            media_type="image",
                            storage_path=image_storage_path,
                            preview_path=None,
                            sort_order=media.sort_order,
                            is_primary=False,
                            width=width,
                            height=height,
                            duration_seconds=None,
                            suffix=Path(media.filename).suffix or ".jpg",
                        )
                    )
                except Exception as exc:
                    warnings.append(f"Skipped additional image: {exc}")
                finally:
                    await _remove_temp_file(temp_path)

        staged_primary = next((item for item in staged_items if item.is_primary), None)
        staged_media_path = None
        if staged_primary:
            staged_media_path = (
                staged_primary.preview_path
                if staged_primary.media_type == "video"
                else staged_primary.storage_path
            )
    except Exception as exc:
        return PrepareResult(
            status="failed",
            prepared_bundle=None,
            prepared_bundle_summary=None,
            staged_media_path=None,
            duplicate_of=None,
            warnings=warnings,
            error_message=str(exc),
        )
    finally:
        await _remove_temp_file(temp_primary_path)
        await _remove_temp_file(temp_video_path)
        await _remove_dir(temp_video_dir)

    if model_result is None or text_hash is None:
        return PrepareResult(
            status="failed",
            prepared_bundle=None,
            prepared_bundle_summary=None,
            staged_media_path=None,
            duplicate_of=None,
            warnings=warnings,
            error_message="Embedding extraction failed",
        )

    # Stage 2: scrape + vision + context
    normalized_urls = normalize_urls(user_provided_urls, allow_local_urls=False, validate=True)
    if ticketing_url:
        ticket = normalize_url(ticketing_url, allow_local_urls=False)
        if ticket and ticket not in normalized_urls:
            normalized_urls.append(ticket)
    if not staged_media_path:
        return PrepareResult(
            status="failed",
            prepared_bundle=None,
            prepared_bundle_summary=None,
            staged_media_path=None,
            duplicate_of=None,
            warnings=warnings,
            error_message="Staged media path missing",
        )

    if allow_server_scraping:
        scrape_task = asyncio.create_task(
            _scrape_urls(
                normalized_urls,
                mode=scraper_mode,
                poster_text=None,
                run_id=run_id,
            )
        )
    else:
        if normalized_urls:
            warnings.append(
                "Server-side URL scraping disabled; caller-supplied research artifacts are required."
            )

        async def _immediate_empty_scrape_result() -> ScrapeBatchResult:
            return ScrapeBatchResult(summary="", structured_content="", urls=[], used_llm=False)

        scrape_task = asyncio.create_task(_immediate_empty_scrape_result())

    vision_override, vision_override_time = _extract_vision_override(pre_input_outputs)
    vision_processing_time: float | None = None

    if vision_override:
        vision_result = normalize_vision_response(vision_override)
        if vision_override_time is not None:
            vision_result["vision_processing_time"] = vision_override_time
        vision_processing_time = vision_override_time
    else:
        # Fetch existing event types for prompt injection
        vision_storage = VisionResultStorage(db_pool)
        event_types_task = asyncio.create_task(vision_storage.get_existing_event_types())

        try:
            vision_temp_path = await _write_temp_file(
                embedding_source_suffix,
                embedding_input_bytes,
            )
        except Exception as exc:
            return PrepareResult(
                status="failed",
                prepared_bundle=None,
                prepared_bundle_summary=None,
                staged_media_path=staged_media_path,
                duplicate_of=None,
                warnings=warnings,
                error_message=f"Failed to stage vision image: {exc}",
            )

        try:
            scrape_for_vision = await _await_scrape_for_vision(scrape_task)
            existing_event_types = await event_types_task
            vision_context_doc = (
                scrape_for_vision.summary
                if scrape_for_vision and scrape_for_vision.summary
                else _build_vision_context_hint(
                    location_hint=location_hint,
                    extra_context=extra_context,
                    ticketing_url=ticketing_url,
                    normalized_urls=normalized_urls,
                )
            )
            vision_analysis = await run_vision_analysis(
                image_path=vision_temp_path,
                context_doc=vision_context_doc,
                location_hint=location_hint,
                extra_context=extra_context,
                existing_event_types=existing_event_types,
                max_tokens=config.vision_max_tokens,
                poster_id=None,
                run_id=run_id,
                stage="pre_enrichment",
                settings=pi_settings,
            )
        except Exception as exc:
            return PrepareResult(
                status="failed",
                prepared_bundle=None,
                prepared_bundle_summary=None,
                staged_media_path=staged_media_path,
                duplicate_of=None,
                warnings=warnings,
                error_message=str(exc),
            )
        finally:
            await _remove_temp_file(vision_temp_path)

        if not vision_analysis.success or not vision_analysis.vision_result:
            return PrepareResult(
                status="failed",
                prepared_bundle=None,
                prepared_bundle_summary=None,
                staged_media_path=staged_media_path,
                duplicate_of=None,
                warnings=warnings,
                error_message=vision_analysis.error or "Vision analysis failed",
            )

        vision_result = normalize_vision_response(vision_analysis.vision_result)
        vision_processing_time = vision_analysis.processing_time
        vision_result["vision_processing_time"] = vision_processing_time

    vision_processing_time = float(vision_processing_time or 0.0)
    vision_result["vision_processing_time"] = vision_processing_time

    if not _vision_has_extractable_event_data(vision_result):
        scrape_task.cancel()
        return PrepareResult(
            status="failed",
            prepared_bundle=None,
            prepared_bundle_summary=None,
            staged_media_path=staged_media_path,
            duplicate_of=None,
            warnings=warnings,
            error_message=(
                "Vision analysis produced no extractable event data "
                "(empty poster_text and no event title/datetime/location/performers). "
                "This usually means the wrong image was uploaded (e.g., an Instagram UI asset)."
            ),
        )

    try:
        scrape_result = await scrape_task
    except Exception as exc:
        logger.warning("Scrape failed; continuing without scraped content: %s", exc)
        scrape_result = ScrapeBatchResult(
            summary="",
            structured_content="",
            urls=[],
            used_llm=False,
        )

    moderator = ContentModerator()
    moderation = moderator.check(vision_result)
    if not moderation.is_safe:
        evidence_sources = _build_evidence_bundle(scrape_result)
        checks = {
            "schema_valid": True,
            "pulse_valid": False,
            "required_fields_missing": [],
            "hallucinated_urls": [],
            "duplicate_candidate": None,
            "budget_exceeded": False,
        }
        prepared_bundle = {
            "schema_version": PREPARED_BUNDLE_SCHEMA_VERSION,
            "run_id": run_id,
            "created_at": _now_iso(),
            "inputs": {
                "media": {
                    "sha256": hashlib.sha256(primary_media.content).hexdigest(),
                    "content_type": primary_media.content_type,
                    "draft_storage_path": staged_media_path,
                    "width": staged_primary.width if staged_primary else None,
                    "height": staged_primary.height if staged_primary else None,
                },
                "user_provided_urls": normalized_urls,
                "ticketing_url": ticketing_url,
                "location_hint": location_hint,
                "venue_place_id": venue_place_id,
                "extra_context": extra_context,
                "pre_input_outputs": pre_input_outputs,
                "metadata": metadata,
            },
            "budgets": budgets or {},
            "artifacts": {
                "scrape": {
                    "mode_used": scraper_mode,
                    "urls_scraped": scrape_result.urls,
                    "summary_text": scrape_result.summary,
                    "structured_content": scrape_result.structured_content,
                },
                "vision": {
                    "vision_model": pi_settings.pi_model,
                    "vision_result": vision_result,
                    "moderation": {
                        "is_safe": moderation.is_safe,
                        "rejection_reason": moderation.rejection_reason,
                        "rejection_details": moderation.rejection_details,
                    },
                    "processing_time": vision_processing_time,
                },
            },
            "evidence": {"sources": evidence_sources},
            "checks": checks,
            "apply_payload": {},
        }
        summary = {
            "title": None,
            "date": None,
            "venue_name": None,
            "required_fields_missing": [],
        }
        return PrepareResult(
            status="rejected",
            prepared_bundle=prepared_bundle,
            prepared_bundle_summary=summary,
            staged_media_path=staged_media_path,
            duplicate_of=None,
            warnings=warnings,
            error_message=moderation.rejection_reason or "Content rejected",
        )

    # Retry scrape with vision poster text when initial scrape empty
    if (
        allow_server_scraping
        and not scrape_result.summary
        and not scrape_result.structured_content
        and normalized_urls
    ):
        retry_scrape = await _scrape_urls(
            normalized_urls,
            mode=scraper_mode,
            poster_text=vision_result.get("poster_text"),
            run_id=run_id,
        )
        if retry_scrape.summary or retry_scrape.structured_content:
            scrape_result = retry_scrape

    context_doc_stage2 = build_context_doc_from_inputs(
        poster_text=vision_result.get("poster_text", ""),
        vision_context=vision_result.get("vision_context", {}),
        events=vision_result.get("events", []),
        entities=vision_result.get("entities", []),
        scraped_content=scrape_result.summary,
        event_page_content=scrape_result.structured_content,
        user_provided_urls=normalized_urls,
        location_hint=location_hint,
        extra_context=extra_context,
        ticketing_url=ticketing_url,
    )

    # Venue extraction (no external resolution)
    venue_resolver = VenueResolver(None)
    venue_entity = venue_resolver.find_venue_entity(
        vision_result.get("entities", []),
        location_hint=location_hint,
        poster_text=vision_result.get("poster_text", ""),
    )
    if not venue_entity:
        venue_entity = venue_resolver.extract_venue_from_fallbacks(
            poster_text=vision_result.get("poster_text", ""),
            user_urls=normalized_urls,
            website_url=None,
            location_hint=location_hint,
        )

    venue_data = None
    if location_hint or venue_place_id:
        venue_data = {
            "address": location_hint or "",
            "place_id": venue_place_id or "",
            "google_maps_uri": build_google_maps_url(None, location_hint, venue_place_id) or "",
            "provider": "google_places_autocomplete",
        }

    # Stage 3: enrichment
    entity_validator = EntityValidator()
    registry = build_provider_registry(entity_validator, enrichment_providers)
    ranker = EntityRanker(entity_validator)
    search_context = vision_result.get("vision_context", {}).get("search_context", "")
    events = vision_result.get("events", [])
    performers = events[0].get("performers", []) if events else []
    event_title = events[0].get("title", "") if events else ""
    top_entities = ranker.get_top_entities(
        vision_result.get("entities", []),
        max_count=(budgets or {}).get("max_entities_to_enrich"),
        event_title=event_title,
        performers=performers if isinstance(performers, list) else [],
    )

    enriched_entities: list[dict[str, Any]] = []
    cache_hits = 0
    cache_misses = 0
    if registry and top_entities:
        cache = InMemoryEntityCache()
        runner = EntityEnrichmentRunner(
            entity_cache=cache,
            entity_validator=entity_validator,
            provider_registry=registry,
        )
        enriched_entities, cache_hits, cache_misses = await runner.enrich_entities(
            top_entities,
            region=_extract_region(location_hint),
            location_hint=location_hint,
            user_provided_urls=normalized_urls,
            poster_id=None,
            run_id=run_id,
            stage="agentic_prepare",
            search_context=search_context,
        )

    context_doc_stage3 = context_doc_stage2
    if enriched_entities:
        context_doc_stage3 = await update_context_doc_with_enrichment_async(
            context_doc_stage2,
            enriched_entities,
        )

    # Stage 4: compile + verify
    prompt_loader = PromptLoader()
    output_cleaner = OutputCleaner()
    system_prompt = prompt_loader.load()
    headliner_spotify_url = None
    if context_doc_stage3:
        match = HEADLINER_SECTION_PATTERN.search(context_doc_stage3)
        if match:
            section = match.group(1)
            url_match = SPOTIFY_URL_PATTERN.search(section or "")
            if url_match:
                headliner_spotify_url = url_match.group(1).strip()

    cleaned_script = ""
    sanitized_script = ""
    search_blob: dict[str, Any] | None = None
    valid = False
    errors: list[str] = []
    verifier_result: VerifierResult | None = None
    verifier_attempts = 0
    verifier_guidance: str | None = None
    evidence_sources = _build_evidence_bundle(scrape_result)

    try:
        for attempt in range(MAX_VERIFIER_ATTEMPTS):
            verifier_attempts = attempt + 1
            full_prompt = _build_compiler_prompt(
                system_prompt=system_prompt,
                context_doc=context_doc_stage3,
                verifier_guidance=verifier_guidance,
            )
            raw_script = await pi_text_client.generate_text_async(
                query=full_prompt,
                max_tokens=config.compiler_max_tokens,
                temperature=COMPILER_TEMPERATURE,
                poster_id=None,
                run_id=run_id,
                stage="compile",
            )
            cleaned_script = output_cleaner.clean(raw_script)
            if not cleaned_script or not cleaned_script.strip():
                return PrepareResult(
                    status="failed",
                    prepared_bundle=None,
                    prepared_bundle_summary=None,
                    staged_media_path=staged_media_path,
                    duplicate_of=None,
                    warnings=warnings,
                    error_message="LLM returned empty response",
                )
            cleaned_script = _apply_spotify_dedupe(cleaned_script, headliner_spotify_url)

            validation_task = asyncio.to_thread(
                validate_pulse_script,
                cleaned_script,
                region=_extract_region(location_hint),
            )
            verifier_task = asyncio.create_task(
                verify_pulse_script(
                    compiled_script=cleaned_script,
                    vision_entities=vision_result.get("entities", []),
                    enriched_entities=enriched_entities,
                    evidence_sources=evidence_sources,
                    location_hint=location_hint,
                    ticketing_url=ticketing_url,
                    schema_version=PREPARED_BUNDLE_SCHEMA_VERSION,
                    run_id=run_id,
                    client=pi_text_client,
                )
            )

            valid, errors, sanitized_script, search_blob = await validation_task
            verifier_result = await verifier_task
            if verifier_result.approved:
                break
            if attempt + 1 >= MAX_VERIFIER_ATTEMPTS:
                break
            verifier_guidance = build_verifier_guidance(verifier_result)
    except Exception as exc:
        increment_metric("compile_failed")
        return PrepareResult(
            status="failed",
            prepared_bundle=None,
            prepared_bundle_summary=None,
            staged_media_path=staged_media_path,
            duplicate_of=None,
            warnings=warnings,
            error_message=str(exc),
        )

    if verifier_result is None:
        verifier_result = VerifierResult(approved=True, issues=[], notes=[])
    required_missing = _extract_required_fields(
        search_blob if isinstance(search_blob, dict) else None
    )

    prepared_bundle = {
        "schema_version": PREPARED_BUNDLE_SCHEMA_VERSION,
        "run_id": run_id,
        "created_at": _now_iso(),
        "inputs": {
            "media": {
                "sha256": hashlib.sha256(primary_media.content).hexdigest(),
                "content_type": primary_media.content_type,
                "draft_storage_path": staged_media_path,
                "width": staged_primary.width if staged_primary else None,
                "height": staged_primary.height if staged_primary else None,
            },
            "user_provided_urls": normalized_urls,
            "ticketing_url": ticketing_url,
            "location_hint": location_hint,
            "venue_place_id": venue_place_id,
            "extra_context": extra_context,
            "pre_input_outputs": pre_input_outputs,
            "metadata": metadata,
        },
        "budgets": budgets or {},
        "artifacts": {
            "embedding": {
                "embedding_model": settings.model_name or settings.default_embedding_model,
                "vector": model_result.embedding.tolist(),
                "text_hash": text_hash,
                "similarity_matches": model_result.similar_posters,
                "dedupe_decision": _build_duplicate_info(
                    duplicate_match, reason="similarity_match"
                ),
            },
            "scrape": {
                "mode_used": scraper_mode,
                "urls_scraped": scrape_result.urls,
                "summary_text": scrape_result.summary,
                "structured_content": scrape_result.structured_content,
            },
            "vision": {
                "vision_model": pi_settings.pi_model,
                "vision_result": vision_result,
                "moderation": {
                    "is_safe": moderation.is_safe,
                    "rejection_reason": moderation.rejection_reason,
                    "rejection_details": moderation.rejection_details,
                },
                "processing_time": vision_processing_time,
            },
            "context_document": {
                "stage2_context_doc": context_doc_stage2,
                "stage3_context_doc": context_doc_stage3,
            },
            "deep_enrichment": {
                "ranked_entities": top_entities,
                "enriched_entities": enriched_entities,
                "cache_stats": {"hits": cache_hits, "misses": cache_misses},
                "providers": _provider_names(registry),
            },
            "compile": {
                "compiled_pulse_script": cleaned_script,
                "sanitized_pulse_script": sanitized_script,
                "search_blob": search_blob,
                "validation": {"valid": valid, "errors": errors},
            },
            "verifier": {
                "approved": verifier_result.approved,
                "issues": [issue.to_dict() for issue in verifier_result.issues],
                "notes": verifier_result.notes,
                "attempts": verifier_attempts,
            },
        },
        "evidence": {"sources": evidence_sources},
        "checks": {
            "schema_valid": True,
            "pulse_valid": valid,
            "required_fields_missing": required_missing,
            "hallucinated_urls": [],
            "duplicate_candidate": _build_duplicate_info(
                duplicate_match, reason="similarity_match"
            ),
            "budget_exceeded": False,
            "verifier_passed": verifier_result.approved,
            "verifier_issues": [issue.to_dict() for issue in verifier_result.issues],
        },
        "apply_payload": {
            "ingestion_metadata": {
                "user_provided_urls": normalized_urls,
                "location_hint": location_hint,
                "venue_place_id": venue_place_id,
                "extra_context": extra_context,
                "ticketing_url": ticketing_url,
                "uploaded_by": None,
            },
            "embedding_vector": model_result.embedding.tolist(),
            "embedding_model": settings.model_name or settings.default_embedding_model,
            "text_hash": text_hash,
            "similarity_matches": model_result.similar_posters,
            "vision_model": pi_settings.pi_model,
            "vision_result": vision_result,
            "context_document_stage2": context_doc_stage2,
            "context_document_final": context_doc_stage3,
            "venue_entity": venue_entity,
            "venue_data": venue_data,
            "enriched_entities": enriched_entities,
            "compiled_pulse_script": sanitized_script,
            "search_blob": search_blob,
            "media_items": [item.__dict__ for item in staged_items],
            "primary_media_type": primary_media.media_type,
            "primary_sort_order": primary_media.sort_order,
            "processing_time_seconds": float(vision_processing_time or 0.0),
            "region": _extract_region(location_hint),
        },
    }

    summary = {
        "title": search_blob.get("title") if isinstance(search_blob, dict) else None,
        "date": search_blob.get("date") if isinstance(search_blob, dict) else None,
        "venue_name": search_blob.get("venue_name") if isinstance(search_blob, dict) else None,
        "required_fields_missing": required_missing,
    }

    return PrepareResult(
        status="compiled",
        prepared_bundle=prepared_bundle,
        prepared_bundle_summary=summary,
        staged_media_path=staged_media_path,
        duplicate_of=None,
        warnings=warnings,
    )


async def apply_prepared_bundle(
    *,
    prepared_bundle: dict[str, Any],
    run_id: str | None,
    user_email: str,
    publish: bool,
    force_create: bool,
    final_pulse_script: str | None,
    final_overrides: dict[str, Any] | None,
    db_pool: asyncpg.Pool,
) -> ApplyResult:
    errors: list[str] = []
    if prepared_bundle.get("schema_version") != PREPARED_BUNDLE_SCHEMA_VERSION:
        return ApplyResult(
            status="failed",
            poster_id=None,
            event_url=None,
            errors=["Unsupported prepared bundle schema version"],
        )

    bundle_run_id = prepared_bundle.get("run_id")
    if run_id is not None:
        if not isinstance(bundle_run_id, str):
            return ApplyResult(
                status="failed",
                poster_id=None,
                event_url=None,
                errors=["prepared_bundle.run_id missing or invalid"],
            )
        if bundle_run_id != run_id:
            return ApplyResult(
                status="failed",
                poster_id=None,
                event_url=None,
                errors=["prepared_bundle.run_id does not match request run_id"],
            )

    payload = prepared_bundle.get("apply_payload") or {}
    if not isinstance(payload, dict):
        return ApplyResult(
            status="failed",
            poster_id=None,
            event_url=None,
            errors=["Invalid apply_payload"],
        )

    # Upload quota is enforced at the API layer for non-admin users.
    # See: apps/agent/api/routes.py:_enforce_agentic_upload_quota

    if final_overrides and final_pulse_script is None:
        return ApplyResult(
            status="failed",
            poster_id=None,
            event_url=None,
            errors=["final_overrides require final_pulse_script to keep output consistent"],
        )

    script = final_pulse_script or payload.get("compiled_pulse_script") or ""
    valid, validation_errors, sanitized_script, search_blob = validate_pulse_script(
        script,
        region=payload.get("region"),
    )
    if not valid:
        errors.extend(validation_errors)
        return ApplyResult(
            status="failed",
            poster_id=None,
            event_url=None,
            errors=errors,
        )

    if not isinstance(search_blob, dict):
        return ApplyResult(
            status="failed",
            poster_id=None,
            event_url=None,
            errors=["search_blob extraction failed"],
        )

    if final_overrides:
        search_blob = _apply_overrides(search_blob, final_overrides)

    missing_fields = _extract_required_fields(search_blob)
    if missing_fields:
        return ApplyResult(
            status="failed",
            poster_id=None,
            event_url=None,
            errors=[f"Missing required fields: {', '.join(missing_fields)}"],
        )

    embedding_vector = payload.get("embedding_vector")
    if not isinstance(embedding_vector, list):
        artifact_embedding = None
        artifacts = prepared_bundle.get("artifacts") if isinstance(prepared_bundle, dict) else None
        if isinstance(artifacts, dict):
            embedding_artifact = artifacts.get("embedding")
            if isinstance(embedding_artifact, dict):
                artifact_embedding = embedding_artifact.get("vector")
        if isinstance(artifact_embedding, list):
            embedding_vector = artifact_embedding
        else:
            artifact_run_id = bundle_run_id if isinstance(bundle_run_id, str) else run_id
            embedding_payload = _load_embedding_payload(artifact_run_id)
            if embedding_payload:
                artifact_embedding = embedding_payload.get("embedding_vector")
                if isinstance(artifact_embedding, list):
                    embedding_vector = artifact_embedding
                    if not payload.get("embedding_model"):
                        payload["embedding_model"] = embedding_payload.get("embedding_model")
                    if not payload.get("text_hash"):
                        payload["text_hash"] = embedding_payload.get("text_hash")
                    if not payload.get("similarity_matches"):
                        payload["similarity_matches"] = embedding_payload.get("similarity_matches")
    if not isinstance(embedding_vector, list):
        return ApplyResult(
            status="failed",
            poster_id=None,
            event_url=None,
            errors=["Missing embedding_vector in apply_payload"],
        )
    if len(embedding_vector) != settings.embedding_dim:
        return ApplyResult(
            status="failed",
            poster_id=None,
            event_url=None,
            errors=["embedding_vector length does not match embedding_dim"],
        )
    try:
        embedding = np.array(embedding_vector, dtype=np.float32)
    except (TypeError, ValueError) as exc:
        return ApplyResult(
            status="failed",
            poster_id=None,
            event_url=None,
            errors=[f"Invalid embedding_vector: {exc}"],
        )

    computed_hash = hashlib.md5(embedding.tobytes(), usedforsecurity=False).hexdigest()
    payload_text_hash = payload.get("text_hash")
    if payload_text_hash and payload_text_hash != computed_hash:
        return ApplyResult(
            status="failed",
            poster_id=None,
            event_url=None,
            errors=["text_hash does not match embedding_vector"],
        )

    # Dedupe checks (text_hash + similarity matches) only when publishing
    text_hash = computed_hash
    if publish:
        if text_hash:
            async with db_pool.acquire() as conn:
                existing = await conn.fetchrow(
                    """
                    SELECT poster_id, status
                    FROM posters
                    WHERE text_hash = $1
                      AND published = TRUE
                    LIMIT 1
                    """,
                    text_hash,
                )
            if existing and not force_create:
                poster_id = str(existing["poster_id"])
                event_url = f"{settings.site_url.rstrip('/')}/event/{poster_id}/"
                return ApplyResult(
                    status="duplicate_existing",
                    poster_id=None,
                    event_url=event_url,
                    existing_poster_id=poster_id,
                )

        similar_posters = payload.get("similarity_matches") or prepared_bundle.get(
            "artifacts", {}
        ).get("embedding", {}).get("similarity_matches")
        duplicate_checker = DuplicateChecker()
        duplicate_match = None
        if isinstance(similar_posters, list):
            duplicate_match = duplicate_checker.find_best_match(
                similar_posters,
                min_similarity=float(settings.sscd_threshold),
            )
        if duplicate_match and not force_create:
            event_url = f"{settings.site_url.rstrip('/')}/event/{duplicate_match.poster_id}/"
            return ApplyResult(
                status="duplicate_existing",
                poster_id=None,
                event_url=event_url,
                existing_poster_id=duplicate_match.poster_id,
            )

    try:
        media_items, primary_item = _validate_media_items(payload.get("media_items"))
    except ValueError as exc:
        return ApplyResult(
            status="failed",
            poster_id=None,
            event_url=None,
            errors=[str(exc)],
        )

    storage_backend = get_storage_backend()
    storage_writer = StorageWriter(storage_backend)
    poster_repo = PosterRepository(db_pool, storage_backend)
    poster_media_repo = PosterMediaRepository(db_pool)
    status_updater = StatusUpdater(db_pool)
    stored_paths: list[str] = []

    try:
        primary_source_path, primary_suffix = _resolve_primary_image_source(primary_item)
    except ValueError as exc:
        return ApplyResult(
            status="failed",
            poster_id=None,
            event_url=None,
            errors=[str(exc)],
        )

    downloaded_primary = await _download_to_temp(primary_source_path, suffix=primary_suffix)
    try:
        async with aiofiles.open(downloaded_primary, "rb") as handle:
            primary_bytes = await handle.read()
        content_hash = hashlib.sha256(primary_bytes).hexdigest()
        poster_url = await storage_writer.store(downloaded_primary, content_hash)
    finally:
        if downloaded_primary != primary_source_path:
            await _remove_temp_file(downloaded_primary)

    stored_paths.append(poster_url)

    ingestion_metadata_payload = payload.get("ingestion_metadata") or {}
    ingestion_metadata = IngestionMetadata(
        user_provided_urls=ingestion_metadata_payload.get("user_provided_urls"),
        location_hint=ingestion_metadata_payload.get("location_hint"),
        venue_place_id=ingestion_metadata_payload.get("venue_place_id"),
        extra_context=ingestion_metadata_payload.get("extra_context"),
        ticketing_url=ingestion_metadata_payload.get("ticketing_url"),
        uploaded_by=user_email,
    )

    processing_time = float(payload.get("processing_time_seconds") or 0.0)

    raw_vision_result = payload.get("vision_result")
    vision_result = raw_vision_result if isinstance(raw_vision_result, dict) else {}
    canonical_events = _canonical_events_for_apply(
        vision_result=vision_result,
        search_blob=search_blob,
    )
    context_doc_stage2 = payload.get("context_document_stage2") or ""
    venue_entity = payload.get("venue_entity")
    venue_data = payload.get("venue_data")
    pi_settings = get_agentic_settings()
    vision_model = payload.get("vision_model") or pi_settings.pi_model
    event_type = _event_type_for_apply(
        search_blob=search_blob,
        vision_result=vision_result,
    )

    poster_id: str | None = None
    try:
        async with db_pool.acquire() as conn, conn.transaction():
            insert_result = await poster_repo.insert_poster(
                stored_path=poster_url,
                embedding=embedding,
                qr_url=None,
                metadata=ingestion_metadata,
                processing_time=processing_time,
                vision_model=vision_model,
                embedding_model=payload.get("embedding_model"),
                published=publish,
                conn=conn,
            )

            if insert_result.should_skip_enrichment:
                event_url = f"{settings.site_url.rstrip('/')}/event/{insert_result.poster_id}/"
                if publish:
                    raise _ApplyAbortError(
                        ApplyResult(
                            status="duplicate_existing",
                            poster_id=None,
                            event_url=event_url,
                            existing_poster_id=insert_result.poster_id,
                        )
                    )
                raise _ApplyAbortError(
                    ApplyResult(
                        status="applied",
                        poster_id=insert_result.poster_id,
                        event_url=event_url,
                        applied_at=_now_iso(),
                    )
                )

            poster_id = insert_result.poster_id

            media_inserts: list[PosterMediaInsert] = []

            if primary_item.get("media_type") == "video":
                try:
                    video_source = _validated_staged_media_path(
                        primary_item.get("storage_path"),
                        field_name="primary video storage_path",
                    )
                except ValueError as exc:
                    raise _ApplyAbortError(
                        ApplyResult(
                            status="failed",
                            poster_id=None,
                            event_url=None,
                            errors=[str(exc)],
                        )
                    ) from exc
                downloaded_video = await _download_to_temp(video_source, suffix=".mp4")
                try:
                    video_key = _build_media_storage_key(poster_id, ".mp4")
                    video_url = await asyncio.to_thread(
                        storage_backend.store_file, downloaded_video, video_key
                    )
                    stored_paths.append(video_url)
                finally:
                    if downloaded_video != video_source:
                        await _remove_temp_file(downloaded_video)
                media_inserts.append(
                    PosterMediaInsert(
                        poster_id=poster_id,
                        media_type="video",
                        storage_path=video_url,
                        preview_path=poster_url,
                        sort_order=primary_item.get("sort_order") or 0,
                        is_primary=True,
                        width=primary_item.get("width"),
                        height=primary_item.get("height"),
                        duration_seconds=primary_item.get("duration_seconds"),
                    )
                )
            else:
                media_inserts.append(
                    PosterMediaInsert(
                        poster_id=poster_id,
                        media_type="image",
                        storage_path=poster_url,
                        preview_path=None,
                        sort_order=primary_item.get("sort_order") or 0,
                        is_primary=True,
                        width=primary_item.get("width"),
                        height=primary_item.get("height"),
                        duration_seconds=None,
                    )
                )

            for item in media_items:
                if not isinstance(item, dict) or item.get("is_primary"):
                    continue
                media_type = item.get("media_type")
                storage_path = item.get("storage_path")
                preview_path = item.get("preview_path")
                sort_order = item.get("sort_order") or 0
                if media_type == "video" and storage_path:
                    try:
                        storage_path = _validated_staged_media_path(
                            storage_path,
                            field_name="video storage_path",
                        )
                        preview_path = (
                            _validated_staged_media_path(
                                preview_path,
                                field_name="video preview_path",
                            )
                            if preview_path
                            else None
                        )
                    except ValueError as exc:
                        raise _ApplyAbortError(
                            ApplyResult(
                                status="failed",
                                poster_id=None,
                                event_url=None,
                                errors=[str(exc)],
                            )
                        ) from exc
                    downloaded_video = await _download_to_temp(storage_path, suffix=".mp4")
                    downloaded_preview = None
                    try:
                        video_key = _build_media_storage_key(poster_id, ".mp4")
                        video_url = await asyncio.to_thread(
                            storage_backend.store_file, downloaded_video, video_key
                        )
                        stored_paths.append(video_url)
                        if preview_path:
                            downloaded_preview = await _download_to_temp(
                                preview_path, suffix=".jpg"
                            )
                            preview_key = _build_media_storage_key(poster_id, ".jpg")
                            preview_url = await asyncio.to_thread(
                                storage_backend.store_file, downloaded_preview, preview_key
                            )
                            stored_paths.append(preview_url)
                        else:
                            preview_url = None
                    finally:
                        if downloaded_video != storage_path:
                            await _remove_temp_file(downloaded_video)
                        if downloaded_preview and downloaded_preview != preview_path:
                            await _remove_temp_file(downloaded_preview)
                    media_inserts.append(
                        PosterMediaInsert(
                            poster_id=poster_id,
                            media_type="video",
                            storage_path=video_url,
                            preview_path=preview_url,
                            sort_order=sort_order,
                            is_primary=False,
                            width=item.get("width"),
                            height=item.get("height"),
                            duration_seconds=item.get("duration_seconds"),
                        )
                    )
                elif media_type == "image" and storage_path:
                    try:
                        storage_path = _validated_staged_media_path(
                            storage_path,
                            field_name="image storage_path",
                        )
                    except ValueError as exc:
                        raise _ApplyAbortError(
                            ApplyResult(
                                status="failed",
                                poster_id=None,
                                event_url=None,
                                errors=[str(exc)],
                            )
                        ) from exc
                    image_suffix = item.get("suffix") or Path(storage_path).suffix or ".jpg"
                    downloaded_image = await _download_to_temp(storage_path, suffix=image_suffix)
                    try:
                        image_key = _build_media_storage_key(poster_id, image_suffix)
                        image_url = await asyncio.to_thread(
                            storage_backend.store_file, downloaded_image, image_key
                        )
                        stored_paths.append(image_url)
                    finally:
                        if downloaded_image != storage_path:
                            await _remove_temp_file(downloaded_image)
                    media_inserts.append(
                        PosterMediaInsert(
                            poster_id=poster_id,
                            media_type="image",
                            storage_path=image_url,
                            preview_path=None,
                            sort_order=sort_order,
                            is_primary=False,
                            width=item.get("width"),
                            height=item.get("height"),
                            duration_seconds=None,
                        )
                    )

            if media_inserts:
                await poster_media_repo.insert_media(media_inserts, conn=conn)

            event_repo = EventRepository(db_pool)
            vision_storage = VisionResultStorage(db_pool)
            venue_resolver = VenueResolver(db_pool)
            await event_repo.store_events(poster_id, canonical_events, conn=conn)
            if venue_entity:
                await venue_resolver.store_venue_entity(
                    poster_id,
                    venue_entity,
                    venue_data,
                    location_hint=ingestion_metadata.location_hint,
                    conn=conn,
                )
            storage_input = VisionStorageInput(
                poster_id=poster_id,
                vision_model=vision_model,
                vision_result=vision_result,
                context_doc=context_doc_stage2,
                processing_time=processing_time,
                is_safe=True,
            )
            await vision_storage.store(storage_input, conn=conn)

            await status_updater.update_poster_status_with_conn(
                conn,
                poster_id,
                "pending_enrichment",
            )

            enriched_entities = payload.get("enriched_entities") or []
            if isinstance(enriched_entities, list) and enriched_entities:
                entity_store = EnrichedEntityStore(db_pool)
                await entity_store.store_entities(poster_id, enriched_entities, conn=conn)

                context_doc_final = payload.get("context_document_final") or context_doc_stage2
                if context_doc_final:
                    await _update_context_document(
                        db_pool,
                        poster_id=poster_id,
                        context_document=context_doc_final,
                        conn=conn,
                    )

            await status_updater.update_poster_status_with_conn(conn, poster_id, "enriched")

            compiler_repo = CompilerRepository(db_pool)
            await compiler_repo.store_compilation_result(
                poster_id,
                sanitized_script or "",
                search_blob,
                status="compiled",
                conn=conn,
            )
    except _ApplyAbortError as exc:
        await _cleanup_storage_paths(storage_backend, stored_paths)
        return exc.result
    except Exception as exc:
        await _cleanup_storage_paths(storage_backend, stored_paths)
        return ApplyResult(
            status="failed",
            poster_id=None,
            event_url=None,
            errors=[str(exc)],
        )

    if event_type:
        try:
            vision_storage = VisionResultStorage(db_pool)
            await vision_storage.register_event_type(event_type)
        except Exception as exc:
            logger.warning("Failed to register event type: %s", exc)

    event_url = f"{settings.site_url.rstrip('/')}/event/{poster_id}/"
    return ApplyResult(
        status="applied",
        poster_id=poster_id,
        event_url=event_url,
        applied_at=_now_iso(),
    )


def _build_media_storage_key(poster_id: str, suffix: str) -> str:
    raw_key = f"{settings.poster_media_prefix}/{poster_id}/{uuid4().hex}{suffix}"
    return validate_destination_key(raw_key)


def _resolve_primary_image_source(primary_item: dict[str, Any]) -> tuple[str, str]:
    media_type = primary_item.get("media_type")
    if media_type == "video":
        source = primary_item.get("preview_path")
        if not source:
            raise ValueError("Primary video preview_path missing")
        source = _validated_staged_media_path(source, field_name="primary video preview_path")
        suffix = Path(source).suffix or ".jpg"
        return source, suffix

    source = primary_item.get("storage_path") or primary_item.get("preview_path")
    if not source:
        raise ValueError("Primary media path missing")
    source = _validated_staged_media_path(source, field_name="primary media path")
    suffix = primary_item.get("suffix") or Path(source).suffix or ".jpg"
    return source, suffix


__all__ = [
    "ApplyResult",
    "IncomingMedia",
    "PrepareResult",
    "prepare_bundle",
    "apply_prepared_bundle",
]
