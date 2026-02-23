"""Ingest handlers for MCP."""

from __future__ import annotations

from hashlib import md5
from typing import Any
from uuid import UUID

from fastapi import HTTPException, UploadFile

from apps.frontend.services.seo_url_service import to_absolute_url
from apps.ingestion.core.embedding_service import EmbeddingService, EmbeddingServiceConfig
from apps.mcp.protocol.errors import MCPError, invalid_params
from apps.mcp.services.tool_handlers import (
    RUN_STATUS_DUPLICATE,
    RUN_STATUS_FAILED,
    RUN_STATUS_PROCESSING,
    _build_apply_fix_suggestions,
    _build_directives_warnings,
    _build_embedding_patch_payload,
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
    _download_draft_media_bytes,
    _event_url_for_poster,
    _extract_research_urls,
    _fetch_draft_for_owner,
    _fetch_draft_media_rows,
    _fetch_ingest_run_by_idempotency,
    _fetch_ingest_run_for_owner,
    _invoke_ingestion_upload,
    _parse_uuid,
    _raise_mapped_ingest_schema_error,
    _require_pool,
    _require_principal,
    _resolve_embedding_source_path,
    _save_draft_processing_state,
    _serialize_draft_row,
    _serialize_ingest_run_row,
    _sync_processing_run_from_poster_state,
    _update_ingest_run,
    _validate_vision_result_contract,
    logger,
)
from apps.mcp.services.url_builder import build_draft_editor_url
from apps.mcp.tools.registry import ToolContext
from apps.mcp.tools.schemas import (
    IngestApplyDraftArgs,
    IngestGenerateEmbeddingArgs,
    IngestGetDirectivesArgs,
    IngestGetRunStatusArgs,
    IngestValidateApplyRequestArgs,
    IngestValidateVisionResultArgs,
)
from apps.shared.settings import settings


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

    async def _persist_run_and_draft_state(
        *,
        run_status: str,
        draft_status: str,
        error_message: str | None,
        blockers: list[str],
        poster_id: str | None = None,
        event_url: str | None = None,
    ) -> dict[str, Any] | None:
        pool = _require_pool()
        try:
            async with pool.acquire() as conn, conn.transaction():
                updated_row = await _update_ingest_run(
                    run_id=run_uuid,
                    owner_email=principal.user_email,
                    status=run_status,
                    poster_id=poster_id,
                    event_url=event_url,
                    error_message=error_message,
                    blockers=blockers,
                    conn=conn,
                )
                await _save_draft_processing_state(
                    draft_id=draft_id,
                    user_email=principal.user_email,
                    run_id=run_id,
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
        updated = await _persist_run_and_draft_state(
            run_status=RUN_STATUS_FAILED,
            draft_status="failed",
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
        updated = await _persist_run_and_draft_state(
            run_status=RUN_STATUS_FAILED,
            draft_status="failed",
            error_message=str(exc),
            blockers=["invalid_media_items"],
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
        updated = await _persist_run_and_draft_state(
            run_status=RUN_STATUS_FAILED,
            draft_status="failed",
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

    try:
        upload_inputs = await _build_ingestion_upload_inputs(media_specs=media_specs)
    except Exception as exc:
        updated = await _persist_run_and_draft_state(
            run_status=RUN_STATUS_FAILED,
            draft_status="failed",
            error_message=f"Failed to load draft media: {exc}",
            blockers=["invalid_media_items"],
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
        updated = await _persist_run_and_draft_state(
            run_status=RUN_STATUS_FAILED,
            draft_status="failed",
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

    await _persist_run_and_draft_state(
        run_status=RUN_STATUS_PROCESSING,
        draft_status="processing",
        error_message=None,
        blockers=[],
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
        updated = await _persist_run_and_draft_state(
            run_status=RUN_STATUS_FAILED,
            draft_status="failed",
            error_message=detail,
            blockers=blockers,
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
        updated = await _persist_run_and_draft_state(
            run_status=RUN_STATUS_FAILED,
            draft_status="failed",
            error_message=error_message,
            blockers=[],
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
        updated = await _persist_run_and_draft_state(
            run_status=RUN_STATUS_FAILED,
            draft_status="failed",
            error_message=error_message,
            blockers=[],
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
        updated = await _persist_run_and_draft_state(
            run_status=RUN_STATUS_DUPLICATE,
            draft_status="failed",
            error_message=duplicate_message,
            blockers=[],
            poster_id=poster_id,
            event_url=duplicate_event_url,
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
        updated = await _persist_run_and_draft_state(
            run_status=RUN_STATUS_FAILED,
            draft_status="failed",
            error_message="Ingestion upload did not return poster_id",
            blockers=[],
        )
        serialized = _serialize_ingest_run_row(updated or run_row)
        return _build_ingest_response(
            run_payload=serialized,
            editor_url=editor_url,
            publish_ready=False,
            idempotency_hit=False,
            quality_warnings=stage0_quality_warnings,
        )

    updated = await _persist_run_and_draft_state(
        run_status=RUN_STATUS_PROCESSING,
        draft_status="processing",
        error_message=None,
        blockers=[],
        poster_id=poster_id,
        event_url=event_url,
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
