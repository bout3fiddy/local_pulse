"""Tool handlers for Local Pulse MCP."""

import json
import logging
from dataclasses import dataclass
from datetime import datetime
from functools import lru_cache
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from typing import Any, Literal, TypedDict
from urllib.parse import urlparse
from uuid import UUID, uuid4

import asyncpg
from fastapi import UploadFile

from local_pulse.mcp.protocol.errors import MCPError
from local_pulse.mcp.services._handler_helpers import (
    _normalize_json_field,
    _require_pool,
)
from local_pulse.mcp.services.url_builder import build_draft_editor_url
from local_pulse.mcp.tools.schemas import (
    RESEARCH_PAYLOAD_SCHEMA_VERSION,
    PromptReceiptArgs,
    ResearchPayloadArgs,
    VisionMediaProvenanceArgs,
)
from local_pulse.shared.constants import (
    DRAFT_STATUS_READY,
    MAX_VENUE_NAME_LENGTH,
    POSTER_STATUS_COMPILED,
    POSTER_STATUS_ENRICHED,
    POSTER_STATUS_REJECTED,
)
from local_pulse.shared.http_client import async_http_client
from local_pulse.shared.path_utils import normalize_storage_key
from local_pulse.shared.r2_client import create_signed_storage_url
from local_pulse.shared.settings import settings
from local_pulse.shared.url_validator import URLValidationError, validate_url_safe

logger = logging.getLogger(__name__)

INGEST_RUN_RETURN_COLUMNS = """
    id, draft_id, owner_email, status, poster_id, event_url, error_message, blockers,
    idempotency_key, created_at, updated_at
"""
MCP_INGEST_RUNS_MIGRATION_ID = "20260219183000_add_mcp_ingest_runs.sql"
HTTP_STATUS_BAD_REQUEST = 400
INGEST_DIRECTIVES_VERSION = "2026-02-19.1"
INGEST_DIRECTIVES_UPDATED_AT = "2026-02-19T00:00:00Z"
INGEST_DIRECTIVES_FIRST_CALL = "lp.ingest.get_directives"
RUN_STATUS_QUEUED = "queued"
RUN_STATUS_PROCESSING = "processing"
RUN_STATUS_COMPILED = "compiled"
RUN_STATUS_FAILED = "failed"
RUN_STATUS_DUPLICATE = "duplicate"
RUN_STATUS_REJECTED = "rejected"
TERMINAL_RUN_STATUSES = {
    RUN_STATUS_COMPILED,
    RUN_STATUS_FAILED,
    RUN_STATUS_DUPLICATE,
    RUN_STATUS_REJECTED,
}
PUBLISHABLE_POSTER_STATUSES = {POSTER_STATUS_ENRICHED, POSTER_STATUS_COMPILED}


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


class IngestRunUpdateFields(TypedDict, total=False):
    status: str
    poster_id: str
    event_url: str
    error_message: str
    blockers: list[str]


def _ingest_schema_missing_error() -> MCPError:
    return MCPError(
        code=-32603,
        message=(
            "MCP ingest persistence is not initialized (missing table mcp_ingest_runs). "
            f"Server operator must apply migration {MCP_INGEST_RUNS_MIGRATION_ID}."
        ),
        http_status=500,
    )


def _ingest_schema_drift_error() -> MCPError:
    return MCPError(
        code=-32603,
        message=(
            "MCP ingest persistence schema mismatch detected (legacy mcp_ingest_runs shape). "
            f"Server operator must apply migration {MCP_INGEST_RUNS_MIGRATION_ID}."
        ),
        http_status=500,
    )


def _map_ingest_schema_error(exc: Exception) -> MCPError | None:
    if isinstance(exc, asyncpg.UndefinedTableError):
        return _ingest_schema_missing_error()
    if isinstance(exc, asyncpg.UndefinedColumnError):
        return _ingest_schema_drift_error()
    if isinstance(exc, asyncpg.NotNullViolationError):
        message = str(exc).lower()
        if "user_id" in message:
            return MCPError(
                code=-32603,
                message=(
                    "MCP ingest persistence schema mismatch: mcp_ingest_runs.user_id is NOT NULL. "
                    f"Server operator must apply migration {MCP_INGEST_RUNS_MIGRATION_ID}."
                ),
                http_status=500,
            )
        return _ingest_schema_drift_error()
    return None


def _raise_mapped_ingest_schema_error(exc: Exception) -> None:
    mapped = _map_ingest_schema_error(exc)
    if mapped is not None:
        raise mapped from exc


def _serialize_ingest_run_row(row: dict[str, Any]) -> dict[str, Any]:
    payload = dict(row)
    payload["run_id"] = str(payload.pop("id"))
    payload["draft_id"] = str(payload.get("draft_id")) if payload.get("draft_id") else None
    payload["poster_id"] = str(payload.get("poster_id")) if payload.get("poster_id") else None
    blockers = _normalize_json_field(payload.get("blockers"))
    payload["blockers"] = blockers if isinstance(blockers, list) else []
    payload["terminal"] = payload.get("status") in TERMINAL_RUN_STATUSES
    if payload.get("created_at"):
        payload["created_at"] = payload["created_at"].isoformat()
    if payload.get("updated_at"):
        payload["updated_at"] = payload["updated_at"].isoformat()
    return payload


def _dedupe_strings(values: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        deduped.append(value)
    return deduped


def _coalesce_non_empty(*values: str | None) -> str | None:
    for value in values:
        if isinstance(value, str):
            stripped = value.strip()
            if stripped:
                return stripped
    return None


def _build_dedupe_venue_city_hint(
    *,
    stage0_venue_city: str | None,
    location_hint: str | None,
) -> str | None:
    """Build a venue city hint that remains valid for UploadRequest constraints."""
    venue_city = _coalesce_non_empty(stage0_venue_city, location_hint)
    if venue_city is None:
        return None
    if len(venue_city) <= MAX_VENUE_NAME_LENGTH:
        return venue_city

    logger.info(
        "Truncating dedupe venue_city hint to UploadRequest max length",
        extra={
            "original_length": len(venue_city),
            "max_length": MAX_VENUE_NAME_LENGTH,
        },
    )
    truncated = venue_city[:MAX_VENUE_NAME_LENGTH].rstrip()
    return truncated or None


def _primary_blocking_reason(blockers: list[str]) -> str | None:
    return blockers[0] if blockers else None


def _build_research_context(payload: ResearchPayloadArgs) -> str:
    snippets: list[str] = []
    for source in payload.sources:
        snippets.extend(source.evidence_snippets)
    joined_snippets = " | ".join(_dedupe_strings(snippets))
    return (
        "Research payload (caller-supplied): "
        f"event_page_url={payload.selection.event_page_url}; "
        f"location_hint={payload.selection.location_hint or ''}; "
        f"ticketing_url={payload.selection.ticketing_url or ''}; "
        f"evidence={joined_snippets[:1200]}"
    )


def _extract_research_urls(payload: ResearchPayloadArgs) -> list[str]:
    urls = [source.url for source in payload.sources]
    urls.append(payload.selection.event_page_url)
    if payload.selection.ticketing_url:
        urls.append(payload.selection.ticketing_url)
    if payload.ingestion_metadata.ticketing_url:
        urls.append(payload.ingestion_metadata.ticketing_url)
    urls.extend(payload.ingestion_metadata.user_provided_urls)
    return _dedupe_strings(urls)


def _build_research_blockers(payload: ResearchPayloadArgs) -> list[str]:
    blockers: list[str] = []
    if not payload.sources:
        blockers.append("invalid_research_payload")
    if not any(source.source_type == "event" for source in payload.sources):
        blockers.append("missing_event_source")
    try:
        validate_url_safe(payload.selection.event_page_url)
    except URLValidationError:
        blockers.append("unsafe_source_url")
    for source in payload.sources:
        try:
            validate_url_safe(source.url)
        except URLValidationError:
            blockers.append("unsafe_source_url")
            break
    return _dedupe_strings(blockers)


def _recommended_ingest_sequence() -> list[str]:
    return [
        "lp.ingest.get_directives",
        "lp.drafts.create_from_input",
        "lp.media.create_upload_session",
        "lp.media.commit_upload",
        "lp.drafts.attach_media",
        "lp.ingest.validate_vision_result",
        "lp.ingest.validate_apply_request",
        "lp.ingest.apply_draft",
        "lp.drafts.get",
    ]


def _ingest_done_criteria() -> list[str]:
    return [
        "run_status == compiled",
        "poster_id is present",
        "ready_for_review == true",
        "blockers is empty",
    ]


def _prompt_hash(value: str) -> str:
    return sha256(value.encode("utf-8")).hexdigest()


def _normalize_prompt_receipts(
    prompt_receipts: list[PromptReceiptArgs] | None,
) -> dict[str, str]:
    if not prompt_receipts:
        return {}
    normalized: dict[str, str] = {}
    for receipt in prompt_receipts:
        normalized[receipt.prompt_key] = receipt.prompt_hash.strip().lower()
    return normalized


def _expected_prompt_hashes() -> dict[str, str]:
    prompt_bundle = _cached_ingest_directives_payload().get("prompt_bundle")
    if not isinstance(prompt_bundle, dict):
        return {}
    expected: dict[str, str] = {}
    for key in ("system",):
        payload = prompt_bundle.get(key)
        if not isinstance(payload, dict):
            continue
        prompt_hash = payload.get("hash")
        if isinstance(prompt_hash, str) and prompt_hash.strip():
            expected[key] = prompt_hash.strip().lower()
    return expected


def _prompt_receipts_expected_from_bundle(prompt_bundle: dict[str, Any]) -> list[dict[str, str]]:
    expected: list[dict[str, str]] = []
    for key in ("system",):
        payload = prompt_bundle.get(key)
        if not isinstance(payload, dict):
            continue
        prompt_hash = payload.get("hash")
        if not isinstance(prompt_hash, str) or not prompt_hash.strip():
            continue
        expected.append(
            {
                "prompt_key": key,
                "prompt_hash": prompt_hash.strip().lower(),
            }
        )
    return expected


def _build_apply_request_template(prompt_bundle: dict[str, Any]) -> dict[str, Any]:
    prompt_receipts_expected = _prompt_receipts_expected_from_bundle(prompt_bundle)
    return {
        "draft_id": "00000000-0000-0000-0000-000000000123",
        "directives_version": INGEST_DIRECTIVES_VERSION,
        "idempotency_key": "event-slug-20260404-v1",
        "stage0_payload": {
            "research_payload": {
                "schema_version": RESEARCH_PAYLOAD_SCHEMA_VERSION,
                "sources": [
                    {
                        "url": "https://example.com/event",
                        "source_type": "event",
                        "confidence": 0.99,
                        "evidence_snippets": ["Event title", "Date and time", "Venue address"],
                    }
                ],
                "selection": {
                    "event_page_url": "https://example.com/event",
                    "ticketing_url": None,
                    "location_hint": "Venue Name, City, Country",
                    "venue_place_id": None,
                    "extra_context": "Optional caller context",
                },
                "ingestion_metadata": {
                    "user_provided_urls": ["https://example.com/event"],
                    "ticketing_url": None,
                    "location_hint": "Venue Name, City, Country",
                    "venue_place_id": None,
                    "extra_context": "Optional caller context",
                    "metadata": {"source": "caller-agent"},
                },
            },
            "vision_result": {
                "poster_text": "Extracted poster text",
                "events": [
                    {
                        "title": "Event Title",
                        "datetime": "2026-04-04T14:00:00+02:00",
                        "location": "Venue Name, City",
                    }
                ],
            },
            "vision_media_provenance": [
                {
                    "source_url": "https://example.com/poster.jpg",
                    "source_domain": "example.com",
                    "retrieval_method": "direct_image_url",
                    "is_primary": True,
                }
            ],
            "vision_model": "caller-multimodal-model",
            "vision_processing_time": 0.0,
        },
        "prompt_receipts": prompt_receipts_expected,
        "force_create": False,
    }


def _build_apply_fix_suggestions(
    *,
    blockers: list[str],
) -> list[str]:
    suggestions: list[str] = []
    blocker_set = set(blockers)
    if "invalid_research_payload" in blocker_set:
        suggestions.append(
            "Set research_payload with schema_version=1.0, sources[], selection, and ingestion_metadata."
        )
    if "missing_event_source" in blocker_set:
        suggestions.append("Include at least one research source with source_type='event'.")
    if "unsafe_source_url" in blocker_set:
        suggestions.append("Use only safe absolute http(s) source URLs.")
    if "missing_vision_events" in blocker_set:
        suggestions.append("Provide at least one event in stage0_payload.vision_result.events.")
    if "invalid_vision_result_schema" in blocker_set:
        suggestions.append("Send vision_result as an object with an events array.")
    if "insufficient_vision_evidence" in blocker_set:
        suggestions.append(
            "Attach stage0_payload.vision_media_provenance entries with source_url or media_handle."
        )
    if "screenshot_media_disallowed" in blocker_set:
        suggestions.append(
            "Replace webpage screenshots with event poster/photo assets before apply."
        )
    if "vision_source_not_event_related" in blocker_set:
        suggestions.append("Use media URLs discovered from event/organizer/ticketing/venue pages.")
    if "missing_primary_media" in blocker_set:
        suggestions.append(
            "Attach primary draft media first via create_upload_session -> commit_upload -> drafts.attach_media."
        )
    if "invalid_media_items" in blocker_set:
        suggestions.append("Ensure draft media storage paths are valid and readable.")
    if "prepare_failed_invalid_media" in blocker_set:
        suggestions.append("Primary draft media could not be loaded. Re-attach media and retry.")
    if "prepare_failed_vision" in blocker_set:
        suggestions.append(
            "Stage 0 vision evidence is insufficient. Provide event-relevant poster media and retry."
        )
    if "prepare_rejected" in blocker_set:
        suggestions.append(
            "Prepare rejected stage0_payload quality. Use a clearer event-relevant poster asset."
        )
    if "prepare_duplicate" in blocker_set:
        suggestions.append("Potential duplicate event detected during prepare stage.")
    if "apply_duplicate_existing" in blocker_set:
        suggestions.append("This event already exists as a published poster.")
    if "apply_failed_compile" in blocker_set:
        suggestions.append(
            "Compilation failed. Improve Stage 0 evidence and poster parsing quality."
        )
    if "apply_failed_verifier" in blocker_set:
        suggestions.append("Verifier rejected compiled output. Increase Stage 0 evidence quality.")
    if "apply_failed_invalid_media" in blocker_set:
        suggestions.append(
            "Apply failed due to media validation. Re-upload valid image/video media."
        )
    return _dedupe_strings(suggestions)


@lru_cache(maxsize=1)
def _cached_ingest_directives_payload() -> dict[str, Any]:
    from local_pulse.mcp.prompts.system import build_system_prompt

    system_prompt = build_system_prompt()
    prompt_bundle = {
        "system": {
            "id": "system.base",
            "hash": _prompt_hash(system_prompt),
            "text": system_prompt,
        },
    }
    prompt_receipts_expected = _prompt_receipts_expected_from_bundle(prompt_bundle)
    apply_request_template = _build_apply_request_template(prompt_bundle)
    checksum_source = "\n\n".join(
        (
            INGEST_DIRECTIVES_VERSION,
            RESEARCH_PAYLOAD_SCHEMA_VERSION,
            system_prompt,
        )
    )
    checksum = sha256(checksum_source.encode("utf-8")).hexdigest()
    return {
        "directives_version": INGEST_DIRECTIVES_VERSION,
        "updated_at": INGEST_DIRECTIVES_UPDATED_AT,
        "checksum_sha256": checksum,
        "research_payload_schema_version": RESEARCH_PAYLOAD_SCHEMA_VERSION,
        "required_first_call": INGEST_DIRECTIVES_FIRST_CALL,
        "recommended_sequence": _recommended_ingest_sequence(),
        "done_criteria": _ingest_done_criteria(),
        "required_steps": [
            "collect_stage0_payload",
            "validate_apply_request",
            "apply_draft",
        ],
        "required_artifacts": [
            "stage0_payload.research_payload",
            "stage0_payload.vision_result.events",
            "stage0_payload.vision_media_provenance",
        ],
        "media_selection_rules": [
            "Explore event + adjacent organizer/ticketing/venue URLs before selecting media.",
            "Use event-relevant poster/photo assets from source URLs; do not use webpage screenshots.",
            "Every vision event must include media provenance (source_url or media_handle + retrieval_method).",
        ],
        "quality_gates": {
            "fatal_blockers": [
                "missing_vision_events",
                "screenshot_media_disallowed",
                "invalid_vision_result_schema",
                "insufficient_vision_evidence",
                "missing_event_source",
                "invalid_research_payload",
                "unsafe_source_url",
            ],
            "warnings": [
                "vision_source_not_event_related",
            ],
        },
        "guidance": {
            "use_web_research": True,
            "single_event_only": True,
            "prompt_receipts_optional": True,
            "quality_bar": [
                "use reliable event/ticketing/venue sources",
                "avoid hallucinated fields and unsafe URLs",
                "produce complete date/time/venue/price/ticketing coverage",
                "do not use webpage screenshots",
            ],
        },
        "prompt_bundle": prompt_bundle,
        "prompt_receipts_expected": prompt_receipts_expected,
        "apply_request_template": apply_request_template,
        "prompt_receipts_required": False,
    }


def _build_directives_blockers(
    directives_version: str | None,
    *,
    prompt_receipts: list[PromptReceiptArgs] | None = None,
    require_prompt_receipts: bool = True,
) -> list[str]:
    blockers: list[str] = []
    if directives_version is None:
        blockers.append("directives_not_loaded")
        return blockers
    if directives_version.strip() != INGEST_DIRECTIVES_VERSION:
        blockers.append("directives_not_loaded")
        return blockers

    if not require_prompt_receipts:
        return blockers

    expected_hashes = _expected_prompt_hashes()
    normalized_receipts = _normalize_prompt_receipts(prompt_receipts)
    if not normalized_receipts:
        blockers.append("missing_prompt_receipts")
        return blockers

    missing_receipts = [key for key in expected_hashes if key not in normalized_receipts]
    if missing_receipts:
        blockers.append("missing_prompt_receipts")
    mismatch = any(
        normalized_receipts.get(prompt_key) != expected_hash
        for prompt_key, expected_hash in expected_hashes.items()
        if prompt_key in normalized_receipts
    )
    if mismatch:
        blockers.append("directives_profile_mismatch")
    return _dedupe_strings(blockers)


def _build_directives_warnings(
    directives_version: str | None,
    *,
    prompt_receipts: list[PromptReceiptArgs] | None = None,
) -> list[str]:
    return _build_directives_blockers(
        directives_version,
        prompt_receipts=prompt_receipts,
        require_prompt_receipts=True,
    )


def _normalize_vision_provenance(
    media_provenance: list[VisionMediaProvenanceArgs],
) -> list[dict[str, Any]]:
    return [
        {
            "source_url": item.source_url,
            "source_domain": item.source_domain,
            "retrieval_method": item.retrieval_method,
            "media_handle": item.media_handle,
            "media_type": item.media_type,
            "is_primary": item.is_primary,
            "confidence": item.confidence,
            "notes": item.notes,
        }
        for item in media_provenance
    ]


def _validate_vision_result_contract(
    *,
    vision_result: dict[str, Any],
    media_provenance: list[VisionMediaProvenanceArgs],
    strict_mode: bool,
) -> dict[str, Any]:
    blockers: list[str] = []
    warnings: list[str] = []

    if not isinstance(vision_result, dict):
        blockers.append("invalid_vision_result_schema")
    events = vision_result.get("events") if isinstance(vision_result, dict) else None
    if not isinstance(events, list) or len(events) == 0:
        blockers.append("missing_vision_events")

    if not media_provenance:
        blockers.append("insufficient_vision_evidence")
    if any(item.retrieval_method == "webpage_screenshot" for item in media_provenance):
        blockers.append("screenshot_media_disallowed")

    event_related_methods = {
        "direct_image_url",
        "og_image",
        "json_ld_image",
        "linked_asset",
        "adjacent_url_discovery",
        "upload_session",
    }
    has_event_related_source = any(
        item.retrieval_method in event_related_methods for item in media_provenance
    )
    if not has_event_related_source:
        if strict_mode:
            blockers.append("vision_source_not_event_related")
        else:
            warnings.append("vision_source_not_event_related")

    normalized = dict(vision_result) if isinstance(vision_result, dict) else {}
    if not isinstance(normalized.get("events"), list):
        normalized["events"] = []

    accepted_media_sources = _normalize_vision_provenance(media_provenance)
    blocker_set = set(blockers)
    required_fixes: list[str] = []
    if "missing_vision_events" in blocker_set:
        required_fixes.append("Provide at least one parsed event in vision_result.events.")
    if "screenshot_media_disallowed" in blocker_set:
        required_fixes.append(
            "Replace webpage screenshots with event-relevant poster/photo assets."
        )
    if "insufficient_vision_evidence" in blocker_set:
        required_fixes.append("Attach media provenance entries with source_url or media_handle.")
    if "vision_source_not_event_related" in blocker_set:
        required_fixes.append(
            "Use event/organizer/ticketing/venue media URLs discovered by web research."
        )
    if "invalid_vision_result_schema" in blocker_set:
        required_fixes.append("Submit vision_result as an object with an events array.")

    return {
        "ok": len(blockers) == 0,
        "normalized_vision_result": normalized,
        "blockers": _dedupe_strings(blockers),
        "warnings": _dedupe_strings(warnings),
        "required_fixes": _dedupe_strings(required_fixes),
        "accepted_media_sources": accepted_media_sources,
    }


def _build_stage0_contract_validation(
    *,
    stage0_vision_result: dict[str, Any],
    stage0_media_provenance: list[VisionMediaProvenanceArgs],
) -> dict[str, Any]:
    return _validate_vision_result_contract(
        vision_result=stage0_vision_result,
        media_provenance=stage0_media_provenance,
        strict_mode=True,
    )


def _extract_stage0_dedupe_hints(vision_result: dict[str, Any]) -> dict[str, str | None]:
    """Extract optional structured dedupe hints from Stage0 vision payload."""

    events = vision_result.get("events") if isinstance(vision_result, dict) else None
    if not isinstance(events, list):
        return {
            "event_title": None,
            "event_datetime": None,
            "venue_name": None,
            "venue_city": None,
        }

    first_event = next((event for event in events if isinstance(event, dict)), None)
    if first_event is None:
        return {
            "event_title": None,
            "event_datetime": None,
            "venue_name": None,
            "venue_city": None,
        }

    event_title = _coalesce_non_empty(
        str(first_event.get("title") or "").strip() or None,
        str(first_event.get("event_title") or "").strip() or None,
    )
    event_datetime_raw = _coalesce_non_empty(
        str(first_event.get("datetime") or "").strip() or None,
        str(first_event.get("event_datetime") or "").strip() or None,
    )
    event_datetime = _normalize_iso_datetime_hint(event_datetime_raw)
    venue_name = _coalesce_non_empty(
        str(first_event.get("venue_name") or "").strip() or None,
        str(first_event.get("venue") or "").strip() or None,
        str(first_event.get("location") or "").strip() or None,
    )
    venue_city = _coalesce_non_empty(
        str(first_event.get("venue_city") or "").strip() or None,
        str(first_event.get("city") or "").strip() or None,
    )
    return {
        "event_title": event_title,
        "event_datetime": event_datetime,
        "venue_name": venue_name,
        "venue_city": venue_city,
    }


def _normalize_iso_datetime_hint(value: str | None) -> str | None:
    """Return ISO-8601 datetime hint when parseable, otherwise None."""

    candidate = _coalesce_non_empty(value)
    if candidate is None:
        return None

    iso_candidate = candidate[:-1] + "+00:00" if candidate.endswith("Z") else candidate
    try:
        datetime.fromisoformat(iso_candidate)
    except ValueError:
        logger.info("Dropping non-ISO stage0 event_datetime hint", extra={"value": candidate})
        return None
    return candidate


def _safe_poster_id_from_metadata(metadata: dict[str, Any]) -> str | None:
    raw_poster_id = metadata.get("poster_id")
    if not isinstance(raw_poster_id, str):
        return None
    stripped = raw_poster_id.strip()
    if not stripped:
        return None
    try:
        return str(UUID(stripped))
    except ValueError:
        return None


async def _fetch_draft_media_rows(
    *,
    draft_id: UUID,
    user_email: str,
) -> list[dict[str, Any]]:
    pool = _require_pool()
    async with pool.acquire() as conn:
        rows = await conn.fetch(
            """
            SELECT m.media_type, m.storage_path, m.preview_path, m.sort_order, m.is_primary
            FROM poster_draft_media m
            JOIN poster_drafts d ON d.id = m.draft_id
            WHERE m.draft_id = $1
              AND d.user_email = $2
            ORDER BY m.is_primary DESC, m.sort_order ASC, m.created_at ASC
            """,
            draft_id,
            user_email,
        )
    return [dict(row) for row in rows]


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


def _build_prepare_media_specs(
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


def _filename_for_storage_path(storage_path: str, *, fallback: str) -> str:
    parsed = urlparse(storage_path)
    candidate_path = parsed.path if parsed.path else storage_path
    filename = Path(candidate_path).name.strip()
    return filename or fallback


async def _resolve_primary_draft_media(
    *,
    draft_id: UUID,
    user_email: str,
    draft_row: dict[str, Any],
) -> tuple[str, str] | None:
    rows = await _fetch_draft_media_rows(draft_id=draft_id, user_email=user_email)
    if rows:
        media_type = str(rows[0].get("media_type") or "image")
        storage_path = str(rows[0].get("storage_path") or "").strip()
        if storage_path:
            return media_type, storage_path
    legacy_path = str(draft_row.get("image_storage_path") or "").strip()
    if legacy_path:
        return "image", legacy_path
    return None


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


async def _build_ingestion_upload_inputs(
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


async def _compute_draft_publishability(
    *,
    draft_id: UUID,
    draft_payload: dict[str, Any],
    user_email: str,
) -> dict[str, Any]:
    blockers: list[str] = []
    pool = _require_pool()

    primary_media = await _resolve_primary_draft_media(
        draft_id=draft_id,
        user_email=user_email,
        draft_row=draft_payload,
    )
    has_primary_media = primary_media is not None
    if not has_primary_media:
        blockers.append("missing_primary_media")

    metadata_raw = draft_payload.get("metadata")
    metadata = metadata_raw if isinstance(metadata_raw, dict) else {}
    poster_id = _safe_poster_id_from_metadata(metadata)
    if not poster_id:
        blockers.append("missing_poster_id")
        return {
            "ready_for_review": False,
            "publish_ready": False,
            "blocking_reason": _primary_blocking_reason(blockers),
            "blockers": blockers,
            "poster_id": None,
            "has_primary_media": has_primary_media,
            "owner_review_url": build_draft_editor_url(str(draft_id)),
        }

    async with pool.acquire() as conn:
        poster_row = await conn.fetchrow(
            """
            SELECT poster_id, status
            FROM posters
            WHERE poster_id = $1
              AND uploaded_by = $2
            LIMIT 1
            """,
            poster_id,
            user_email,
        )
    if not poster_row:
        blockers.append("poster_not_found")
    else:
        status = str(poster_row.get("status") or "").strip().lower()
        if status not in PUBLISHABLE_POSTER_STATUSES:
            blockers.append("not_compiled")

    ready_for_review = len(blockers) == 0
    return {
        "ready_for_review": ready_for_review,
        "publish_ready": ready_for_review,
        "blocking_reason": _primary_blocking_reason(blockers),
        "blockers": blockers,
        "poster_id": poster_id,
        "has_primary_media": has_primary_media,
        "owner_review_url": build_draft_editor_url(str(draft_id)),
    }


class IngestRunStore:
    """DAO for mcp_ingest_runs persistence operations."""

    def __init__(self, *, pool: Any) -> None:
        self._pool = pool

    async def fetch_for_owner(self, *, run_id: UUID, owner_email: str) -> dict[str, Any] | None:
        try:
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(
                    f"""
                    SELECT {INGEST_RUN_RETURN_COLUMNS}
                    FROM mcp_ingest_runs
                    WHERE id = $1
                      AND owner_email = $2
                    LIMIT 1
                    """,
                    run_id,
                    owner_email,
                )
        except Exception as exc:
            _raise_mapped_ingest_schema_error(exc)
            raise
        return dict(row) if row else None

    async def fetch_by_idempotency(
        self,
        *,
        draft_id: UUID,
        owner_email: str,
        idempotency_key: str,
    ) -> dict[str, Any] | None:
        try:
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(
                    f"""
                    SELECT {INGEST_RUN_RETURN_COLUMNS}
                    FROM mcp_ingest_runs
                    WHERE draft_id = $1
                      AND owner_email = $2
                      AND idempotency_key = $3
                    ORDER BY created_at DESC
                    LIMIT 1
                    """,
                    draft_id,
                    owner_email,
                    idempotency_key,
                )
        except Exception as exc:
            _raise_mapped_ingest_schema_error(exc)
            raise
        return dict(row) if row else None

    async def create(
        self,
        *,
        draft_id: UUID,
        owner_email: str,
        idempotency_key: str | None,
    ) -> dict[str, Any]:
        try:
            async with self._pool.acquire() as conn:
                row = await conn.fetchrow(
                    f"""
                    INSERT INTO mcp_ingest_runs (
                        id,
                        draft_id,
                        owner_email,
                        status,
                        blockers,
                        idempotency_key,
                        created_at,
                        updated_at
                    )
                    VALUES ($1, $2, $3, $4, '[]'::jsonb, $5, NOW(), NOW())
                    RETURNING {INGEST_RUN_RETURN_COLUMNS}
                    """,
                    uuid4(),
                    draft_id,
                    owner_email,
                    RUN_STATUS_QUEUED,
                    idempotency_key,
                )
        except asyncpg.UniqueViolationError as exc:
            if idempotency_key:
                existing = await self.fetch_by_idempotency(
                    draft_id=draft_id,
                    owner_email=owner_email,
                    idempotency_key=idempotency_key,
                )
                if existing is not None:
                    return existing
            raise MCPError(
                code=-32603, message="Failed to create ingest run", http_status=500
            ) from exc
        except Exception as exc:
            _raise_mapped_ingest_schema_error(exc)
            raise
        if not row:
            raise MCPError(code=-32603, message="Failed to create ingest run", http_status=500)
        return dict(row)

    async def update(
        self,
        *,
        run_id: UUID,
        owner_email: str,
        updates: IngestRunUpdateFields,
        conn: Any | None = None,
    ) -> dict[str, Any] | None:
        update_payload: dict[str, Any] = dict(updates)
        blockers = update_payload.get("blockers")
        if isinstance(blockers, list):
            update_payload["blockers"] = json.dumps(blockers)

        if not update_payload:
            return await self._fetch_with_optional_conn(
                run_id=run_id,
                owner_email=owner_email,
                conn=conn,
            )

        column_types = {"blockers": "::jsonb"}
        values: list[Any] = []
        set_parts: list[str] = []
        index = 1
        for column, value in update_payload.items():
            cast = column_types.get(column, "")
            set_parts.append(f"{column} = ${index}{cast}")
            values.append(value)
            index += 1
        set_parts.append("updated_at = NOW()")

        query = f"""
            UPDATE mcp_ingest_runs
            SET {", ".join(set_parts)}
            WHERE id = ${index}
              AND owner_email = ${index + 1}
            RETURNING {INGEST_RUN_RETURN_COLUMNS}
            """

        if conn is not None:
            row = await conn.fetchrow(
                query,
                *values,
                run_id,
                owner_email,
            )
            return dict(row) if row else None

        try:
            async with self._pool.acquire() as owned_conn:
                row = await owned_conn.fetchrow(
                    query,
                    *values,
                    run_id,
                    owner_email,
                )
        except Exception as exc:
            _raise_mapped_ingest_schema_error(exc)
            raise
        return dict(row) if row else None

    async def _fetch_with_optional_conn(
        self,
        *,
        run_id: UUID,
        owner_email: str,
        conn: Any | None,
    ) -> dict[str, Any] | None:
        if conn is not None:
            row = await conn.fetchrow(
                f"""
                SELECT {INGEST_RUN_RETURN_COLUMNS}
                FROM mcp_ingest_runs
                WHERE id = $1
                  AND owner_email = $2
                LIMIT 1
                """,
                run_id,
                owner_email,
            )
            return dict(row) if row else None
        return await self.fetch_for_owner(run_id=run_id, owner_email=owner_email)


def _ingest_run_store() -> IngestRunStore:
    return IngestRunStore(pool=_require_pool())


async def _fetch_ingest_run_for_owner(*, run_id: UUID, owner_email: str) -> dict[str, Any] | None:
    return await _ingest_run_store().fetch_for_owner(
        run_id=run_id,
        owner_email=owner_email,
    )


async def _fetch_ingest_run_by_idempotency(
    *,
    draft_id: UUID,
    owner_email: str,
    idempotency_key: str,
) -> dict[str, Any] | None:
    return await _ingest_run_store().fetch_by_idempotency(
        draft_id=draft_id,
        owner_email=owner_email,
        idempotency_key=idempotency_key,
    )


async def _create_ingest_run(
    *,
    draft_id: UUID,
    owner_email: str,
    idempotency_key: str | None,
) -> dict[str, Any]:
    return await _ingest_run_store().create(
        draft_id=draft_id,
        owner_email=owner_email,
        idempotency_key=idempotency_key,
    )


async def _update_ingest_run(
    *,
    run_id: UUID,
    owner_email: str,
    status: str | None = None,
    poster_id: str | None = None,
    event_url: str | None = None,
    error_message: str | None = None,
    blockers: list[str] | None = None,
    conn: Any | None = None,
) -> dict[str, Any] | None:
    updates: IngestRunUpdateFields = {}
    if status is not None:
        updates["status"] = status
    if poster_id is not None:
        updates["poster_id"] = poster_id
    if event_url is not None:
        updates["event_url"] = event_url
    if error_message is not None:
        updates["error_message"] = error_message
    if blockers is not None:
        updates["blockers"] = blockers

    return await _ingest_run_store().update(
        run_id=run_id,
        owner_email=owner_email,
        updates=updates,
        conn=conn,
    )


def _build_ingest_response(
    *,
    run_payload: dict[str, Any],
    editor_url: str | None,
    publish_ready: bool,
    idempotency_hit: bool,
    quality_warnings: list[str] | None = None,
    quality_failures: list[str] | None = None,
    owner_review_url: str | None = None,
) -> dict[str, Any]:
    blockers = run_payload.get("blockers") or []
    if not isinstance(blockers, list):
        blockers = []
    system_error_code = _infer_system_error_code(
        status=str(run_payload.get("status") or ""),
        blockers=blockers,
        error_message=run_payload.get("error_message"),
    )
    return {
        "run_id": run_payload.get("run_id"),
        "draft_id": run_payload.get("draft_id"),
        "status": run_payload.get("status"),
        "poster_id": run_payload.get("poster_id"),
        "event_url": run_payload.get("event_url"),
        "error_message": run_payload.get("error_message"),
        "system_error_code": system_error_code,
        "ready_for_review": publish_ready,
        "publish_ready": publish_ready,
        "blocking_reason": _primary_blocking_reason(blockers),
        "blockers": blockers,
        "editor_url": editor_url,
        "owner_review_url": owner_review_url or editor_url,
        "terminal": run_payload.get("terminal"),
        "idempotency_hit": idempotency_hit,
        "quality_warnings": quality_warnings or [],
        "quality_failures": quality_failures or [],
    }


def _infer_system_error_code(
    *,
    status: str,
    blockers: list[str],
    error_message: Any,
) -> str | None:
    caller_actionable_blockers = {
        "invalid_research_payload",
        "missing_event_source",
        "unsafe_source_url",
        "missing_vision_events",
        "invalid_vision_result_schema",
        "insufficient_vision_evidence",
        "screenshot_media_disallowed",
        "vision_source_not_event_related",
        "missing_primary_media",
        "invalid_media_items",
        "prepare_failed_invalid_media",
        "prepare_rejected",
        "prepare_failed_vision",
        "prepare_failed_compile",
        "apply_failed_invalid_media",
        "apply_failed_compile",
        "apply_failed_verifier",
    }
    if status != RUN_STATUS_FAILED:
        return None
    if any(blocker in caller_actionable_blockers for blocker in blockers):
        return None
    if not isinstance(error_message, str) or not error_message.strip():
        return "ingest_runtime_failure"

    message = error_message.lower()
    if (
        "openai codex error" in message
        or "openai error" in message
        or "openrouter error" in message
    ) and ("model" in message or "provider" in message):
        return "runtime_model_config"
    if (
        "api key is required" in message
        or "access token is required" in message
        or "required for pi_provider" in message
    ):
        return "runtime_model_auth"
    if "agent pipeline unavailable" in message:
        return "runtime_pipeline_unavailable"
    if "database unavailable" in message:
        return "runtime_database_unavailable"
    return "ingest_runtime_failure"


async def _save_draft_processing_state(
    *,
    draft_id: UUID,
    user_email: str,
    run_id: str,
    status: str,
    poster_id: str | None = None,
    event_url: str | None = None,
    error_message: str | None = None,
    conn: Any | None = None,
) -> None:
    metadata_patch: dict[str, Any] = {"run_id": run_id}
    if poster_id:
        metadata_patch["poster_id"] = poster_id
    if event_url:
        metadata_patch["event_url"] = event_url

    query = """
        UPDATE poster_drafts
        SET status = $1,
            metadata = COALESCE(metadata, '{}'::jsonb) || $2::jsonb,
            error_message = $3,
            updated_at = NOW()
        WHERE id = $4
          AND user_email = $5
        RETURNING id
    """

    if conn is not None:
        await conn.fetchrow(
            query,
            status,
            json.dumps(metadata_patch),
            error_message,
            draft_id,
            user_email,
        )
        return

    pool = _require_pool()
    try:
        async with pool.acquire() as owned_conn:
            await owned_conn.fetchrow(
                query,
                status,
                json.dumps(metadata_patch),
                error_message,
                draft_id,
                user_email,
            )
    except Exception as exc:
        _raise_mapped_ingest_schema_error(exc)
        raise


async def _persist_ingest_run_and_draft_state(
    *,
    run_id: UUID,
    owner_email: str,
    run_status: str,
    draft_status: str,
    error_message: str | None,
    blockers: list[str],
    poster_id: str | None = None,
    event_url: str | None = None,
    draft_id: UUID | None = None,
) -> dict[str, Any] | None:
    """Persist run + optional draft state using one transaction boundary."""

    if draft_id is None:
        return await _update_ingest_run(
            run_id=run_id,
            owner_email=owner_email,
            status=run_status,
            poster_id=poster_id,
            event_url=event_url,
            error_message=error_message,
            blockers=blockers,
        )

    pool = _require_pool()
    try:
        async with pool.acquire() as conn, conn.transaction():
            updated_row = await _update_ingest_run(
                run_id=run_id,
                owner_email=owner_email,
                status=run_status,
                poster_id=poster_id,
                event_url=event_url,
                error_message=error_message,
                blockers=blockers,
                conn=conn,
            )
            await _save_draft_processing_state(
                draft_id=draft_id,
                user_email=owner_email,
                run_id=str(run_id),
                status=draft_status,
                poster_id=poster_id,
                event_url=event_url,
                error_message=error_message,
                conn=conn,
            )
    except Exception as exc:
        _raise_mapped_ingest_schema_error(exc)
        raise
    return updated_row


def _event_url_for_poster(poster_id: str) -> str:
    site_url = str(settings.site_url or "").rstrip("/")
    if not site_url:
        return f"/event/{poster_id}/"
    return f"{site_url}/event/{poster_id}/"


def _caller_blockers_for_ingestion_http_error(
    *,
    status_code: int,
    detail: str,
) -> list[str]:
    if status_code != HTTP_STATUS_BAD_REQUEST:
        return []
    lowered = detail.lower()
    if "url" in lowered or "metadata" in lowered:
        return ["invalid_research_payload"]
    if any(token in lowered for token in ("media", "image", "video", "file")):
        return ["invalid_media_items"]
    return []


async def _invoke_ingestion_upload(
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

    db_pool = _require_pool()
    processor = CombinedProcessor(db_pool=db_pool, config=CombinedConfig())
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
        processor=processor,
        user_email=user_email,
        db_pool=db_pool,
    )
    if hasattr(response, "model_dump"):
        return response.model_dump(mode="json")
    if isinstance(response, dict):
        return response
    return {}


async def _fetch_poster_runtime_state(
    *,
    poster_id: str,
    owner_email: str,
) -> dict[str, Any] | None:
    pool = _require_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT
                p.poster_id,
                p.status,
                p.failed_reason,
                p.uploaded_by,
                va.is_safe,
                va.rejection_reason
            FROM posters p
            LEFT JOIN vision_analysis va ON va.poster_id = p.poster_id
            WHERE p.poster_id = $1
              AND p.uploaded_by = $2
            LIMIT 1
            """,
            poster_id,
            owner_email,
        )
    return dict(row) if row else None


async def _sync_processing_run_from_poster_state(
    *,
    run_row: dict[str, Any],
    owner_email: str,
) -> dict[str, Any]:
    status = str(run_row.get("status") or "")
    if status not in {RUN_STATUS_QUEUED, RUN_STATUS_PROCESSING}:
        return run_row

    raw_poster_id = run_row.get("poster_id")
    poster_id = str(raw_poster_id) if raw_poster_id else None
    if not poster_id:
        return run_row

    poster_state = await _fetch_poster_runtime_state(
        poster_id=poster_id,
        owner_email=owner_email,
    )
    if poster_state is None:
        return run_row

    poster_status = str(poster_state.get("status") or "").strip().lower()
    event_url = _event_url_for_poster(poster_id)
    run_id = run_row.get("id")
    if not isinstance(run_id, UUID):
        return run_row

    raw_draft_id = run_row.get("draft_id")
    draft_id: UUID | None = raw_draft_id if isinstance(raw_draft_id, UUID) else None
    if draft_id is None and isinstance(raw_draft_id, str):
        try:
            draft_id = UUID(raw_draft_id)
        except ValueError:
            draft_id = None

    if poster_status in {POSTER_STATUS_ENRICHED, POSTER_STATUS_COMPILED}:
        updated = await _persist_ingest_run_and_draft_state(
            run_id=run_id,
            owner_email=owner_email,
            run_status=RUN_STATUS_COMPILED,
            draft_status=DRAFT_STATUS_READY,
            error_message=None,
            blockers=[],
            poster_id=poster_id,
            event_url=event_url,
            draft_id=draft_id,
        )
        return updated or run_row

    if poster_status == "failed":
        error_message = str(poster_state.get("failed_reason") or "Poster processing failed")
        updated = await _persist_ingest_run_and_draft_state(
            run_id=run_id,
            owner_email=owner_email,
            run_status=RUN_STATUS_FAILED,
            draft_status="failed",
            error_message=error_message,
            blockers=[],
            poster_id=poster_id,
            event_url=event_url,
            draft_id=draft_id,
        )
        return updated or run_row

    if poster_status == POSTER_STATUS_REJECTED:
        rejection_reason = str(poster_state.get("rejection_reason") or "Poster rejected")
        updated = await _persist_ingest_run_and_draft_state(
            run_id=run_id,
            owner_email=owner_email,
            run_status=RUN_STATUS_REJECTED,
            draft_status="failed",
            error_message=rejection_reason,
            blockers=["prepare_rejected"],
            poster_id=poster_id,
            event_url=event_url,
            draft_id=draft_id,
        )
        return updated or run_row

    return run_row
