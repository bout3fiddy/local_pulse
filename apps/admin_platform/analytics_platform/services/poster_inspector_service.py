"""Poster Inspector service for browsing and inspecting poster data."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

import asyncpg

from apps.admin_platform.models import (
    PosterCompiledOutput,
    PosterContextDocument,
    PosterDetailResponse,
    PosterListItem,
    PosterListResponse,
    PosterUserInputs,
)


class PosterInspectorService:
    """Service for querying poster data for admin inspection."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def list_posters(
        self,
        page: int = 1,
        page_size: int = 20,
        status: str | None = None,
        search: str | None = None,
        sort_by: str = "created_at",
        sort_order: str = "desc",
    ) -> PosterListResponse:
        """Fetch paginated list of posters with optional filtering."""
        # Validate sort parameters to prevent SQL injection
        allowed_sort_columns = {"created_at", "status", "vision_status", "uploaded_by"}
        if sort_by not in allowed_sort_columns:
            sort_by = "created_at"
        sort_order = sort_order.lower()
        if sort_order not in ("asc", "desc"):
            sort_order = "desc"

        offset = (page - 1) * page_size

        status_filter = status if status and status != "all" else None
        search_filter = f"%{search}%" if search else None
        params: list[Any] = [status_filter, search_filter]

        # Count query
        count_query = """
            SELECT COUNT(*) FROM posters p
            WHERE ($1::text IS NULL OR p.status = $1)
              AND (
                $2::text IS NULL
                OR p.poster_id::text ILIKE $2
                OR p.uploaded_by ILIKE $2
                OR p.extracted_text ILIKE $2
              )
        """

        # List query
        list_query = """
            SELECT
                p.poster_id,
                p.uploaded_by as user_email,
                p.status,
                p.vision_status,
                p.created_at,
                p.file_path
            FROM posters p
            WHERE ($1::text IS NULL OR p.status = $1)
              AND (
                $2::text IS NULL
                OR p.poster_id::text ILIKE $2
                OR p.uploaded_by ILIKE $2
                OR p.extracted_text ILIKE $2
              )
            ORDER BY
              CASE WHEN $3 = 'created_at' AND $4 = 'asc' THEN p.created_at END ASC,
              CASE WHEN $3 = 'created_at' AND $4 = 'desc' THEN p.created_at END DESC,
              CASE WHEN $3 = 'status' AND $4 = 'asc' THEN p.status END ASC,
              CASE WHEN $3 = 'status' AND $4 = 'desc' THEN p.status END DESC,
              CASE WHEN $3 = 'vision_status' AND $4 = 'asc' THEN p.vision_status END ASC,
              CASE WHEN $3 = 'vision_status' AND $4 = 'desc' THEN p.vision_status END DESC,
              CASE WHEN $3 = 'uploaded_by' AND $4 = 'asc' THEN p.uploaded_by END ASC,
              CASE WHEN $3 = 'uploaded_by' AND $4 = 'desc' THEN p.uploaded_by END DESC
            LIMIT $5 OFFSET $6
        """
        params.extend([sort_by, sort_order, page_size, offset])

        async with self._pool.acquire() as conn:
            total = await conn.fetchval(count_query, *params[:2]) or 0
            rows = await conn.fetch(list_query, *params)

        items = [
            PosterListItem(
                poster_id=str(row["poster_id"]),
                user_email=row["user_email"],
                status=row["status"],
                vision_status=row["vision_status"],
                created_at=row["created_at"],
                image_url=_build_image_url(row["file_path"]),
            )
            for row in rows
        ]

        total_pages = max(1, math.ceil(total / page_size))

        return PosterListResponse(
            items=items,
            total=total,
            page=page,
            page_size=page_size,
            total_pages=total_pages,
        )

    async def get_poster_detail(self, poster_id: str) -> PosterDetailResponse | None:
        """Fetch full detail for a single poster including all processing data."""
        query = """
            SELECT
                -- Core poster fields
                p.poster_id,
                p.created_at,
                p.status,
                p.vision_status,
                p.file_path,

                -- User inputs (stored directly on poster)
                p.uploaded_by,
                p.user_provided_url,
                p.user_provided_urls,
                p.location_hint,
                p.extra_context,
                p.ticketing_url,

                -- Compiled output fields
                p.compiled_at,
                p.compiled_pulse_script,
                p.search_blob,
                p.enrichment_providers,
                p.venue_data,
                p.cost_summary,
                p.extracted_text,
                p.word_count,
                p.ocr_confidence,

                -- Vision analysis fields from posters table
                p.vision_model as p_vision_model,
                p.overall_theme as p_overall_theme,
                p.visual_style as p_visual_style,
                p.target_audience as p_target_audience,
                p.atmosphere as p_atmosphere,
                p.notable_clues as p_notable_clues,
                p.atmosphere_tags as p_atmosphere_tags,
                p.audience_tags as p_audience_tags,
                p.poster_text as p_poster_text,
                p.text_hash as p_text_hash,
                p.context_doc as p_context_doc,

                -- Vision analysis table fields
                va.vision_model as va_vision_model,
                va.is_safe,
                va.rejection_reason,
                va.context_document as va_context_document,
                va.vision_result,
                va.extracted_events,
                va.extracted_entities,
                va.event_type,
                va.poster_text as va_poster_text,
                va.text_hash as va_text_hash

            FROM posters p
            LEFT JOIN vision_analysis va ON va.poster_id = p.poster_id
            WHERE p.poster_id = $1
        """

        async with self._pool.acquire() as conn:
            row = await conn.fetchrow(query, poster_id)

        if not row:
            return None

        # Build user inputs
        urls = []
        if row["user_provided_url"]:
            urls.append(row["user_provided_url"])
        if row["user_provided_urls"]:
            urls.extend(row["user_provided_urls"])

        user_inputs = PosterUserInputs(
            user_email=row["uploaded_by"],
            uploaded_at=row["created_at"],
            draft_status="processed",  # Already processed if in posters table
            location_hint=row["location_hint"],
            extra_context=row["extra_context"],
            urls=urls,
            ticket_url=row["ticketing_url"],
            metadata={},
            error_message=None,
        )

        vision_model, vision_model_source = _select_value_with_source(
            row["va_vision_model"],
            row["p_vision_model"],
            preferred_source="vision_analysis",
            fallback_source="posters",
        )
        poster_text, poster_text_source = _select_value_with_source(
            row["va_poster_text"],
            row["p_poster_text"],
            preferred_source="vision_analysis",
            fallback_source="posters",
        )
        text_hash, text_hash_source = _select_value_with_source(
            row["va_text_hash"],
            row["p_text_hash"],
            preferred_source="vision_analysis",
            fallback_source="posters",
        )
        context_document_text, context_document_source = _select_value_with_source(
            row["va_context_document"],
            row["p_context_doc"],
            preferred_source="vision_analysis",
            fallback_source="posters",
        )
        vision_result_raw = _json_object_result(row["vision_result"], field_name="vision_result")
        extracted_events = _json_object_list_result(
            row["extracted_events"],
            field_name="extracted_events",
        )
        extracted_entities = _json_object_list_result(
            row["extracted_entities"],
            field_name="extracted_entities",
        )

        context_document = PosterContextDocument(
            vision_model=vision_model,
            is_safe=row["is_safe"],
            rejection_reason=row["rejection_reason"],
            overall_theme=row["p_overall_theme"],
            visual_style=row["p_visual_style"],
            target_audience=row["p_target_audience"],
            atmosphere=row["p_atmosphere"],
            event_type=row["event_type"],
            notable_clues=row["p_notable_clues"] or [],
            atmosphere_tags=row["p_atmosphere_tags"] or [],
            audience_tags=row["p_audience_tags"] or [],
            poster_text=poster_text,
            text_hash=text_hash,
            context_document_text=context_document_text,
            vision_result_raw=vision_result_raw.value,
            extracted_events=extracted_events.value,
            extracted_entities=extracted_entities.value,
            field_sources={
                "vision_model": vision_model_source,
                "poster_text": poster_text_source,
                "text_hash": text_hash_source,
                "context_document_text": context_document_source,
            },
            json_shape_status={
                "vision_result": vision_result_raw.status,
                "extracted_events": extracted_events.status,
                "extracted_entities": extracted_entities.status,
            },
            json_shape_errors={
                "vision_result": vision_result_raw.error,
                "extracted_events": extracted_events.error,
                "extracted_entities": extracted_entities.error,
            },
        )

        search_blob = _json_object_result(row["search_blob"], field_name="search_blob")
        venue_data = _json_object_result(row["venue_data"], field_name="venue_data")
        cost_summary = _json_object_result(row["cost_summary"], field_name="cost_summary")

        # Build compiled output
        compiled_output = PosterCompiledOutput(
            compiled_at=row["compiled_at"],
            compiled_pulse_script=row["compiled_pulse_script"],
            search_blob=search_blob.value,
            enrichment_providers=row["enrichment_providers"] or [],
            venue_data=venue_data.value,
            cost_summary=cost_summary.value,
            extracted_text=row["extracted_text"],
            word_count=row["word_count"],
            ocr_confidence=float(row["ocr_confidence"]) if row["ocr_confidence"] else None,
            json_shape_status={
                "search_blob": search_blob.status,
                "venue_data": venue_data.status,
                "cost_summary": cost_summary.status,
            },
            json_shape_errors={
                "search_blob": search_blob.error,
                "venue_data": venue_data.error,
                "cost_summary": cost_summary.error,
            },
        )

        return PosterDetailResponse(
            poster_id=str(row["poster_id"]),
            created_at=row["created_at"],
            status=row["status"],
            vision_status=row["vision_status"],
            image_url=_build_image_url(row["file_path"]),
            user_inputs=user_inputs,
            context_document=context_document,
            compiled_output=compiled_output,
        )


def _build_image_url(file_path: str | None) -> str | None:
    """Build a URL for the poster image from its storage path."""
    if not file_path:
        return None
    # The file_path is relative to the storage bucket
    # Return as-is for now; frontend can prepend storage base URL
    return file_path


@dataclass(frozen=True)
class _JsonParseResult:
    value: dict[str, Any] | list[dict[str, Any]] | None
    status: str
    error: str


def _select_value_with_source(
    preferred: Any,
    fallback: Any,
    *,
    preferred_source: str,
    fallback_source: str,
) -> tuple[Any, str]:
    if _has_selected_value(preferred):
        return preferred, preferred_source
    if _has_selected_value(fallback):
        return fallback, fallback_source
    return None, "none"


def _has_selected_value(value: Any) -> bool:
    if value is None:
        return False
    return not (isinstance(value, str) and not value.strip())


def _json_object_result(value: Any, *, field_name: str) -> _JsonParseResult:
    if value is None:
        return _JsonParseResult(value=None, status="missing", error="")
    if isinstance(value, dict):
        return _JsonParseResult(value=value, status="decoded", error="")
    return _JsonParseResult(
        value=None,
        status="invalid_shape",
        error=f"{field_name} expected object but received {type(value).__name__}",
    )


def _json_object_list_result(value: Any, *, field_name: str) -> _JsonParseResult:
    if value is None:
        return _JsonParseResult(value=[], status="missing", error="")
    if not isinstance(value, list):
        return _JsonParseResult(
            value=[],
            status="invalid_shape",
            error=f"{field_name} expected array but received {type(value).__name__}",
        )
    invalid_items = [idx for idx, item in enumerate(value) if not isinstance(item, dict)]
    if invalid_items:
        return _JsonParseResult(
            value=[],
            status="invalid_shape",
            error=f"{field_name} expected array<object>; invalid index {invalid_items[0]}",
        )
    return _JsonParseResult(value=value, status="decoded", error="")
