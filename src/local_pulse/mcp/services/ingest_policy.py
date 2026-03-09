"""Pure ingest policy: directives, stage-0 validation, response mapping.

Contains no I/O or SQL -- only deterministic validation and payload building.
"""

import logging
from datetime import datetime
from functools import lru_cache
from hashlib import sha256
from typing import Any

from local_pulse.mcp.repositories.ingest_run_repository import (
    RUN_STATUS_FAILED,
)
from local_pulse.mcp.tools.schemas import (
    RESEARCH_PAYLOAD_SCHEMA_VERSION,
    PromptReceiptArgs,
    ResearchPayloadArgs,
    VisionMediaProvenanceArgs,
)
from local_pulse.shared.entity_limits import MAX_VENUE_NAME_LENGTH
from local_pulse.shared.url_validator import URLValidationError, validate_url_safe

logger = logging.getLogger(__name__)

INGEST_DIRECTIVES_VERSION = "2026-02-19.1"
INGEST_DIRECTIVES_UPDATED_AT = "2026-02-19T00:00:00Z"
INGEST_DIRECTIVES_FIRST_CALL = "lp.ingest.get_directives"
HTTP_STATUS_BAD_REQUEST = 400


# ---------------------------------------------------------------------------
# Generic helpers
# ---------------------------------------------------------------------------


def dedupe_strings(values: list[str]) -> list[str]:
    seen: set[str] = set()
    deduped: list[str] = []
    for value in values:
        if value in seen:
            continue
        seen.add(value)
        deduped.append(value)
    return deduped


def coalesce_non_empty(*values: str | None) -> str | None:
    for value in values:
        if isinstance(value, str):
            stripped = value.strip()
            if stripped:
                return stripped
    return None


def primary_blocking_reason(blockers: list[str]) -> str | None:
    return blockers[0] if blockers else None


# ---------------------------------------------------------------------------
# Research payload helpers
# ---------------------------------------------------------------------------


def build_research_context(payload: ResearchPayloadArgs) -> str:
    snippets: list[str] = []
    for source in payload.sources:
        snippets.extend(source.evidence_snippets)
    joined_snippets = " | ".join(dedupe_strings(snippets))
    return (
        "Research payload (caller-supplied): "
        f"event_page_url={payload.selection.event_page_url}; "
        f"location_hint={payload.selection.location_hint or ''}; "
        f"ticketing_url={payload.selection.ticketing_url or ''}; "
        f"evidence={joined_snippets[:1200]}"
    )


def extract_research_urls(payload: ResearchPayloadArgs) -> list[str]:
    urls = [source.url for source in payload.sources]
    urls.append(payload.selection.event_page_url)
    if payload.selection.ticketing_url:
        urls.append(payload.selection.ticketing_url)
    if payload.ingestion_metadata.ticketing_url:
        urls.append(payload.ingestion_metadata.ticketing_url)
    urls.extend(payload.ingestion_metadata.user_provided_urls)
    return dedupe_strings(urls)


def build_research_blockers(payload: ResearchPayloadArgs) -> list[str]:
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
    return dedupe_strings(blockers)


# ---------------------------------------------------------------------------
# Directives / versioning
# ---------------------------------------------------------------------------


def recommended_ingest_sequence() -> list[str]:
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


def ingest_done_criteria() -> list[str]:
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
    prompt_bundle = cached_ingest_directives_payload().get("prompt_bundle")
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


@lru_cache(maxsize=1)
def cached_ingest_directives_payload() -> dict[str, Any]:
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
        "recommended_sequence": recommended_ingest_sequence(),
        "done_criteria": ingest_done_criteria(),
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


def build_directives_blockers(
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
    return dedupe_strings(blockers)


def build_directives_warnings(
    directives_version: str | None,
    *,
    prompt_receipts: list[PromptReceiptArgs] | None = None,
) -> list[str]:
    return build_directives_blockers(
        directives_version,
        prompt_receipts=prompt_receipts,
        require_prompt_receipts=True,
    )


# ---------------------------------------------------------------------------
# Vision result contract validation
# ---------------------------------------------------------------------------


def normalize_vision_provenance(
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


def validate_vision_result_contract(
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

    accepted_media_sources = normalize_vision_provenance(media_provenance)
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
        "blockers": dedupe_strings(blockers),
        "warnings": dedupe_strings(warnings),
        "required_fixes": dedupe_strings(required_fixes),
        "accepted_media_sources": accepted_media_sources,
    }


def build_stage0_contract_validation(
    *,
    stage0_vision_result: dict[str, Any],
    stage0_media_provenance: list[VisionMediaProvenanceArgs],
) -> dict[str, Any]:
    return validate_vision_result_contract(
        vision_result=stage0_vision_result,
        media_provenance=stage0_media_provenance,
        strict_mode=True,
    )


# ---------------------------------------------------------------------------
# Stage-0 dedupe hints
# ---------------------------------------------------------------------------


def _normalize_iso_datetime_hint(value: str | None) -> str | None:
    candidate = coalesce_non_empty(value)
    if candidate is None:
        return None

    iso_candidate = candidate[:-1] + "+00:00" if candidate.endswith("Z") else candidate
    try:
        datetime.fromisoformat(iso_candidate)
    except ValueError:
        logger.info("Dropping non-ISO stage0 event_datetime hint", extra={"value": candidate})
        return None
    return candidate


def extract_stage0_dedupe_hints(vision_result: dict[str, Any]) -> dict[str, str | None]:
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

    event_title = coalesce_non_empty(
        str(first_event.get("title") or "").strip() or None,
        str(first_event.get("event_title") or "").strip() or None,
    )
    event_datetime_raw = coalesce_non_empty(
        str(first_event.get("datetime") or "").strip() or None,
        str(first_event.get("event_datetime") or "").strip() or None,
    )
    event_datetime = _normalize_iso_datetime_hint(event_datetime_raw)
    venue_name = coalesce_non_empty(
        str(first_event.get("venue_name") or "").strip() or None,
        str(first_event.get("venue") or "").strip() or None,
        str(first_event.get("location") or "").strip() or None,
    )
    venue_city = coalesce_non_empty(
        str(first_event.get("venue_city") or "").strip() or None,
        str(first_event.get("city") or "").strip() or None,
    )
    return {
        "event_title": event_title,
        "event_datetime": event_datetime,
        "venue_name": venue_name,
        "venue_city": venue_city,
    }


def build_dedupe_venue_city_hint(
    *,
    stage0_venue_city: str | None,
    location_hint: str | None,
) -> str | None:
    """Build a venue city hint that remains valid for UploadRequest constraints."""
    venue_city = coalesce_non_empty(stage0_venue_city, location_hint)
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


# ---------------------------------------------------------------------------
# Response mapping
# ---------------------------------------------------------------------------


def build_apply_fix_suggestions(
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
    return dedupe_strings(suggestions)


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


def build_ingest_response(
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
        "blocking_reason": primary_blocking_reason(blockers),
        "blockers": blockers,
        "editor_url": editor_url,
        "owner_review_url": owner_review_url or editor_url,
        "terminal": run_payload.get("terminal"),
        "idempotency_hit": idempotency_hit,
        "quality_warnings": quality_warnings or [],
        "quality_failures": quality_failures or [],
    }


def caller_blockers_for_ingestion_http_error(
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
