"""Event list/search/detail routes for the frontend API."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from enum import Enum
from typing import Any, Literal, TypeVar
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator
from starlette.responses import Response

from local_pulse.public_runtime.api.auth import get_optional_user_email
from local_pulse.public_runtime.api.error_responses import raise_internal_error
from local_pulse.public_runtime.api.route_constants import (
    EVENTS_CACHE_MAX_AGE_SECONDS,
    EVENTS_CACHE_SWR_SECONDS,
    SEARCH_CACHE_CONTROL,
    SEARCH_LIMIT_DEFAULT,
    SEARCH_LIMIT_MAX,
    SEARCH_QUERY_MAX_LENGTH,
    SEARCH_QUERY_MIN_LENGTH,
    TELEMETRY_ERROR_MAX_LENGTH,
    TELEMETRY_FIELD_MAX_LENGTH,
    TELEMETRY_REGION_HEADERS,
    TELEMETRY_ROUTE_MAX_LENGTH,
    build_cache_control,
)
from local_pulse.public_runtime.database import db
from local_pulse.public_runtime.models import EventSummary
from local_pulse.public_runtime.services.serialization_service import (
    event_summary_to_dict,
    serialize_event_detail,
)
from local_pulse.public_runtime.utils.perf_logging import log_timing, log_timing_always, start_timer
from local_pulse.public_runtime.utils.time_window import resolve_timezone_name
from local_pulse.shared.auth import get_optional_user

logger = logging.getLogger(__name__)
router = APIRouter()
T = TypeVar("T")


class BatchEventsRequest(BaseModel):
    """Request body for batch event fetching."""

    poster_ids: list[str] = Field(..., min_length=1, max_length=10)


class SearchEventsRequest(BaseModel):
    """Request body for SPA search endpoint."""

    model_config = ConfigDict(str_strip_whitespace=True)

    query: str = Field(
        "",
        max_length=SEARCH_QUERY_MAX_LENGTH,
        description="Full-text search query",
    )
    time_intent: Literal["today", "weekend"] | None = Field(
        None,
        description="Optional structured time intent (language-agnostic).",
    )
    city: str | None = Field(
        None,
        min_length=1,
        max_length=120,
        description="Optional city filter (case-insensitive).",
    )
    timezone: str | None = Field(
        None,
        max_length=64,
        description="Client timezone (IANA), used for time_intent windows.",
    )
    limit: int = Field(
        SEARCH_LIMIT_DEFAULT,
        ge=1,
        le=SEARCH_LIMIT_MAX,
        description="Maximum results to return",
    )

    @model_validator(mode="after")
    def validate_query_or_filters(self) -> SearchEventsRequest:
        query = (self.query or "").strip()
        if query and len(query) < SEARCH_QUERY_MIN_LENGTH:
            # Treat too-short queries as empty. This keeps "filter-only" searches valid
            # (e.g., city/time_intent) while ensuring we never run text search below the
            # minimum length.
            self.query = ""
            query = ""
        has_query = len(query) >= SEARCH_QUERY_MIN_LENGTH
        has_filters = bool(self.time_intent or (self.city and self.city.strip()))
        if self.timezone and not self.time_intent:
            raise ValueError("timezone is only supported when time_intent is provided")
        if self.timezone:
            try:
                resolve_timezone_name(self.timezone)
            except ValueError as exc:
                raise ValueError(str(exc)) from exc
        if not has_query and not has_filters:
            raise ValueError(
                f"query must be at least {SEARCH_QUERY_MIN_LENGTH} characters unless filters are provided"
            )
        return self


class TelemetryEventName(str, Enum):
    SEARCH_SUBMITTED = "search_submitted"
    SEARCH_RESULT_CLICKED = "search_result_clicked"
    EVENT_VIEWED = "event_viewed"
    EVENT_LIKED = "event_liked"
    EVENT_DWELL = "event_dwell"
    FILTER_APPLIED = "filter_applied"
    SHARE_CLICKED = "share_clicked"
    COPY_LINK = "copy_link"
    UPLOAD_STARTED = "upload_started"
    UPLOAD_COMPLETED = "upload_completed"
    AUTH_STARTED = "auth_started"
    AUTH_COMPLETED = "auth_completed"
    OPENROUTER_CALL_COMPLETED = "openrouter_call_completed"


BASELINE_EVENT_NAMES = {
    TelemetryEventName.SEARCH_SUBMITTED,
    TelemetryEventName.EVENT_VIEWED,
}


class ProductTelemetryRequest(BaseModel):
    """Request body for anonymized product telemetry."""

    model_config = ConfigDict(str_strip_whitespace=True)

    event_name: TelemetryEventName = Field(..., description="Telemetry event name")
    route: str = Field(
        ...,
        min_length=1,
        max_length=TELEMETRY_ROUTE_MAX_LENGTH,
        description="Client route at time of event",
    )
    anon_id: UUID | None = Field(None, description="Anonymous client id")
    query: str | None = Field(
        None,
        min_length=SEARCH_QUERY_MIN_LENGTH,
        max_length=SEARCH_QUERY_MAX_LENGTH,
        description="Search query text (opt-in only)",
    )
    results_count: int | None = Field(None, ge=0, description="Number of results returned")
    status: Literal["success", "error"] | None = Field(None, description="Search status")
    error_message: str | None = Field(
        None,
        max_length=TELEMETRY_ERROR_MAX_LENGTH,
        description="Error detail when search fails",
    )
    timezone: str | None = Field(
        None,
        max_length=TELEMETRY_FIELD_MAX_LENGTH,
        description="Client timezone",
    )
    device_type: str | None = Field(
        None,
        max_length=TELEMETRY_FIELD_MAX_LENGTH,
        description="Client device type",
    )
    browser: str | None = Field(
        None,
        max_length=TELEMETRY_FIELD_MAX_LENGTH,
        description="Client browser label",
    )
    language: str | None = Field(
        None,
        max_length=TELEMETRY_FIELD_MAX_LENGTH,
        description="Client language",
    )
    referrer: str | None = Field(
        None,
        max_length=TELEMETRY_FIELD_MAX_LENGTH,
        description="Document referrer (opt-in only)",
    )
    utm_source: str | None = Field(
        None,
        max_length=TELEMETRY_FIELD_MAX_LENGTH,
        description="UTM source (opt-in only)",
    )
    utm_medium: str | None = Field(
        None,
        max_length=TELEMETRY_FIELD_MAX_LENGTH,
        description="UTM medium (opt-in only)",
    )
    utm_campaign: str | None = Field(
        None,
        max_length=TELEMETRY_FIELD_MAX_LENGTH,
        description="UTM campaign (opt-in only)",
    )
    utm_term: str | None = Field(
        None,
        max_length=TELEMETRY_FIELD_MAX_LENGTH,
        description="UTM term (opt-in only)",
    )
    utm_content: str | None = Field(
        None,
        max_length=TELEMETRY_FIELD_MAX_LENGTH,
        description="UTM content (opt-in only)",
    )
    event_properties: dict[str, Any] | None = Field(
        None,
        description="Optional event metadata (opt-in only)",
    )

    @model_validator(mode="after")
    def validate_event_constraints(self) -> ProductTelemetryRequest:
        if self.anon_id is None and self.event_name not in BASELINE_EVENT_NAMES:
            raise ValueError("anon_id is required for this event")

        if self.event_name == TelemetryEventName.SEARCH_SUBMITTED and self.anon_id is not None:
            if not self.query:
                raise ValueError("query is required for search_submitted when anon_id is provided")
            if self.results_count is None:
                raise ValueError(
                    "results_count is required for search_submitted when anon_id is provided"
                )
            if self.status is None:
                raise ValueError("status is required for search_submitted when anon_id is provided")

        return self


class DeleteTelemetryRequest(BaseModel):
    """Request body for telemetry delete."""

    anon_id: UUID = Field(..., description="Anonymous client id")


def extract_ip_region(headers: dict[str, str]) -> str | None:
    # Starlette lowercases header names, so check both original and lowercase variants
    for header_name in TELEMETRY_REGION_HEADERS:
        region = headers.get(header_name) or headers.get(header_name.lower())
        if region:
            return region
    return None


def _paginate_events(events: list[EventSummary], limit: int) -> tuple[list[EventSummary], bool]:
    has_more = len(events) > limit
    return (events[:limit], has_more) if has_more else (events, has_more)


def _events_cache_control() -> str:
    return build_cache_control(
        EVENTS_CACHE_MAX_AGE_SECONDS,
        EVENTS_CACHE_SWR_SECONDS,
    )


def _json_with_cache(content: Any, *, cache_control: str) -> JSONResponse:
    return JSONResponse(content=content, headers={"Cache-Control": cache_control})


async def _run_timed_json_route(
    *,
    fetch_data: Callable[[], Awaitable[T]],
    to_response: Callable[[T], JSONResponse],
    db_timing_label: str,
    total_timing_label: str,
    error_log_message: str,
    error_detail: str,
) -> JSONResponse:
    total_start = start_timer()
    try:
        db_start = start_timer()
        data = await fetch_data()
        log_timing(logger=logger, label=db_timing_label, start=db_start)
        response = to_response(data)
        log_timing_always(logger=logger, label=total_timing_label, start=total_start)
        return response
    except HTTPException:
        raise
    except Exception as exc:
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message=error_log_message,
            detail=error_detail,
        )


def _build_telemetry_payload(
    request: ProductTelemetryRequest, ip_region: str | None
) -> dict[str, Any]:
    anon_id = str(request.anon_id) if request.anon_id else None
    results_count = request.results_count if request.results_count is not None else None
    payload: dict[str, Any] = {
        "event_name": request.event_name.value,
        "route": request.route,
        "anon_id": anon_id,
        "query": request.query or "",
        "results_count": results_count,
        "status": request.status or "success",
        "error_message": request.error_message,
        "timezone": request.timezone,
        "device_type": request.device_type,
        "browser": request.browser,
        "language": request.language,
        "ip_region": ip_region,
        "referrer": request.referrer,
        "utm_source": request.utm_source,
        "utm_medium": request.utm_medium,
        "utm_campaign": request.utm_campaign,
        "utm_term": request.utm_term,
        "utm_content": request.utm_content,
        "event_properties": request.event_properties,
    }

    if anon_id is None:
        payload.update(
            {
                "query": "",
                "results_count": None,
                "status": "success",
                "error_message": None,
                "timezone": None,
                "device_type": None,
                "browser": None,
                "language": None,
                "ip_region": None,
                "referrer": None,
                "utm_source": None,
                "utm_medium": None,
                "utm_campaign": None,
                "utm_term": None,
                "utm_content": None,
                "event_properties": None,
            }
        )

    if request.event_name != TelemetryEventName.SEARCH_SUBMITTED:
        payload.update(
            {
                "query": "",
                "results_count": 0,
                "status": "success",
                "error_message": None,
            }
        )

    return payload


@router.post("/api/events/batch")
async def get_events_batch(request: BatchEventsRequest) -> JSONResponse:
    """
    Batch fetch event details for multiple posters.

    Efficiently fetches multiple events in a single database query.
    Used by frontend prefetching to load adjacent cards.
    """

    async def _fetch_batch() -> dict[str, dict[str, Any]]:
        events = await db.get_events_batch(request.poster_ids)

        result: dict[str, dict[str, Any]] = {}
        for poster_id, event_detail in events.items():
            if not event_detail:
                continue
            result[poster_id] = serialize_event_detail(
                event_detail,
                log_context=f"POST /api/events/batch poster_id={poster_id}",
            )
        return result

    def _to_batch_response(result: dict[str, dict[str, Any]]) -> JSONResponse:
        logger.info("📦 Batch API: Returning %s events", len(result))
        return _json_with_cache(result, cache_control=_events_cache_control())

    return await _run_timed_json_route(
        fetch_data=_fetch_batch,
        to_response=_to_batch_response,
        db_timing_label="api.events.batch.db",
        total_timing_label="api.events.batch.total",
        error_log_message="Error in batch fetch",
        error_detail="Failed to fetch events",
    )


@router.get("/api/events")
async def get_spa_events(
    city: str | None = Query(None),
    event_type: str | None = Query(None),
    genre: str | None = Query(None),
    venue: str | None = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> JSONResponse:
    """
    Get paginated events for SPA landing page.
    """

    async def _fetch_events() -> list[EventSummary]:
        # Fetch limit + 1 to detect pagination without full-table scans.
        return await db.get_all_events(
            limit=limit + 1,
            offset=offset,
            city=city,
            event_type=event_type,
            genre=genre,
            venue=venue,
        )

    def _to_events_response(events: list[EventSummary]) -> JSONResponse:
        events, has_more = _paginate_events(events, limit)
        events_json = [event_summary_to_dict(event) for event in events]

        logger.info(
            "📡 SPA API: Returning %s events (offset=%s, has_more=%s)",
            len(events_json),
            offset,
            has_more,
        )

        # Note: We use cursor-based pagination with has_more flag.
        # The count field represents items fetched so far, NOT total in database.
        # For true total count, a separate COUNT query would be needed.
        return _json_with_cache(
            {
                "events": events_json,
                "count": len(events_json),
                "has_more": has_more,
            },
            cache_control=_events_cache_control(),
        )

    return await _run_timed_json_route(
        fetch_data=_fetch_events,
        to_response=_to_events_response,
        db_timing_label="api.events.list.db",
        total_timing_label="api.events.list.total",
        error_log_message="Error in SPA events endpoint",
        error_detail="Failed to load events",
    )


@router.post("/api/events/search")
async def search_spa_events(
    request: SearchEventsRequest,
    _user: dict | None = Depends(get_optional_user),  # noqa: B008
) -> JSONResponse:
    """
    Search events for SPA landing page.

    Authentication optional; performs full-text search on search_blob.full_text.
    """

    async def _fetch_search_events() -> list[EventSummary]:
        fetch_limit = min(request.limit + 1, SEARCH_LIMIT_MAX + 1)
        return await db.search_events(
            request.query,
            fetch_limit,
            time_intent=request.time_intent,
            city=request.city,
            timezone=request.timezone,
        )

    def _to_search_response(events: list[EventSummary]) -> JSONResponse:
        has_more = len(events) > request.limit
        events_json = [event_summary_to_dict(event) for event in events[: request.limit]]

        return _json_with_cache(
            {
                "events": events_json,
                "count": len(events_json),
                "has_more": has_more,
            },
            cache_control=SEARCH_CACHE_CONTROL,
        )

    return await _run_timed_json_route(
        fetch_data=_fetch_search_events,
        to_response=_to_search_response,
        db_timing_label="api.events.search.db",
        total_timing_label="api.events.search.total",
        error_log_message="Error in SPA search endpoint",
        error_detail="Failed to search events",
    )


@router.post("/api/events/telemetry", status_code=204)
async def record_product_telemetry(
    request: ProductTelemetryRequest,
    http_request: Request,
    _user: dict | None = Depends(get_optional_user),  # noqa: B008
) -> Response:
    """Record anonymized product telemetry for analytics and audit."""
    ip_region = extract_ip_region(dict(http_request.headers))
    payload = _build_telemetry_payload(request, ip_region)

    try:
        await db.record_product_telemetry(payload)
    except Exception as exc:
        logger.error(
            "Failed to record product telemetry: %s",
            exc,
            exc_info=True,
        )
        return Response(status_code=204)

    return Response(status_code=204)


@router.post("/api/events/telemetry/delete", status_code=204)
async def delete_product_telemetry(request: DeleteTelemetryRequest) -> Response:
    """Delete all telemetry tied to a specific anonymous id."""
    try:
        await db.delete_telemetry_by_anon_id(str(request.anon_id))
    except Exception as exc:
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message="Failed to delete telemetry by anon_id",
            detail="Failed to delete telemetry",
        )

    return Response(status_code=204)


@router.get("/api/events/{poster_id}")
async def get_spa_event_detail(
    poster_id: str, user_email: str | None = Depends(get_optional_user_email)
) -> JSONResponse:
    """
    Get detailed event info for SPA event detail page.
    """

    async def _fetch_event_detail() -> Any:
        return await db.get_event_detail(poster_id, owner_email=user_email)

    def _to_detail_response(event_detail: Any) -> JSONResponse:
        if not event_detail:
            raise HTTPException(status_code=404, detail="Event not found")

        response_data = serialize_event_detail(
            event_detail,
            log_context=f"GET /api/events/{poster_id}",
        )

        logger.info(
            "📡 SPA API: Returning event detail for %s (%s performers)",
            poster_id,
            len(response_data.get("performers", [])),
        )
        return _json_with_cache(response_data, cache_control=_events_cache_control())

    return await _run_timed_json_route(
        fetch_data=_fetch_event_detail,
        to_response=_to_detail_response,
        db_timing_label="api.events.detail.db",
        total_timing_label="api.events.detail.total",
        error_log_message="Error in SPA event detail endpoint",
        error_detail="Failed to load event",
    )


@router.get("/api/events/by-slug/{event_slug}")
async def get_spa_event_detail_by_slug(
    event_slug: str,
    city_slug: str | None = Query(default=None, max_length=120),
    _user_email: str | None = Depends(get_optional_user_email),
) -> JSONResponse:
    """Get event detail for SPA deep links using canonical event slug resolution."""

    async def _fetch_event_detail_by_slug() -> Any:
        return await db.get_event_by_slug(city_slug=city_slug, event_slug=event_slug)

    def _to_detail_by_slug_response(event_detail: Any) -> JSONResponse:
        if not event_detail:
            raise HTTPException(status_code=404, detail="Event not found")

        poster_id = event_detail.poster.poster_id
        response_data = serialize_event_detail(
            event_detail,
            log_context=f"GET /api/events/by-slug/{event_slug}",
        )

        logger.info(
            "📡 SPA API: Returning slug-resolved event detail for %s (%s performers)",
            poster_id,
            len(response_data.get("performers", [])),
        )
        return _json_with_cache(response_data, cache_control=_events_cache_control())

    return await _run_timed_json_route(
        fetch_data=_fetch_event_detail_by_slug,
        to_response=_to_detail_by_slug_response,
        db_timing_label="api.events.detail_by_slug.db",
        total_timing_label="api.events.detail_by_slug.total",
        error_log_message="Error in SPA event detail-by-slug endpoint",
        error_detail="Failed to load event",
    )
