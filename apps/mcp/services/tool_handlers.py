"""Tool handlers for Local Pulse MCP."""

from __future__ import annotations

import json
import logging
import mimetypes
from datetime import datetime, timedelta, timezone
from functools import lru_cache
from hashlib import md5, sha256
from io import BytesIO
from pathlib import Path
from typing import Any
from urllib.parse import urlparse
from uuid import UUID, uuid4

import asyncpg
from fastapi import HTTPException, UploadFile

from apps.frontend.database import db as frontend_db
from apps.frontend.services.seo_url_service import to_absolute_url
from apps.frontend.services.serialization_service import serialize_event_detail
from apps.ingestion.core.embedding_service import EmbeddingService, EmbeddingServiceConfig
from apps.mcp.protocol.errors import MCPError, forbidden, invalid_params
from apps.mcp.security.tokens import MCPPrincipal
from apps.mcp.services.url_builder import (
    build_draft_editor_url,
    build_event_frontend_url_from_detail,
    build_event_frontend_url_from_summary,
)
from apps.mcp.settings import get_mcp_settings
from apps.mcp.tools.registry import ToolContext
from apps.mcp.tools.schemas import (
    RESEARCH_PAYLOAD_SCHEMA_VERSION,
    CapabilitiesGetArgs,
    DraftAttachMediaArgs,
    DraftCreateArgs,
    DraftGetArgs,
    DraftListArgs,
    DraftSaveArgs,
    DraftUpdateArgs,
    EventDetailArgs,
    EventSummaryArgs,
    IngestApplyDraftArgs,
    IngestGenerateEmbeddingArgs,
    IngestGetDirectivesArgs,
    IngestGetRunStatusArgs,
    IngestValidateApplyRequestArgs,
    IngestValidateVisionResultArgs,
    LinksOpenArgs,
    MediaCommitUploadArgs,
    MediaCreateUploadSessionArgs,
    PromptReceiptArgs,
    ResearchPayloadArgs,
    SearchEventsArgs,
    VisionMediaProvenanceArgs,
)
from apps.shared.constants import (
    DRAFT_STATUS_READY,
    DRAFTS_PAGE_LIMIT,
    POSTER_STATUS_COMPILED,
    POSTER_STATUS_ENRICHED,
    POSTER_STATUS_REJECTED,
)
from apps.shared.http_client import async_http_client
from apps.shared.path_utils import normalize_storage_key
from apps.shared.settings import settings
from apps.shared.supabase_client import (
    create_signed_storage_url,
    create_signed_upload_storage_url,
    get_storage_object_info,
)
from apps.shared.url_validator import URLValidationError, validate_url_safe

logger = logging.getLogger(__name__)

DRAFT_RETURN_COLUMNS = """
    id, user_email, image_storage_path, urls, ticket_url, location_hint, extra_context,
    status, error_message, metadata, created_at, updated_at
"""
INGEST_RUN_RETURN_COLUMNS = """
    id, draft_id, owner_email, status, poster_id, event_url, error_message, blockers,
    idempotency_key, created_at, updated_at
"""
MAX_FILE_EXTENSION_CHARS = 8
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


def _require_pool():
    pool = frontend_db.pool
    if pool is None:
        raise MCPError(code=-32603, message="Database unavailable", http_status=500)
    return pool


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


def _require_principal(context: ToolContext) -> MCPPrincipal:
    principal = context.principal
    if not isinstance(principal, MCPPrincipal):
        raise MCPError(code=-32001, message="Authentication required", http_status=401)
    return principal


def _parse_uuid(value: str, field_name: str) -> UUID:
    try:
        return UUID(value)
    except ValueError as exc:
        raise invalid_params(f"{field_name} must be a valid UUID") from exc


def _normalize_json_field(value: Any) -> Any:
    if isinstance(value, str):
        try:
            return json.loads(value)
        except json.JSONDecodeError:
            return value
    return value


def _serialize_draft_row(row: dict[str, Any]) -> dict[str, Any]:
    payload = dict(row)
    payload["id"] = str(payload.get("id"))
    payload["urls"] = _normalize_json_field(payload.get("urls")) or []
    payload["metadata"] = _normalize_json_field(payload.get("metadata")) or {}
    if payload.get("created_at"):
        payload["created_at"] = payload["created_at"].isoformat()
    if payload.get("updated_at"):
        payload["updated_at"] = payload["updated_at"].isoformat()
    payload["editor_url"] = build_draft_editor_url(payload["id"])
    return payload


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
    from apps.agent.prompts.system import build_system_prompt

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

    if raw.startswith(("supabase://", "gs://", "http://", "https://")):
        return raw

    drafts_bucket = settings.drafts_bucket_name or settings.supabase_storage_bucket
    if not drafts_bucket:
        raise ValueError("Draft media bucket is not configured")

    normalized_path = normalize_storage_key(raw)
    return f"supabase://{drafts_bucket}/{normalized_path}"


def _build_prepare_media_specs(
    *,
    media_rows: list[dict[str, Any]],
    draft_row: dict[str, Any],
) -> list[dict[str, Any]]:
    media_specs: list[dict[str, Any]] = []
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
            {
                "media_type": media_type,
                "storage_path": storage_path,
                "sort_order": sort_order_int,
                "is_primary": bool(row.get("is_primary")),
            }
        )

    if not media_specs:
        legacy_path = str(draft_row.get("image_storage_path") or "").strip()
        if legacy_path:
            normalized_path = _normalize_draft_media_storage_path(legacy_path)
            media_specs.append(
                {
                    "media_type": "image",
                    "storage_path": normalized_path,
                    "sort_order": 0,
                    "is_primary": True,
                }
            )

    if not media_specs:
        return []

    if not any(bool(item.get("is_primary")) for item in media_specs):
        media_specs[0]["is_primary"] = True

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


def _parse_supabase_storage_uri(uri: str) -> tuple[str, str]:
    prefix = "supabase://"
    if not uri.startswith(prefix):
        raise ValueError("storage uri must start with supabase://")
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

    if raw_path.startswith("supabase://"):
        bucket, object_path = _parse_supabase_storage_uri(raw_path)
        return await create_signed_storage_url(bucket, object_path)

    bucket = settings.drafts_bucket_name or settings.supabase_storage_bucket
    if not bucket:
        raise ValueError("Draft media bucket is not configured")
    object_path = normalize_storage_key(raw_path)
    return await create_signed_storage_url(bucket, object_path)


async def _download_draft_media_bytes(storage_path: str) -> bytes:
    media_url = await _create_draft_media_read_url(storage_path)
    async with async_http_client(timeout=settings.model_service_timeout_seconds) as client:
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
    media_specs: list[dict[str, Any]],
) -> dict[str, Any]:
    """Build upload payload expected by ingestion /upload route."""

    if not media_specs:
        return {
            "primary_file": None,
            "primary_media_type": None,
            "primary_sort_order": None,
            "additional_files": [],
            "media_types_json": None,
            "media_order_json": None,
        }

    resolved_media: list[dict[str, Any]] = []
    for index, item in enumerate(media_specs):
        storage_path = str(item.get("storage_path") or "").strip()
        if not storage_path:
            continue
        media_type = str(item.get("media_type") or "image").strip().lower()
        if media_type not in {"image", "video"}:
            media_type = "image"
        sort_order_raw = item.get("sort_order")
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
            {
                "media_type": media_type,
                "sort_order": max(sort_order, 0),
                "is_primary": bool(item.get("is_primary")),
                "file": _build_upload_file(filename=filename, content=content),
            }
        )

    if not resolved_media:
        return {
            "primary_file": None,
            "primary_media_type": None,
            "primary_sort_order": None,
            "additional_files": [],
            "media_types_json": None,
            "media_order_json": None,
        }

    primary = next((item for item in resolved_media if item["is_primary"]), resolved_media[0])
    additional = [item for item in resolved_media if item is not primary]
    return {
        "primary_file": primary["file"],
        "primary_media_type": str(primary["media_type"]),
        "primary_sort_order": int(primary["sort_order"]),
        "additional_files": [item["file"] for item in additional],
        "media_types_json": json.dumps([str(item["media_type"]) for item in additional])
        if additional
        else None,
        "media_order_json": json.dumps([int(item["sort_order"]) for item in additional])
        if additional
        else None,
    }


def _resolve_embedding_source_path(
    *,
    media_rows: list[dict[str, Any]],
    draft_row: dict[str, Any],
) -> str | None:
    for row in media_rows:
        media_type = str(row.get("media_type") or "image").strip().lower()
        if media_type == "video":
            preview_path = str(row.get("preview_path") or "").strip()
            if preview_path:
                return preview_path
            continue
        storage_path = str(row.get("storage_path") or "").strip()
        if storage_path:
            return storage_path

    legacy_path = str(draft_row.get("image_storage_path") or "").strip()
    return legacy_path or None


def _build_embedding_patch_payload(
    *,
    embedding_vector: list[float],
    embedding_model: str,
    similarity_matches: list[dict[str, Any]],
    text_hash: str,
) -> dict[str, Any]:
    return {
        "embedding_vector": embedding_vector,
        "embedding_model": embedding_model,
        "similarity_matches": similarity_matches,
        "text_hash": text_hash,
    }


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


def _compact_event_card(event: Any) -> dict[str, Any]:
    event_datetime = event.event_datetime.isoformat() if event.event_datetime else None
    return {
        "poster_id": event.poster_id,
        "title": event.title,
        "event_datetime": event_datetime,
        "location": event.location,
        "venue_name": event.venue_name,
        "venue_city": event.venue_city,
        "genres": event.genres,
        "frontend_url": build_event_frontend_url_from_summary(event),
    }


def _extract_venue_city(detail: dict[str, Any]) -> str | None:
    venue = detail.get("venue")
    if not isinstance(venue, dict):
        return None
    google_places = venue.get("google_places")
    if not isinstance(google_places, dict):
        return None
    city = google_places.get("city")
    return city if isinstance(city, str) and city.strip() else None


def _truncate_text(value: str | None, *, max_chars: int) -> tuple[str | None, bool]:
    if value is None:
        return None, False
    if len(value) <= max_chars:
        return value, False
    return value[:max_chars], True


def _draft_compact(draft: dict[str, Any]) -> dict[str, Any]:
    return {
        "id": draft["id"],
        "status": draft.get("status"),
        "location_hint": draft.get("location_hint"),
        "updated_at": draft.get("updated_at"),
        "editor_url": draft["editor_url"],
    }


def _build_storage_suffix(
    *,
    filename: str | None,
    content_type: str,
    media_type: str,
) -> str:
    if filename and "." in filename:
        extension = filename.rsplit(".", 1)[1].strip().lower()
        if extension.isalnum() and len(extension) <= MAX_FILE_EXTENSION_CHARS:
            return f".{extension}"

    guessed = mimetypes.guess_extension(content_type.strip().lower())
    if guessed:
        return guessed

    return ".mp4" if media_type == "video" else ".bin"


def _parse_handle(handle: str, prefix: str) -> UUID:
    marker = f"{prefix}_"
    if not handle.startswith(marker):
        raise invalid_params(f"{prefix} handle format is invalid")
    raw = handle[len(marker) :]
    return _parse_uuid(raw, "handle")


def _ensure_client_writable_status(status: str | None) -> None:
    if status == "ready":
        raise forbidden("Draft status 'ready' is server-managed and cannot be set by MCP clients.")


async def _fetch_draft_for_owner(*, draft_id: UUID, user_email: str) -> dict[str, Any] | None:
    pool = _require_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"""
            SELECT {DRAFT_RETURN_COLUMNS}
            FROM poster_drafts
            WHERE id = $1
              AND user_email = $2
            LIMIT 1
            """,
            draft_id,
            user_email,
        )
    return dict(row) if row else None


async def _fetch_ingest_run_for_owner(*, run_id: UUID, owner_email: str) -> dict[str, Any] | None:
    pool = _require_pool()
    try:
        async with pool.acquire() as conn:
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


async def _fetch_ingest_run_by_idempotency(
    *,
    draft_id: UUID,
    owner_email: str,
    idempotency_key: str,
) -> dict[str, Any] | None:
    pool = _require_pool()
    try:
        async with pool.acquire() as conn:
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


async def _create_ingest_run(
    *,
    draft_id: UUID,
    owner_email: str,
    idempotency_key: str | None,
) -> dict[str, Any]:
    pool = _require_pool()
    try:
        async with pool.acquire() as conn:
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
            existing = await _fetch_ingest_run_by_idempotency(
                draft_id=draft_id,
                owner_email=owner_email,
                idempotency_key=idempotency_key,
            )
            if existing is not None:
                return existing
        raise MCPError(code=-32603, message="Failed to create ingest run", http_status=500) from exc
    except Exception as exc:
        _raise_mapped_ingest_schema_error(exc)
        raise
    if not row:
        raise MCPError(code=-32603, message="Failed to create ingest run", http_status=500)
    return dict(row)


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
    updates: dict[str, Any] = {}
    if status is not None:
        updates["status"] = status
    if poster_id is not None:
        updates["poster_id"] = poster_id
    if event_url is not None:
        updates["event_url"] = event_url
    if error_message is not None:
        updates["error_message"] = error_message
    if blockers is not None:
        updates["blockers"] = json.dumps(blockers)

    if not updates:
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
        return await _fetch_ingest_run_for_owner(run_id=run_id, owner_email=owner_email)

    column_types = {"blockers": "::jsonb"}
    values: list[Any] = []
    set_parts: list[str] = []
    index = 1
    for column, value in updates.items():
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

    pool = _require_pool()
    try:
        async with pool.acquire() as owned_conn:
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


def _draft_update_payload(args: DraftUpdateArgs | DraftSaveArgs) -> dict[str, Any]:
    updates: dict[str, Any] = {}
    if getattr(args, "urls", None) is not None:
        updates["urls"] = json.dumps(args.urls)
    if getattr(args, "ticket_url", None) is not None:
        updates["ticket_url"] = args.ticket_url
    if getattr(args, "location_hint", None) is not None:
        updates["location_hint"] = args.location_hint
    if getattr(args, "extra_context", None) is not None:
        updates["extra_context"] = args.extra_context
    if getattr(args, "status", None) is not None:
        _ensure_client_writable_status(args.status)
        updates["status"] = args.status
    if getattr(args, "error_message", None) is not None:
        updates["error_message"] = args.error_message
    if getattr(args, "metadata", None) is not None:
        updates["metadata"] = json.dumps(args.metadata)
    return updates


async def _update_draft_row(
    *,
    draft_id: UUID,
    user_email: str,
    updates: dict[str, Any],
) -> dict[str, Any] | None:
    if not updates:
        return await _fetch_draft_for_owner(draft_id=draft_id, user_email=user_email)

    column_types = {"urls": "::jsonb", "metadata": "::jsonb"}
    values: list[Any] = []
    set_parts: list[str] = []
    index = 1
    for column, value in updates.items():
        cast = column_types.get(column, "")
        set_parts.append(f"{column} = ${index}{cast}")
        values.append(value)
        index += 1

    set_parts.append("updated_at = NOW()")
    pool = _require_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"""
            UPDATE poster_drafts
            SET {", ".join(set_parts)}
            WHERE id = ${index}
              AND user_email = ${index + 1}
            RETURNING {DRAFT_RETURN_COLUMNS}
            """,
            *values,
            draft_id,
            user_email,
        )
    return dict(row) if row else None


async def capabilities_get_handler(
    _args: CapabilitiesGetArgs,
    _context: ToolContext,
) -> dict[str, Any]:
    """Return static capabilities metadata."""

    mcp_settings = get_mcp_settings()
    write_tools = [
        "lp.drafts.list",
        "lp.drafts.get",
        "lp.drafts.create_from_input",
        "lp.drafts.update",
        "lp.media.create_upload_session",
        "lp.media.commit_upload",
        "lp.drafts.attach_media",
        "lp.drafts.save",
        "lp.ingest.generate_embedding",
        "lp.ingest.validate_vision_result",
        "lp.ingest.validate_apply_request",
        "lp.ingest.apply_draft",
        "lp.ingest.get_run_status",
    ]
    read_tools = [
        "lp.capabilities.get",
        "lp.search.events",
        "lp.events.get_summary",
        "lp.events.get_detail",
        "lp.ingest.get_directives",
        "lp.links.open",
    ]
    return {
        "version": "v1",
        "read_tools": read_tools,
        "write_tools": write_tools,
        "auth": {
            "write_scope": mcp_settings.write_scope,
            "token_ttl_days": mcp_settings.token_ttl_days,
            "max_active_tokens_per_user": mcp_settings.max_active_tokens_per_user,
        },
        "links": {
            "onboarding_url": to_absolute_url("/mcp-api"),
            "website_url": to_absolute_url("/"),
        },
        "ingest_bootstrap": {
            "required_first_call": INGEST_DIRECTIVES_FIRST_CALL,
            "recommended_sequence": _recommended_ingest_sequence(),
            "done_criteria": _ingest_done_criteria(),
            "directives_version": INGEST_DIRECTIVES_VERSION,
            "research_payload_schema_version": RESEARCH_PAYLOAD_SCHEMA_VERSION,
            "prompt_receipts_required": True,
        },
    }


async def ingest_get_directives_handler(
    _args: IngestGetDirectivesArgs,
    _context: ToolContext,
) -> dict[str, Any]:
    """Return versioned ingest directives for external callers."""

    payload = dict(_cached_ingest_directives_payload())
    payload["links"] = {
        "onboarding_url": to_absolute_url("/mcp-api"),
        "website_url": to_absolute_url("/"),
    }
    return payload


async def ingest_generate_embedding_handler(
    args: IngestGenerateEmbeddingArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Generate MobileNetV3 embeddings from caller-owned draft media."""

    principal = _require_principal(context)
    draft_id = _parse_uuid(args.draft_id, "draft_id")
    draft_row = await _fetch_draft_for_owner(
        draft_id=draft_id,
        user_email=principal.user_email,
    )
    if draft_row is None:
        raise MCPError(code=-32004, message="Draft not found", http_status=404)

    media_rows = await _fetch_draft_media_rows(
        draft_id=draft_id,
        user_email=principal.user_email,
    )
    source_path = _resolve_embedding_source_path(
        media_rows=media_rows,
        draft_row=draft_row,
    )
    if not source_path:
        raise invalid_params("Draft has no image media available for embedding generation")

    try:
        media_bytes = await _download_draft_media_bytes(source_path)
    except Exception as exc:
        raise MCPError(
            code=-32603,
            message="Failed to load draft media for embedding generation",
            http_status=500,
        ) from exc

    embedding_service = EmbeddingService(
        EmbeddingServiceConfig(
            base_url=settings.model_service_url,
            timeout_seconds=settings.model_service_timeout_seconds,
            min_similarity=(
                args.min_similarity if args.min_similarity is not None else settings.sscd_threshold
            ),
            top_n=args.top_n if args.top_n is not None else settings.top_n_similar,
        )
    )
    result = await embedding_service.fetch_embedding(image_bytes=media_bytes)
    if result is None:
        raise MCPError(
            code=-32603,
            message="Model service unavailable or embedding extraction failed",
            http_status=503,
        )

    embedding_vector = result.embedding.tolist()
    embedding_model = settings.model_name or settings.default_embedding_model
    similarity_matches = result.similar_posters
    processing_time_seconds = float(result.processing_time)
    text_hash = md5(result.embedding.tobytes(), usedforsecurity=False).hexdigest()

    return {
        "draft_id": args.draft_id,
        "embedding_vector": embedding_vector,
        "embedding_dim": len(embedding_vector),
        "embedding_model": embedding_model,
        "similarity_matches": similarity_matches,
        "processing_time_seconds": processing_time_seconds,
        "text_hash": text_hash,
        "agent_artifacts_patch": _build_embedding_patch_payload(
            embedding_vector=embedding_vector,
            embedding_model=embedding_model,
            similarity_matches=similarity_matches,
            text_hash=text_hash,
        ),
    }


async def ingest_validate_vision_result_handler(
    args: IngestValidateVisionResultArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Validate caller-supplied vision result + provenance deterministically."""

    principal = _require_principal(context)
    draft_id = _parse_uuid(args.draft_id, "draft_id")
    draft_row = await _fetch_draft_for_owner(
        draft_id=draft_id,
        user_email=principal.user_email,
    )
    if draft_row is None:
        raise MCPError(code=-32004, message="Draft not found", http_status=404)

    directives_warnings = _build_directives_warnings(args.directives_version)
    validation = _validate_vision_result_contract(
        vision_result=args.vision_result,
        media_provenance=args.media_provenance,
        strict_mode=args.strict_mode,
    )
    merged_blockers = _dedupe_strings(list(validation.get("blockers", [])))
    warnings = _dedupe_strings([*list(validation.get("warnings", [])), *directives_warnings])
    return {
        "draft_id": args.draft_id,
        "directives_version": args.directives_version,
        "ok": len(merged_blockers) == 0,
        "normalized_vision_result": validation.get("normalized_vision_result", {}),
        "blockers": merged_blockers,
        "warnings": warnings,
        "required_fixes": validation.get("required_fixes", []),
        "accepted_media_sources": validation.get("accepted_media_sources", []),
    }


async def ingest_validate_apply_request_handler(
    args: IngestValidateApplyRequestArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Validate full apply_draft payload without creating runs or applying writes."""

    principal = _require_principal(context)
    draft_id = _parse_uuid(args.draft_id, "draft_id")
    draft_row = await _fetch_draft_for_owner(
        draft_id=draft_id,
        user_email=principal.user_email,
    )
    if draft_row is None:
        raise MCPError(code=-32004, message="Draft not found", http_status=404)

    directives_warnings = _build_directives_warnings(
        args.directives_version,
        prompt_receipts=args.prompt_receipts,
    )
    research_payload = args.stage0_payload.research_payload
    research_blockers = _build_research_blockers(research_payload)
    stage0_validation = _build_stage0_contract_validation(
        stage0_vision_result=args.stage0_payload.vision_result,
        stage0_media_provenance=args.stage0_payload.vision_media_provenance,
    )
    blockers: list[str] = _dedupe_strings(
        [
            *research_blockers,
            *list(stage0_validation.get("blockers", [])),
        ]
    )

    warnings: list[str] = _dedupe_strings(
        [*list(stage0_validation.get("warnings", [])), *directives_warnings]
    )
    quality_warnings: list[str] = []
    quality_failures: list[str] = []

    media_items_count = 0
    try:
        media_rows = await _fetch_draft_media_rows(
            draft_id=draft_id,
            user_email=principal.user_email,
        )
        media_specs = _build_prepare_media_specs(media_rows=media_rows, draft_row=draft_row)
        media_items_count = len(media_specs)
        if not media_specs:
            blockers.append("missing_primary_media")
    except ValueError as exc:
        blockers.append("invalid_media_items")
        warnings.append(str(exc))

    blockers = _dedupe_strings(blockers)
    fix_suggestions = _build_apply_fix_suggestions(
        blockers=blockers,
    )
    directives_payload = _cached_ingest_directives_payload()
    prompt_receipts_expected = directives_payload.get("prompt_receipts_expected")
    if not isinstance(prompt_receipts_expected, list):
        prompt_receipts_expected = []
    normalized_payload = args.model_dump(mode="json")
    if isinstance(normalized_payload.get("stage0_payload"), dict):
        normalized_payload["stage0_payload"]["vision_result"] = stage0_validation.get(
            "normalized_vision_result", {}
        )

    return {
        "draft_id": args.draft_id,
        "directives_version": args.directives_version,
        "ok": len(blockers) == 0,
        "can_apply": len(blockers) == 0,
        "blockers": blockers,
        "warnings": warnings,
        "directive_warnings": directives_warnings,
        "quality_warnings": quality_warnings,
        "quality_failures": quality_failures,
        "fix_suggestions": fix_suggestions,
        "prompt_receipts_expected": prompt_receipts_expected,
        "media_items_count": media_items_count,
        "normalized_payload": normalized_payload,
        "editor_url": build_draft_editor_url(args.draft_id),
    }


async def search_events_handler(args: SearchEventsArgs, _context: ToolContext) -> dict[str, Any]:
    """Search events with compact payloads and cursor pagination."""

    mcp_settings = get_mcp_settings()
    limit = min(args.limit, mcp_settings.max_search_limit)
    cursor = args.cursor
    max_window = mcp_settings.max_search_window
    if cursor >= max_window:
        return {"results": [], "cursor": cursor, "next_cursor": None}

    fetch_limit = min(cursor + limit + 1, max_window)
    events = await frontend_db.search_events(
        query=args.query,
        limit=fetch_limit,
        time_intent=args.time_intent,
        city=args.city,
        timezone=args.timezone,
    )
    page = events[cursor : cursor + limit]
    has_more = len(events) > (cursor + limit)
    return {
        "results": [_compact_event_card(event) for event in page],
        "cursor": cursor,
        "next_cursor": cursor + limit if has_more else None,
    }


async def events_get_summary_handler(
    args: EventSummaryArgs,
    _context: ToolContext,
) -> dict[str, Any]:
    """Fetch compact summary for one event."""

    detail = await frontend_db.get_event_detail(args.poster_id)
    if detail is None:
        raise MCPError(code=-32004, message="Event not found", http_status=404)

    detail_payload = serialize_event_detail(
        detail, include_private=False, log_context="mcp.summary"
    )
    frontend_url = build_event_frontend_url_from_detail(detail)
    return {
        "poster_id": args.poster_id,
        "title": detail.event.title,
        "event_datetime": detail.event.event_datetime.isoformat()
        if detail.event.event_datetime
        else None,
        "location": detail.event.location,
        "venue_city": _extract_venue_city(detail_payload),
        "performers": [performer.name for performer in detail.performers],
        "frontend_url": frontend_url,
    }


async def events_get_detail_handler(args: EventDetailArgs, _context: ToolContext) -> dict[str, Any]:
    """Fetch sectioned event detail with bounded text payloads."""

    mcp_settings = get_mcp_settings()
    if len(args.sections) > mcp_settings.max_detail_sections:
        raise invalid_params(f"sections exceeds limit ({mcp_settings.max_detail_sections})")

    detail = await frontend_db.get_event_detail(args.poster_id)
    if detail is None:
        raise MCPError(code=-32004, message="Event not found", http_status=404)

    serialized = serialize_event_detail(detail, include_private=False, log_context="mcp.detail")
    frontend_url = build_event_frontend_url_from_detail(detail)
    section_payload: dict[str, Any] = {}
    unique_sections = list(dict.fromkeys(args.sections))

    for section in unique_sections:
        if section == "event":
            section_payload["event"] = serialized["event"]
        elif section == "poster":
            section_payload["poster"] = {
                "poster_id": serialized["poster"]["poster_id"],
                "status": serialized["poster"]["status"],
                "poster_url": serialized["poster_url"],
            }
        elif section == "performers":
            section_payload["performers"] = serialized["performers"]
        elif section == "venue":
            section_payload["venue"] = serialized["venue"]
        elif section == "media":
            section_payload["media"] = serialized["poster_media"]
        elif section == "links":
            section_payload["links"] = {
                "frontend_url": frontend_url,
                "event_page_url": serialized["event"].get("event_page_url"),
            }
        elif section == "pulse_script":
            truncated_text, truncated = _truncate_text(
                serialized["poster"].get("compiled_pulse_script"),
                max_chars=mcp_settings.max_detail_text_chars,
            )
            section_payload["pulse_script"] = {
                "text": truncated_text,
                "truncated": truncated,
            }

    return {
        "poster_id": args.poster_id,
        "frontend_url": frontend_url,
        "sections": section_payload,
        "available_sections": [
            "event",
            "poster",
            "performers",
            "venue",
            "media",
            "pulse_script",
            "links",
        ],
    }


async def drafts_list_handler(args: DraftListArgs, context: ToolContext) -> dict[str, Any]:
    """List caller-owned drafts."""

    principal = _require_principal(context)
    pool = _require_pool()
    limit = min(args.limit, DRAFTS_PAGE_LIMIT)
    cursor = args.cursor

    async with pool.acquire() as conn:
        rows = await conn.fetch(
            f"""
            SELECT {DRAFT_RETURN_COLUMNS}
            FROM poster_drafts
            WHERE user_email = $1
            ORDER BY updated_at DESC
            LIMIT $2
            OFFSET $3
            """,
            principal.user_email,
            limit + 1,
            cursor,
        )

    has_more = len(rows) > limit
    drafts = [_serialize_draft_row(dict(row)) for row in rows[:limit]]
    return {
        "results": [_draft_compact(draft) for draft in drafts],
        "cursor": cursor,
        "next_cursor": cursor + limit if has_more else None,
    }


async def drafts_get_handler(args: DraftGetArgs, context: ToolContext) -> dict[str, Any]:
    """Fetch detailed draft payload with computed review-readiness fields."""

    principal = _require_principal(context)
    draft_id = _parse_uuid(args.draft_id, "draft_id")
    row = await _fetch_draft_for_owner(
        draft_id=draft_id,
        user_email=principal.user_email,
    )
    if row is None:
        raise MCPError(code=-32004, message="Draft not found", http_status=404)

    draft = _serialize_draft_row(row)
    readiness = await _compute_draft_publishability(
        draft_id=draft_id,
        draft_payload=draft,
        user_email=principal.user_email,
    )
    return {
        "draft": draft,
        "editor_url": draft["editor_url"],
        "ready_for_review": readiness["ready_for_review"],
        "publish_ready": readiness["publish_ready"],
        "blocking_reason": readiness["blocking_reason"],
        "blockers": readiness["blockers"],
        "poster_id": readiness["poster_id"],
        "has_primary_media": readiness["has_primary_media"],
        "owner_review_url": readiness["owner_review_url"],
    }


async def drafts_create_from_input_handler(
    args: DraftCreateArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Create draft for authenticated principal."""

    principal = _require_principal(context)
    _ensure_client_writable_status(args.status)
    pool = _require_pool()
    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            f"""
            INSERT INTO poster_drafts (
                user_email, urls, ticket_url, location_hint, extra_context, status, error_message,
                metadata, created_at, updated_at
            )
            VALUES ($1, $2::jsonb, $3, $4, $5, $6, $7, $8::jsonb, NOW(), NOW())
            RETURNING {DRAFT_RETURN_COLUMNS}
            """,
            principal.user_email,
            json.dumps(args.urls),
            args.ticket_url,
            args.location_hint,
            args.extra_context,
            args.status,
            args.error_message,
            json.dumps(args.metadata),
        )
    if not row:
        raise MCPError(code=-32603, message="Failed to create draft", http_status=500)

    draft = _serialize_draft_row(dict(row))
    return {"draft": draft, "editor_url": draft["editor_url"]}


async def drafts_update_handler(args: DraftUpdateArgs, context: ToolContext) -> dict[str, Any]:
    """Update caller-owned draft."""

    principal = _require_principal(context)
    draft_id = _parse_uuid(args.draft_id, "draft_id")
    updates = _draft_update_payload(args)
    if not updates:
        raise invalid_params("No fields to update")

    row = await _update_draft_row(
        draft_id=draft_id,
        user_email=principal.user_email,
        updates=updates,
    )
    if row is None:
        raise MCPError(code=-32004, message="Draft not found", http_status=404)

    draft = _serialize_draft_row(row)
    return {"draft": draft, "editor_url": draft["editor_url"]}


async def media_create_upload_session_handler(
    args: MediaCreateUploadSessionArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Create a signed upload session bound to a draft owner."""

    principal = _require_principal(context)
    draft_id = _parse_uuid(args.draft_id, "draft_id")
    pool = _require_pool()

    async with pool.acquire() as conn:
        owner = await conn.fetchval(
            """
            SELECT 1
            FROM poster_drafts
            WHERE id = $1
              AND user_email = $2
            LIMIT 1
            """,
            draft_id,
            principal.user_email,
        )
        if not owner:
            raise MCPError(code=-32004, message="Draft not found", http_status=404)

        counts = await conn.fetchrow(
            """
            SELECT COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE media_type = 'video') AS videos
            FROM poster_draft_media
            WHERE draft_id = $1
            """,
            draft_id,
        )
        total_count = int((counts or {}).get("total") or 0)
        video_count = int((counts or {}).get("videos") or 0)
        if total_count + 1 > settings.max_poster_media_files:
            raise invalid_params("Draft media limit reached")
        if args.media_type == "video" and video_count + 1 > settings.max_poster_video_files:
            raise invalid_params("Draft video limit reached")

    suffix = _build_storage_suffix(
        filename=args.filename,
        content_type=args.content_type,
        media_type=args.media_type,
    )
    object_path = f"{principal.user_id}/{uuid4().hex}{suffix}"
    mcp_settings = get_mcp_settings()
    signed = await create_signed_upload_storage_url(
        settings.drafts_bucket_name,
        object_path,
        expires_in_seconds=mcp_settings.upload_session_ttl_seconds,
    )

    session_id = uuid4()
    expires_at = datetime.now(timezone.utc) + timedelta(
        seconds=mcp_settings.upload_session_ttl_seconds
    )
    async with pool.acquire() as conn:
        await conn.execute(
            """
            INSERT INTO mcp_upload_sessions (
                id,
                user_id,
                draft_id,
                media_type,
                object_path,
                expected_mime,
                expected_size_bytes,
                checksum_sha256,
                requested_sort_order,
                requested_is_primary,
                status,
                expires_at,
                created_at,
                updated_at
            )
            VALUES (
                $1, $2, $3, $4, $5, $6, $7, $8, $9, $10,
                'created', $11, NOW(), NOW()
            )
            """,
            session_id,
            principal.user_id,
            draft_id,
            args.media_type,
            object_path,
            args.content_type,
            args.size_bytes,
            args.checksum_sha256,
            args.sort_order,
            args.is_primary,
            expires_at,
        )

    return {
        "upload_handle": f"lp_upload_{session_id}",
        "upload_url": signed["upload_url"],
        "method": "PUT",
        "expires_at": expires_at.isoformat(),
        "draft_id": args.draft_id,
        "constraints": {
            "media_type": args.media_type,
            "content_type": args.content_type,
            "size_bytes": args.size_bytes,
        },
        "editor_url": build_draft_editor_url(args.draft_id),
    }


def _extract_storage_size(storage_info: dict[str, Any]) -> int | None:
    direct_size = storage_info.get("size")
    if isinstance(direct_size, int):
        return direct_size
    if isinstance(direct_size, str) and direct_size.isdigit():
        return int(direct_size)
    metadata = storage_info.get("metadata")
    if isinstance(metadata, dict):
        size = metadata.get("size")
        if isinstance(size, int):
            return size
        if isinstance(size, str) and size.isdigit():
            return int(size)
    return None


def _extract_storage_mime(storage_info: dict[str, Any]) -> str | None:
    mime = storage_info.get("mimetype")
    if isinstance(mime, str) and mime.strip():
        return mime
    metadata = storage_info.get("metadata")
    if isinstance(metadata, dict):
        metadata_mime = metadata.get("mimetype")
        if isinstance(metadata_mime, str) and metadata_mime.strip():
            return metadata_mime
    return None


async def media_commit_upload_handler(
    args: MediaCommitUploadArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Validate and mark upload session as committed."""

    principal = _require_principal(context)
    session_id = _parse_handle(args.upload_handle, "lp_upload")
    pool = _require_pool()

    async with pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT *
            FROM mcp_upload_sessions
            WHERE id = $1
              AND user_id = $2
            LIMIT 1
            """,
            session_id,
            principal.user_id,
        )
        if not row:
            raise MCPError(code=-32004, message="Upload session not found", http_status=404)
        if row.get("status") != "created":
            raise invalid_params("Upload session is no longer commitable")
        expires_at = row.get("expires_at")
        if not expires_at or expires_at <= datetime.now(timezone.utc):
            raise invalid_params("Upload session has expired")

    storage_info = await get_storage_object_info(
        settings.drafts_bucket_name,
        str(row["object_path"]),
    )
    actual_size = _extract_storage_size(storage_info) or args.actual_size_bytes
    expected_size = int(row.get("expected_size_bytes") or 0)
    if actual_size is not None and expected_size and actual_size != expected_size:
        raise invalid_params("Uploaded object size does not match session constraints")

    actual_mime = (_extract_storage_mime(storage_info) or args.actual_content_type or "").lower()
    expected_mime = str(row.get("expected_mime") or "").lower()
    if actual_mime and expected_mime and actual_mime != expected_mime:
        raise invalid_params("Uploaded object content_type does not match session constraints")

    expected_checksum = row.get("checksum_sha256")
    if expected_checksum and args.checksum_sha256 and expected_checksum != args.checksum_sha256:
        raise invalid_params("checksum_sha256 does not match upload session")

    async with pool.acquire() as conn:
        await conn.execute(
            """
            UPDATE mcp_upload_sessions
            SET status = 'committed',
                committed_at = NOW(),
                updated_at = NOW()
            WHERE id = $1
              AND user_id = $2
            """,
            session_id,
            principal.user_id,
        )

    return {
        "media_handle": f"lp_media_{session_id}",
        "upload_handle": args.upload_handle,
        "draft_id": str(row["draft_id"]),
        "media_type": row["media_type"],
        "object_path": row["object_path"],
        "editor_url": build_draft_editor_url(str(row["draft_id"])),
    }


async def drafts_attach_media_handler(
    args: DraftAttachMediaArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Attach committed media handle to caller-owned draft."""

    principal = _require_principal(context)
    draft_id = _parse_uuid(args.draft_id, "draft_id")
    session_id = _parse_handle(args.media_handle, "lp_media")
    pool = _require_pool()

    async with pool.acquire() as conn, conn.transaction():
        session_row = await conn.fetchrow(
            """
            SELECT *
            FROM mcp_upload_sessions
            WHERE id = $1
              AND user_id = $2
            FOR UPDATE
            """,
            session_id,
            principal.user_id,
        )
        if not session_row:
            raise MCPError(code=-32004, message="Media handle not found", http_status=404)
        if session_row.get("status") != "committed":
            raise invalid_params("Media handle is not in committed state")

        if session_row["draft_id"] != draft_id:
            raise invalid_params("media_handle does not belong to draft_id")

        owner = await conn.fetchval(
            """
            SELECT 1
            FROM poster_drafts
            WHERE id = $1
              AND user_email = $2
            FOR UPDATE
            """,
            draft_id,
            principal.user_email,
        )
        if not owner:
            raise MCPError(code=-32004, message="Draft not found", http_status=404)

        counts = await conn.fetchrow(
            """
            SELECT COUNT(*) AS total,
                   COUNT(*) FILTER (WHERE media_type = 'video') AS videos
            FROM poster_draft_media
            WHERE draft_id = $1
            """,
            draft_id,
        )
        total_count = int((counts or {}).get("total") or 0)
        video_count = int((counts or {}).get("videos") or 0)
        if total_count + 1 > settings.max_poster_media_files:
            raise invalid_params("Draft media limit reached")
        if (
            session_row.get("media_type") == "video"
            and video_count + 1 > settings.max_poster_video_files
        ):
            raise invalid_params("Draft video limit reached")

        sort_order = (
            args.sort_order
            if args.sort_order is not None
            else int(session_row.get("requested_sort_order") or total_count)
        )
        is_primary = (
            args.is_primary
            if args.is_primary is not None
            else bool(session_row.get("requested_is_primary"))
        )
        if is_primary:
            await conn.execute(
                """
                UPDATE poster_draft_media
                SET is_primary = FALSE, updated_at = NOW()
                WHERE draft_id = $1
                """,
                draft_id,
            )

        media_row = await conn.fetchrow(
            """
            INSERT INTO poster_draft_media (
                draft_id,
                media_type,
                storage_path,
                sort_order,
                is_primary,
                created_at,
                updated_at
            )
            VALUES ($1, $2, $3, $4, $5, NOW(), NOW())
            RETURNING id, draft_id, media_type, storage_path, preview_path, sort_order, is_primary
            """,
            draft_id,
            session_row.get("media_type"),
            session_row.get("object_path"),
            sort_order,
            is_primary,
        )
        await conn.execute(
            """
            UPDATE mcp_upload_sessions
            SET status = 'attached',
                attached_at = NOW(),
                updated_at = NOW()
            WHERE id = $1
            """,
            session_id,
        )

    if not media_row:
        raise MCPError(code=-32603, message="Failed to attach media", http_status=500)
    payload = dict(media_row)
    payload["id"] = str(payload["id"])
    payload["draft_id"] = str(payload["draft_id"])
    payload["editor_url"] = build_draft_editor_url(args.draft_id)
    return {"media": payload, "editor_url": payload["editor_url"]}


async def drafts_save_handler(args: DraftSaveArgs, context: ToolContext) -> dict[str, Any]:
    """Persist draft state; explicitly reject publish intent."""

    principal = _require_principal(context)
    if args.publish:
        raise forbidden("Publish is not supported via MCP. Publish on the website.")

    draft_id = _parse_uuid(args.draft_id, "draft_id")
    updates = _draft_update_payload(args)
    row = await _update_draft_row(
        draft_id=draft_id,
        user_email=principal.user_email,
        updates=updates,
    )
    if row is None:
        raise MCPError(code=-32004, message="Draft not found", http_status=404)

    draft = _serialize_draft_row(row)
    return {"saved": True, "draft": draft, "editor_url": draft["editor_url"]}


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
    if "model service unavailable" in message or "embedding extraction failed" in message:
        return "runtime_embedding_unavailable"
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
    draft_id: str,
    user_email: str,
) -> dict[str, Any]:
    from apps.ingestion.api.config import CombinedConfig
    from apps.ingestion.api.routes import upload_poster
    from apps.ingestion.core.combined_processor import CombinedProcessor

    db_pool = _require_pool()
    processor = CombinedProcessor(db_pool=db_pool, config=CombinedConfig())
    response = await upload_poster(
        file=primary_file,
        user_provided_urls=json.dumps(user_provided_urls) if user_provided_urls else None,
        location_hint=location_hint,
        venue_place_id=venue_place_id,
        extra_context=extra_context,
        ticketing_url=ticketing_url,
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
    run_id_str = str(run_id)

    raw_draft_id = run_row.get("draft_id")
    draft_id: UUID | None = raw_draft_id if isinstance(raw_draft_id, UUID) else None
    if draft_id is None and isinstance(raw_draft_id, str):
        try:
            draft_id = UUID(raw_draft_id)
        except ValueError:
            draft_id = None

    async def _persist_run_and_draft_state(
        *,
        run_status: str,
        draft_status: str,
        error_message: str | None,
        blockers: list[str],
    ) -> dict[str, Any] | None:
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
                    run_id=run_id_str,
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

    if poster_status in {POSTER_STATUS_ENRICHED, POSTER_STATUS_COMPILED}:
        updated = await _persist_run_and_draft_state(
            run_status=RUN_STATUS_COMPILED,
            draft_status=DRAFT_STATUS_READY,
            error_message=None,
            blockers=[],
        )
        return updated or run_row

    if poster_status == "failed":
        error_message = str(poster_state.get("failed_reason") or "Poster processing failed")
        updated = await _persist_run_and_draft_state(
            run_status=RUN_STATUS_FAILED,
            draft_status="failed",
            error_message=error_message,
            blockers=[],
        )
        return updated or run_row

    if poster_status == POSTER_STATUS_REJECTED:
        rejection_reason = str(poster_state.get("rejection_reason") or "Poster rejected")
        updated = await _persist_run_and_draft_state(
            run_status=RUN_STATUS_REJECTED,
            draft_status="failed",
            error_message=rejection_reason,
            blockers=["prepare_rejected"],
        )
        return updated or run_row

    return run_row


async def ingest_apply_draft_handler(
    args: IngestApplyDraftArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Run ingest for a caller-owned draft using Stage 0 + server pipeline."""

    principal = _require_principal(context)
    draft_id = _parse_uuid(args.draft_id, "draft_id")

    existing_run: dict[str, Any] | None = None
    if args.idempotency_key:
        existing_run = await _fetch_ingest_run_by_idempotency(
            draft_id=draft_id,
            owner_email=principal.user_email,
            idempotency_key=args.idempotency_key,
        )
        if existing_run:
            serialized_existing = _serialize_ingest_run_row(existing_run)
            existing_draft = await _fetch_draft_for_owner(
                draft_id=draft_id,
                user_email=principal.user_email,
            )
            readiness = {
                "publish_ready": False,
                "ready_for_review": False,
            }
            if existing_draft is not None:
                readiness = await _compute_draft_publishability(
                    draft_id=draft_id,
                    draft_payload=_serialize_draft_row(existing_draft),
                    user_email=principal.user_email,
                )
            return _build_ingest_response(
                run_payload=serialized_existing,
                editor_url=build_draft_editor_url(args.draft_id),
                publish_ready=bool(readiness.get("publish_ready")),
                idempotency_hit=True,
                quality_warnings=[],
                quality_failures=[],
                owner_review_url=build_draft_editor_url(args.draft_id),
            )

    draft_row = await _fetch_draft_for_owner(
        draft_id=draft_id,
        user_email=principal.user_email,
    )
    if draft_row is None:
        raise MCPError(code=-32004, message="Draft not found", http_status=404)

    run_row = await _create_ingest_run(
        draft_id=draft_id,
        owner_email=principal.user_email,
        idempotency_key=args.idempotency_key,
    )
    run_id = str(run_row["id"])
    run_uuid = UUID(run_id)
    editor_url = build_draft_editor_url(args.draft_id)

    directives_warnings = _build_directives_warnings(
        args.directives_version,
        prompt_receipts=args.prompt_receipts,
    )
    research_payload = args.stage0_payload.research_payload
    research_blockers = _build_research_blockers(research_payload)
    stage0_validation = _build_stage0_contract_validation(
        stage0_vision_result=args.stage0_payload.vision_result,
        stage0_media_provenance=args.stage0_payload.vision_media_provenance,
    )
    stage0_blockers = list(stage0_validation.get("blockers", []))
    request_warnings = _dedupe_strings(
        [*directives_warnings, *list(stage0_validation.get("warnings", []))]
    )
    blockers = _dedupe_strings([*research_blockers, *stage0_blockers])
    if blockers:
        updated = await _update_ingest_run(
            run_id=run_uuid,
            owner_email=principal.user_email,
            status=RUN_STATUS_FAILED,
            error_message="Invalid stage0_payload",
            blockers=blockers,
        )
        serialized = _serialize_ingest_run_row(updated or run_row)
        return _build_ingest_response(
            run_payload=serialized,
            editor_url=editor_url,
            publish_ready=False,
            idempotency_hit=False,
            quality_warnings=request_warnings,
        )

    location_hint = _coalesce_non_empty(
        research_payload.selection.location_hint,
        research_payload.ingestion_metadata.location_hint,
        draft_row.get("location_hint"),
    )
    venue_place_id = _coalesce_non_empty(
        research_payload.selection.venue_place_id,
        research_payload.ingestion_metadata.venue_place_id,
    )
    research_urls = _extract_research_urls(research_payload)
    ticketing_url = _coalesce_non_empty(
        research_payload.selection.ticketing_url,
        research_payload.ingestion_metadata.ticketing_url,
        draft_row.get("ticket_url"),
    )
    research_context = _build_research_context(research_payload)
    extra_context = _coalesce_non_empty(
        research_payload.selection.extra_context,
        research_payload.ingestion_metadata.extra_context,
        draft_row.get("extra_context"),
    )
    if extra_context:
        merged_extra_context = f"{extra_context}\n\n{research_context}"
    else:
        merged_extra_context = research_context

    try:
        media_rows = await _fetch_draft_media_rows(
            draft_id=draft_id,
            user_email=principal.user_email,
        )
        media_specs = _build_prepare_media_specs(media_rows=media_rows, draft_row=draft_row)
    except ValueError as exc:
        updated = await _update_ingest_run(
            run_id=run_uuid,
            owner_email=principal.user_email,
            status=RUN_STATUS_FAILED,
            error_message=str(exc),
            blockers=["invalid_media_items"],
        )
        await _save_draft_processing_state(
            draft_id=draft_id,
            user_email=principal.user_email,
            run_id=run_id,
            status="failed",
            error_message=str(exc),
        )
        serialized = _serialize_ingest_run_row(updated or run_row)
        return _build_ingest_response(
            run_payload=serialized,
            editor_url=editor_url,
            publish_ready=False,
            idempotency_hit=False,
            quality_warnings=request_warnings,
        )

    if not media_specs:
        updated = await _update_ingest_run(
            run_id=run_uuid,
            owner_email=principal.user_email,
            status=RUN_STATUS_FAILED,
            error_message="Draft has no primary media",
            blockers=["missing_primary_media"],
        )
        await _save_draft_processing_state(
            draft_id=draft_id,
            user_email=principal.user_email,
            run_id=run_id,
            status="failed",
            error_message="Draft has no primary media",
        )
        serialized = _serialize_ingest_run_row(updated or run_row)
        return _build_ingest_response(
            run_payload=serialized,
            editor_url=editor_url,
            publish_ready=False,
            idempotency_hit=False,
            quality_warnings=request_warnings,
        )

    try:
        upload_inputs = await _build_ingestion_upload_inputs(media_specs=media_specs)
    except Exception as exc:
        updated = await _update_ingest_run(
            run_id=run_uuid,
            owner_email=principal.user_email,
            status=RUN_STATUS_FAILED,
            error_message=f"Failed to load draft media: {exc}",
            blockers=["invalid_media_items"],
        )
        await _save_draft_processing_state(
            draft_id=draft_id,
            user_email=principal.user_email,
            run_id=run_id,
            status="failed",
            error_message=f"Failed to load draft media: {exc}",
        )
        serialized = _serialize_ingest_run_row(updated or run_row)
        return _build_ingest_response(
            run_payload=serialized,
            editor_url=editor_url,
            publish_ready=False,
            idempotency_hit=False,
            quality_warnings=request_warnings,
        )

    primary_file = upload_inputs.get("primary_file")
    if not isinstance(primary_file, UploadFile):
        updated = await _update_ingest_run(
            run_id=run_uuid,
            owner_email=principal.user_email,
            status=RUN_STATUS_FAILED,
            error_message="Draft has no primary media",
            blockers=["missing_primary_media"],
        )
        serialized = _serialize_ingest_run_row(updated or run_row)
        return _build_ingest_response(
            run_payload=serialized,
            editor_url=editor_url,
            publish_ready=False,
            idempotency_hit=False,
            quality_warnings=request_warnings,
        )

    await _update_ingest_run(
        run_id=run_uuid,
        owner_email=principal.user_email,
        status=RUN_STATUS_PROCESSING,
        blockers=[],
        error_message=None,
    )
    await _save_draft_processing_state(
        draft_id=draft_id,
        user_email=principal.user_email,
        run_id=run_id,
        status="processing",
        error_message=None,
    )

    stage0_quality_warnings = list(request_warnings)

    try:
        upload_result = await _invoke_ingestion_upload(
            primary_file=primary_file,
            additional_files=list(upload_inputs.get("additional_files") or []),
            primary_media_type=str(upload_inputs.get("primary_media_type") or "image"),
            primary_sort_order=int(upload_inputs.get("primary_sort_order") or 0),
            media_types_json=(
                str(upload_inputs["media_types_json"])
                if isinstance(upload_inputs.get("media_types_json"), str)
                else None
            ),
            media_order_json=(
                str(upload_inputs["media_order_json"])
                if isinstance(upload_inputs.get("media_order_json"), str)
                else None
            ),
            user_provided_urls=research_urls,
            location_hint=location_hint,
            venue_place_id=venue_place_id,
            extra_context=merged_extra_context,
            ticketing_url=ticketing_url,
            draft_id=args.draft_id,
            user_email=principal.user_email,
        )
    except HTTPException as exc:
        detail = str(exc.detail) if exc.detail is not None else "Upload handoff failed"
        blockers = _caller_blockers_for_ingestion_http_error(
            status_code=exc.status_code,
            detail=detail,
        )
        updated = await _update_ingest_run(
            run_id=run_uuid,
            owner_email=principal.user_email,
            status=RUN_STATUS_FAILED,
            error_message=detail,
            blockers=blockers,
        )
        await _save_draft_processing_state(
            draft_id=draft_id,
            user_email=principal.user_email,
            run_id=run_id,
            status="failed",
            error_message=detail,
        )
        serialized = _serialize_ingest_run_row(updated or run_row)
        return _build_ingest_response(
            run_payload=serialized,
            editor_url=editor_url,
            publish_ready=False,
            idempotency_hit=False,
            quality_warnings=stage0_quality_warnings,
        )
    except Exception as exc:
        logger.exception("Ingestion upload handoff failed for run_id=%s", run_id, exc_info=exc)
        error_message = f"Upload handoff failed: {exc}"
        updated = await _update_ingest_run(
            run_id=run_uuid,
            owner_email=principal.user_email,
            status=RUN_STATUS_FAILED,
            error_message=error_message,
            blockers=[],
        )
        await _save_draft_processing_state(
            draft_id=draft_id,
            user_email=principal.user_email,
            run_id=run_id,
            status="failed",
            error_message=error_message,
        )
        serialized = _serialize_ingest_run_row(updated or run_row)
        return _build_ingest_response(
            run_payload=serialized,
            editor_url=editor_url,
            publish_ready=False,
            idempotency_hit=False,
            quality_warnings=stage0_quality_warnings,
        )

    accepted = bool(upload_result.get("accepted"))
    is_duplicate = bool(upload_result.get("is_duplicate"))
    poster_id_raw = upload_result.get("poster_id")
    poster_id = (
        str(poster_id_raw).strip()
        if isinstance(poster_id_raw, (str, UUID)) and poster_id_raw
        else None
    )
    event_url = (
        str(upload_result.get("event_url")).strip()
        if isinstance(upload_result.get("event_url"), str)
        and str(upload_result.get("event_url")).strip()
        else (_event_url_for_poster(poster_id) if poster_id else None)
    )
    message = str(upload_result.get("message") or "").strip()

    if not accepted:
        error_message = message or "Ingestion upload rejected request"
        updated = await _update_ingest_run(
            run_id=run_uuid,
            owner_email=principal.user_email,
            status=RUN_STATUS_FAILED,
            error_message=error_message,
            blockers=[],
        )
        await _save_draft_processing_state(
            draft_id=draft_id,
            user_email=principal.user_email,
            run_id=run_id,
            status="failed",
            error_message=error_message,
        )
        serialized = _serialize_ingest_run_row(updated or run_row)
        return _build_ingest_response(
            run_payload=serialized,
            editor_url=editor_url,
            publish_ready=False,
            idempotency_hit=False,
            quality_warnings=stage0_quality_warnings,
        )

    if is_duplicate:
        duplicate_event_url = (
            str(upload_result.get("existing_event_url")).strip()
            if isinstance(upload_result.get("existing_event_url"), str)
            and str(upload_result.get("existing_event_url")).strip()
            else event_url
        )
        duplicate_message = message or "Duplicate poster detected"
        updated = await _update_ingest_run(
            run_id=run_uuid,
            owner_email=principal.user_email,
            status=RUN_STATUS_DUPLICATE,
            poster_id=poster_id,
            event_url=duplicate_event_url,
            error_message=duplicate_message,
            blockers=[],
        )
        await _save_draft_processing_state(
            draft_id=draft_id,
            user_email=principal.user_email,
            run_id=run_id,
            status="failed",
            poster_id=poster_id,
            event_url=duplicate_event_url,
            error_message=duplicate_message,
        )
        serialized = _serialize_ingest_run_row(updated or run_row)
        return _build_ingest_response(
            run_payload=serialized,
            editor_url=editor_url,
            publish_ready=False,
            idempotency_hit=False,
            quality_warnings=stage0_quality_warnings,
        )

    if not poster_id:
        updated = await _update_ingest_run(
            run_id=run_uuid,
            owner_email=principal.user_email,
            status=RUN_STATUS_FAILED,
            error_message="Ingestion upload did not return poster_id",
            blockers=[],
        )
        await _save_draft_processing_state(
            draft_id=draft_id,
            user_email=principal.user_email,
            run_id=run_id,
            status="failed",
            error_message="Ingestion upload did not return poster_id",
        )
        serialized = _serialize_ingest_run_row(updated or run_row)
        return _build_ingest_response(
            run_payload=serialized,
            editor_url=editor_url,
            publish_ready=False,
            idempotency_hit=False,
            quality_warnings=stage0_quality_warnings,
        )

    updated = await _update_ingest_run(
        run_id=run_uuid,
        owner_email=principal.user_email,
        status=RUN_STATUS_PROCESSING,
        poster_id=poster_id,
        event_url=event_url,
        blockers=[],
    )
    await _save_draft_processing_state(
        draft_id=draft_id,
        user_email=principal.user_email,
        run_id=run_id,
        status="processing",
        poster_id=poster_id,
        event_url=event_url,
        error_message=None,
    )
    synced_row = await _sync_processing_run_from_poster_state(
        run_row=updated or run_row,
        owner_email=principal.user_email,
    )
    serialized = _serialize_ingest_run_row(synced_row)
    draft = _serialize_draft_row(
        await _fetch_draft_for_owner(
            draft_id=draft_id,
            user_email=principal.user_email,
        )
        or draft_row
    )
    readiness = await _compute_draft_publishability(
        draft_id=draft_id,
        draft_payload=draft,
        user_email=principal.user_email,
    )
    return _build_ingest_response(
        run_payload=serialized,
        editor_url=editor_url,
        publish_ready=bool(readiness.get("publish_ready")),
        idempotency_hit=False,
        quality_warnings=stage0_quality_warnings,
        quality_failures=[],
        owner_review_url=build_draft_editor_url(args.draft_id),
    )


async def ingest_get_run_status_handler(
    args: IngestGetRunStatusArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Fetch durable ingest run status for the caller."""

    principal = _require_principal(context)
    run_id = _parse_uuid(args.run_id, "run_id")
    row = await _fetch_ingest_run_for_owner(
        run_id=run_id,
        owner_email=principal.user_email,
    )
    if row is None:
        raise MCPError(code=-32004, message="Ingest run not found", http_status=404)
    row = await _sync_processing_run_from_poster_state(
        run_row=row,
        owner_email=principal.user_email,
    )

    serialized = _serialize_ingest_run_row(row)
    draft_id = serialized.get("draft_id")
    publish_ready = False
    draft_payload: dict[str, Any] | None = None
    if isinstance(draft_id, str):
        draft_uuid = _parse_uuid(draft_id, "draft_id")
        draft_row = await _fetch_draft_for_owner(
            draft_id=draft_uuid,
            user_email=principal.user_email,
        )
        if draft_row is not None:
            draft_payload = _serialize_draft_row(draft_row)
            readiness = await _compute_draft_publishability(
                draft_id=draft_uuid,
                draft_payload=draft_payload,
                user_email=principal.user_email,
            )
            publish_ready = bool(readiness.get("publish_ready"))

    response = _build_ingest_response(
        run_payload=serialized,
        editor_url=build_draft_editor_url(draft_id) if isinstance(draft_id, str) else None,
        publish_ready=publish_ready,
        idempotency_hit=False,
    )
    response["created_at"] = serialized.get("created_at")
    response["updated_at"] = serialized.get("updated_at")
    if draft_payload is not None:
        response["draft_status"] = draft_payload.get("status")
    return response


async def links_open_handler(args: LinksOpenArgs, _context: ToolContext) -> dict[str, Any]:
    """Validate URL and return a safe navigable URL."""

    if args.url.startswith("/"):
        return {"url": to_absolute_url(args.url), "source": "relative"}

    try:
        safe_url = validate_url_safe(args.url)
    except URLValidationError as exc:
        raise invalid_params(str(exc)) from exc
    return {"url": safe_url, "source": "external"}
