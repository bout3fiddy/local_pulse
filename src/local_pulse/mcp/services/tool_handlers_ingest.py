"""Ingest handlers for MCP."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any
from uuid import UUID

from fastapi import HTTPException, UploadFile

from local_pulse.mcp.protocol.errors import MCPError
from local_pulse.mcp.services import tool_handlers as _tool_handlers_module
from local_pulse.mcp.services.tool_handlers import (
    RUN_STATUS_DUPLICATE,
    RUN_STATUS_FAILED,
    RUN_STATUS_PROCESSING,
    IngestionUploadInputs,
    _build_apply_fix_suggestions,
    _build_dedupe_venue_city_hint,
    _build_directives_warnings,
    _build_ingest_response,
    _build_ingestion_upload_inputs,
    _build_prepare_media_specs,
    _build_research_blockers,
    _build_research_context,
    _build_stage0_contract_validation,
    _cached_ingest_directives_payload,
    _caller_blockers_for_ingestion_http_error,
    _coalesce_non_empty,
    _compute_draft_publishability,
    _create_ingest_run,
    _dedupe_strings,
    _event_url_for_poster,
    _extract_research_urls,
    _extract_stage0_dedupe_hints,
    _fetch_draft_for_owner,
    _fetch_draft_media_rows,
    _fetch_ingest_run_by_idempotency,
    _fetch_ingest_run_for_owner,
    _invoke_ingestion_upload,
    _parse_uuid,
    _persist_ingest_run_and_draft_state,
    _require_principal,
    _serialize_draft_row,
    _serialize_ingest_run_row,
    _sync_processing_run_from_poster_state,
    _validate_vision_result_contract,
    logger,
)
from local_pulse.mcp.services.url_builder import build_draft_editor_url
from local_pulse.mcp.tools.registry import ToolContext
from local_pulse.mcp.tools.schemas import (
    IngestApplyDraftArgs,
    IngestGetDirectivesArgs,
    IngestGetRunStatusArgs,
    IngestValidateApplyRequestArgs,
    IngestValidateVisionResultArgs,
)
from local_pulse.public_runtime.services.seo_url_service import to_absolute_url

_TOOL_HANDLER_EXPORTS = (
    "IngestionUploadInputs",
    "RUN_STATUS_DUPLICATE",
    "RUN_STATUS_FAILED",
    "RUN_STATUS_PROCESSING",
    "_build_apply_fix_suggestions",
    "_build_dedupe_venue_city_hint",
    "_build_directives_warnings",
    "_build_ingest_response",
    "_build_ingestion_upload_inputs",
    "_build_prepare_media_specs",
    "_build_research_blockers",
    "_build_research_context",
    "_build_stage0_contract_validation",
    "_cached_ingest_directives_payload",
    "_caller_blockers_for_ingestion_http_error",
    "_coalesce_non_empty",
    "_compute_draft_publishability",
    "_create_ingest_run",
    "_dedupe_strings",
    "_event_url_for_poster",
    "_extract_research_urls",
    "_extract_stage0_dedupe_hints",
    "_fetch_draft_for_owner",
    "_fetch_draft_media_rows",
    "_fetch_ingest_run_by_idempotency",
    "_fetch_ingest_run_for_owner",
    "_invoke_ingestion_upload",
    "_parse_uuid",
    "_persist_ingest_run_and_draft_state",
    "_raise_mapped_ingest_schema_error",
    "_require_pool",
    "_require_principal",
    "_save_draft_processing_state",
    "_serialize_draft_row",
    "_serialize_ingest_run_row",
    "_sync_processing_run_from_poster_state",
    "_update_ingest_run",
    "_validate_vision_result_contract",
    "logger",
)


def _refresh_tool_handler_bindings() -> None:
    """Refresh helper bindings so test monkeypatches on tool_handlers remain effective."""

    namespace = globals()
    for name in _TOOL_HANDLER_EXPORTS:
        namespace[name] = getattr(_tool_handlers_module, name)


@dataclass(frozen=True)
class Stage0ApplyPhase:
    """Derived Stage 0 validation and metadata used by apply-draft phases."""

    blockers: list[str]
    request_warnings: list[str]
    normalized_vision_result: dict[str, Any]
    research_urls: list[str]
    location_hint: str | None
    venue_place_id: str | None
    ticketing_url: str | None
    merged_extra_context: str


@dataclass(frozen=True)
class MediaUploadPhase:
    """Prepared draft media payload required by upload handoff."""

    primary_file: UploadFile
    upload_inputs: IngestionUploadInputs


@dataclass(frozen=True)
class UploadResultSummary:
    """Normalized upload handoff result for final response phase."""

    accepted: bool
    is_duplicate: bool
    poster_id: str | None
    event_url: str | None
    duplicate_event_url: str | None
    message: str


class MediaPreparationError(Exception):
    """Raised when draft media cannot be materialized for upload handoff."""

    def __init__(self, error_message: str, blockers: list[str]) -> None:
        super().__init__(error_message)
        self.error_message = error_message
        self.blockers = blockers


async def _resolve_idempotent_apply_response(
    *,
    args: IngestApplyDraftArgs,
    draft_id: UUID,
    owner_email: str,
) -> dict[str, Any] | None:
    if not args.idempotency_key:
        return None

    existing_run = await _fetch_ingest_run_by_idempotency(
        draft_id=draft_id,
        owner_email=owner_email,
        idempotency_key=args.idempotency_key,
    )
    if existing_run is None:
        return None

    serialized_existing = _serialize_ingest_run_row(existing_run)
    existing_draft = await _fetch_draft_for_owner(
        draft_id=draft_id,
        user_email=owner_email,
    )
    readiness = {
        "publish_ready": False,
        "ready_for_review": False,
    }
    if existing_draft is not None:
        readiness = await _compute_draft_publishability(
            draft_id=draft_id,
            draft_payload=_serialize_draft_row(existing_draft),
            user_email=owner_email,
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


def _build_stage0_apply_phase(
    *,
    args: IngestApplyDraftArgs,
    draft_row: dict[str, Any],
) -> Stage0ApplyPhase:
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
    merged_extra_context = (
        f"{extra_context}\n\n{research_context}" if extra_context else research_context
    )
    normalized_vision_result = stage0_validation.get("normalized_vision_result", {})
    if not isinstance(normalized_vision_result, dict):
        normalized_vision_result = {}

    return Stage0ApplyPhase(
        blockers=blockers,
        request_warnings=request_warnings,
        normalized_vision_result=normalized_vision_result,
        research_urls=research_urls,
        location_hint=location_hint,
        venue_place_id=venue_place_id,
        ticketing_url=ticketing_url,
        merged_extra_context=merged_extra_context,
    )


async def _prepare_media_upload_phase(
    *,
    draft_id: UUID,
    owner_email: str,
    draft_row: dict[str, Any],
) -> MediaUploadPhase:
    try:
        media_rows = await _fetch_draft_media_rows(
            draft_id=draft_id,
            user_email=owner_email,
        )
        media_specs = _build_prepare_media_specs(media_rows=media_rows, draft_row=draft_row)
    except ValueError as exc:
        raise MediaPreparationError(
            error_message=str(exc),
            blockers=["invalid_media_items"],
        ) from exc

    if not media_specs:
        raise MediaPreparationError(
            error_message="Draft has no primary media",
            blockers=["missing_primary_media"],
        )

    try:
        upload_inputs = await _build_ingestion_upload_inputs(media_specs=media_specs)
    except Exception as exc:
        raise MediaPreparationError(
            error_message=f"Failed to load draft media: {exc}",
            blockers=["invalid_media_items"],
        ) from exc

    primary_file = upload_inputs.primary_file
    if not isinstance(primary_file, UploadFile):
        raise MediaPreparationError(
            error_message="Draft has no primary media",
            blockers=["missing_primary_media"],
        )
    return MediaUploadPhase(
        primary_file=primary_file,
        upload_inputs=upload_inputs,
    )


def _summarize_upload_result(upload_result: dict[str, Any]) -> UploadResultSummary:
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
    duplicate_event_url = (
        str(upload_result.get("existing_event_url")).strip()
        if isinstance(upload_result.get("existing_event_url"), str)
        and str(upload_result.get("existing_event_url")).strip()
        else event_url
    )
    message = str(upload_result.get("message") or "").strip()
    return UploadResultSummary(
        accepted=accepted,
        is_duplicate=is_duplicate,
        poster_id=poster_id,
        event_url=event_url,
        duplicate_event_url=duplicate_event_url,
        message=message,
    )


async def _finalize_successful_upload_response(
    *,
    draft_id: UUID,
    owner_email: str,
    run_row: dict[str, Any],
    draft_row: dict[str, Any],
    args: IngestApplyDraftArgs,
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
    synced_row = await _sync_processing_run_from_poster_state(
        run_row=updated or run_row,
        owner_email=owner_email,
    )
    serialized = _serialize_ingest_run_row(synced_row)
    draft = _serialize_draft_row(
        await _fetch_draft_for_owner(
            draft_id=draft_id,
            user_email=owner_email,
        )
        or draft_row
    )
    readiness = await _compute_draft_publishability(
        draft_id=draft_id,
        draft_payload=draft,
        user_email=owner_email,
    )
    return _build_ingest_response(
        run_payload=serialized,
        editor_url=editor_url,
        publish_ready=bool(readiness.get("publish_ready")),
        idempotency_hit=False,
        quality_warnings=quality_warnings,
        quality_failures=[],
        owner_review_url=build_draft_editor_url(args.draft_id),
    )


async def ingest_get_directives_handler(
    _args: IngestGetDirectivesArgs,
    _context: ToolContext,
) -> dict[str, Any]:
    """Return versioned ingest directives for external callers."""

    _refresh_tool_handler_bindings()
    payload = dict(_cached_ingest_directives_payload())
    payload["links"] = {
        "onboarding_url": to_absolute_url("/mcp-api"),
        "website_url": to_absolute_url("/"),
    }
    return payload


async def ingest_validate_vision_result_handler(
    args: IngestValidateVisionResultArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Validate caller-supplied vision result + provenance deterministically."""

    _refresh_tool_handler_bindings()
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

    _refresh_tool_handler_bindings()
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


async def ingest_apply_draft_handler(
    args: IngestApplyDraftArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Run ingest for a caller-owned draft using Stage 0 + server pipeline."""

    _refresh_tool_handler_bindings()
    principal = _require_principal(context)
    draft_id = _parse_uuid(args.draft_id, "draft_id")

    idempotent_response = await _resolve_idempotent_apply_response(
        args=args,
        draft_id=draft_id,
        owner_email=principal.user_email,
    )
    if idempotent_response is not None:
        return idempotent_response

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

    async def _persist_run_and_draft_state(
        *,
        run_status: str,
        draft_status: str,
        error_message: str | None,
        blockers: list[str],
        poster_id: str | None = None,
        event_url: str | None = None,
    ) -> dict[str, Any] | None:
        return await _persist_ingest_run_and_draft_state(
            run_id=run_uuid,
            owner_email=principal.user_email,
            run_status=run_status,
            draft_status=draft_status,
            error_message=error_message,
            blockers=blockers,
            poster_id=poster_id,
            event_url=event_url,
            draft_id=draft_id,
        )

    async def _failed_response(
        *,
        error_message: str,
        blockers: list[str],
        quality_warnings: list[str],
        run_status: str = RUN_STATUS_FAILED,
        poster_id: str | None = None,
        event_url: str | None = None,
    ) -> dict[str, Any]:
        updated = await _persist_run_and_draft_state(
            run_status=run_status,
            draft_status="failed",
            error_message=error_message,
            blockers=blockers,
            poster_id=poster_id,
            event_url=event_url,
        )
        serialized = _serialize_ingest_run_row(updated or run_row)
        return _build_ingest_response(
            run_payload=serialized,
            editor_url=editor_url,
            publish_ready=False,
            idempotency_hit=False,
            quality_warnings=quality_warnings,
        )

    stage0_phase = _build_stage0_apply_phase(
        args=args,
        draft_row=draft_row,
    )
    if stage0_phase.blockers:
        return await _failed_response(
            error_message="Invalid stage0_payload",
            blockers=stage0_phase.blockers,
            quality_warnings=stage0_phase.request_warnings,
        )

    try:
        media_phase = await _prepare_media_upload_phase(
            draft_id=draft_id,
            owner_email=principal.user_email,
            draft_row=draft_row,
        )
    except MediaPreparationError as exc:
        return await _failed_response(
            error_message=exc.error_message,
            blockers=exc.blockers,
            quality_warnings=stage0_phase.request_warnings,
        )

    await _persist_run_and_draft_state(
        run_status=RUN_STATUS_PROCESSING,
        draft_status="processing",
        error_message=None,
        blockers=[],
    )

    stage0_quality_warnings = list(stage0_phase.request_warnings)
    dedupe_hints = _extract_stage0_dedupe_hints(
        stage0_phase.normalized_vision_result,
    )
    dedupe_venue_city = _build_dedupe_venue_city_hint(
        stage0_venue_city=dedupe_hints.get("venue_city"),
        location_hint=stage0_phase.location_hint,
    )

    try:
        upload_result = await _invoke_ingestion_upload(
            primary_file=media_phase.primary_file,
            additional_files=list(media_phase.upload_inputs.additional_files),
            primary_media_type=str(media_phase.upload_inputs.primary_media_type or "image"),
            primary_sort_order=int(media_phase.upload_inputs.primary_sort_order or 0),
            media_types_json=media_phase.upload_inputs.media_types_json,
            media_order_json=media_phase.upload_inputs.media_order_json,
            user_provided_urls=stage0_phase.research_urls,
            location_hint=stage0_phase.location_hint,
            venue_place_id=stage0_phase.venue_place_id,
            extra_context=stage0_phase.merged_extra_context,
            ticketing_url=stage0_phase.ticketing_url,
            event_title=dedupe_hints.get("event_title"),
            event_datetime=dedupe_hints.get("event_datetime"),
            venue_name=dedupe_hints.get("venue_name"),
            venue_city=dedupe_venue_city,
            draft_id=args.draft_id,
            user_email=principal.user_email,
        )
    except HTTPException as exc:
        detail = str(exc.detail) if exc.detail is not None else "Upload handoff failed"
        blockers = _caller_blockers_for_ingestion_http_error(
            status_code=exc.status_code,
            detail=detail,
        )
        return await _failed_response(
            error_message=detail,
            blockers=blockers,
            quality_warnings=stage0_quality_warnings,
        )
    except Exception as exc:
        logger.exception("Ingestion upload handoff failed for run_id=%s", run_id, exc_info=exc)
        return await _failed_response(
            error_message=f"Upload handoff failed: {exc}",
            blockers=[],
            quality_warnings=stage0_quality_warnings,
        )

    upload_summary = _summarize_upload_result(upload_result)
    if not upload_summary.accepted:
        return await _failed_response(
            error_message=upload_summary.message or "Ingestion upload rejected request",
            blockers=[],
            quality_warnings=stage0_quality_warnings,
        )

    if upload_summary.is_duplicate:
        return await _failed_response(
            run_status=RUN_STATUS_DUPLICATE,
            error_message=upload_summary.message or "Duplicate poster detected",
            blockers=[],
            poster_id=upload_summary.poster_id,
            event_url=upload_summary.duplicate_event_url,
            quality_warnings=stage0_quality_warnings,
        )

    if not upload_summary.poster_id:
        return await _failed_response(
            error_message="Ingestion upload did not return poster_id",
            blockers=[],
            quality_warnings=stage0_quality_warnings,
        )

    return await _finalize_successful_upload_response(
        draft_id=draft_id,
        owner_email=principal.user_email,
        run_row=run_row,
        draft_row=draft_row,
        args=args,
        poster_id=upload_summary.poster_id,
        event_url=upload_summary.event_url,
        quality_warnings=stage0_quality_warnings,
        persist_run_and_draft_state=_persist_run_and_draft_state,
        editor_url=editor_url,
    )


async def ingest_get_run_status_handler(
    args: IngestGetRunStatusArgs,
    context: ToolContext,
) -> dict[str, Any]:
    """Fetch durable ingest run status for the caller."""

    _refresh_tool_handler_bindings()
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
