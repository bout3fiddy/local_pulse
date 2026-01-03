"""Event list/search/detail routes for the frontend API."""

from __future__ import annotations

import logging
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.responses import Response

from apps.frontend.api.error_responses import raise_internal_error
from apps.frontend.api.route_constants import (
    EVENTS_CACHE_MAX_AGE_SECONDS,
    EVENTS_CACHE_SWR_SECONDS,
    SEARCH_CACHE_CONTROL,
    SEARCH_LIMIT_DEFAULT,
    SEARCH_LIMIT_MAX,
    SEARCH_QUERY_MAX_LENGTH,
    SEARCH_QUERY_MIN_LENGTH,
    SEARCH_TELEMETRY_ERROR_MAX_LENGTH,
    SEARCH_TELEMETRY_FIELD_MAX_LENGTH,
    SEARCH_TELEMETRY_REGION_HEADERS,
    build_cache_control,
)
from apps.frontend.database import db
from apps.frontend.services.serialization_service import (
    event_summary_to_dict,
    serialize_event_detail,
)
from apps.shared.auth import get_optional_user

logger = logging.getLogger(__name__)
router = APIRouter()


class BatchEventsRequest(BaseModel):
    """Request body for batch event fetching."""

    poster_ids: list[str] = Field(..., min_length=1, max_length=10)


class SearchEventsRequest(BaseModel):
    """Request body for SPA search endpoint."""

    model_config = ConfigDict(str_strip_whitespace=True)

    query: str = Field(
        ...,
        min_length=SEARCH_QUERY_MIN_LENGTH,
        max_length=SEARCH_QUERY_MAX_LENGTH,
        description="Full-text search query",
    )
    limit: int = Field(
        SEARCH_LIMIT_DEFAULT,
        ge=1,
        le=SEARCH_LIMIT_MAX,
        description="Maximum results to return",
    )


class SearchTelemetryLocation(BaseModel):
    latitude: float
    longitude: float
    accuracy: float | None = None


class SearchTelemetryRequest(BaseModel):
    """Request body for anonymized search telemetry."""

    model_config = ConfigDict(str_strip_whitespace=True)

    query: str = Field(
        ...,
        min_length=SEARCH_QUERY_MIN_LENGTH,
        max_length=SEARCH_QUERY_MAX_LENGTH,
        description="Search query text",
    )
    results_count: int = Field(0, ge=0, description="Number of results returned")
    status: Literal["success", "error"] = Field(..., description="Search status")
    error_message: str | None = Field(
        None,
        max_length=SEARCH_TELEMETRY_ERROR_MAX_LENGTH,
        description="Error detail when search fails",
    )
    anon_id: str | None = Field(
        None,
        max_length=SEARCH_TELEMETRY_FIELD_MAX_LENGTH,
        description="Anonymous client id",
    )
    timezone: str | None = Field(
        None,
        max_length=SEARCH_TELEMETRY_FIELD_MAX_LENGTH,
        description="Client timezone",
    )
    device_type: str | None = Field(
        None,
        max_length=SEARCH_TELEMETRY_FIELD_MAX_LENGTH,
        description="Client device type",
    )
    browser: str | None = Field(
        None,
        max_length=SEARCH_TELEMETRY_FIELD_MAX_LENGTH,
        description="Client browser label",
    )
    language: str | None = Field(
        None,
        max_length=SEARCH_TELEMETRY_FIELD_MAX_LENGTH,
        description="Client language",
    )
    location: SearchTelemetryLocation | None = Field(
        None,
        description="Optional precise location",
    )


def extract_ip_region(headers: dict[str, str]) -> str | None:
    # Starlette lowercases header names, so check both original and lowercase variants
    for header_name in SEARCH_TELEMETRY_REGION_HEADERS:
        region = headers.get(header_name) or headers.get(header_name.lower())
        if region:
            return region
    return None


@router.post("/api/events/batch")
async def get_events_batch(request: BatchEventsRequest) -> JSONResponse:
    """
    Batch fetch event details for multiple posters.

    Efficiently fetches multiple events in a single database query.
    Used by frontend prefetching to load adjacent cards.
    """
    try:
        events = await db.get_events_batch(request.poster_ids)

        result: dict[str, dict[str, Any]] = {}
        for poster_id, event_detail in events.items():
            if not event_detail:
                continue
            result[poster_id] = serialize_event_detail(
                event_detail,
                log_context=f"POST /api/events/batch poster_id={poster_id}",
            )

        logger.info("📦 Batch API: Returning %s events", len(result))
        return JSONResponse(
            content=result,
            headers={
                "Cache-Control": build_cache_control(
                    EVENTS_CACHE_MAX_AGE_SECONDS,
                    EVENTS_CACHE_SWR_SECONDS,
                )
            },
        )

    except Exception as exc:
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message="Error in batch fetch",
            detail="Failed to fetch events",
        )


@router.get("/api/events")
async def get_spa_events(
    city: str | None = Query(None),
    event_type: str | None = Query(None),
    genre: str | None = Query(None),
    venue: str | None = Query(None),
    date_bucket: str | None = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
) -> JSONResponse:
    """
    Get paginated events for SPA landing page.
    """
    try:
        # Fetch limit + 1 to detect pagination without full-table scans.
        events = await db.get_all_events(
            limit=limit + 1,
            offset=offset,
            city=city,
            event_type=event_type,
            genre=genre,
            venue=venue,
            date_bucket=date_bucket,
        )

        has_more = len(events) > limit
        if has_more:
            events = events[:limit]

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
        return JSONResponse(
            content={
                "events": events_json,
                "count": len(events_json),
                "has_more": has_more,
            },
            headers={
                "Cache-Control": build_cache_control(
                    EVENTS_CACHE_MAX_AGE_SECONDS,
                    EVENTS_CACHE_SWR_SECONDS,
                )
            },
        )

    except Exception as exc:
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message="Error in SPA events endpoint",
            detail="Failed to load events",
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
    try:
        fetch_limit = min(request.limit + 1, SEARCH_LIMIT_MAX + 1)
        events = await db.search_events(request.query, fetch_limit)
        has_more = len(events) > request.limit
        events_json = [event_summary_to_dict(event) for event in events[: request.limit]]

        return JSONResponse(
            content={
                "events": events_json,
                "count": len(events_json),
                "has_more": has_more,
            },
            headers={"Cache-Control": SEARCH_CACHE_CONTROL},
        )

    except Exception as exc:
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message="Error in SPA search endpoint",
            detail="Failed to search events",
        )


@router.post("/api/events/search/telemetry", status_code=204)
async def record_search_telemetry(
    request: SearchTelemetryRequest,
    http_request: Request,
    user: dict | None = Depends(get_optional_user),  # noqa: B008
) -> Response:
    """Record anonymized search telemetry for analytics and audit."""
    payload: dict[str, Any] = {
        "user_id": user.get("id") if user else None,
        "anon_id": request.anon_id,
        "query": request.query,
        "results_count": request.results_count,
        "status": request.status,
        "error_message": request.error_message,
        "timezone": request.timezone,
        "device_type": request.device_type,
        "browser": request.browser,
        "language": request.language,
        "location": request.location.model_dump() if request.location else None,
        "ip_region": extract_ip_region(dict(http_request.headers)),
    }

    try:
        await db.record_search_telemetry(payload)
    except Exception as exc:
        # Telemetry collection should never block user search results.
        logger.error("Failed to record search telemetry: %s", exc, exc_info=True)

    return Response(status_code=204)


@router.get("/api/events/{poster_id}")
async def get_spa_event_detail(poster_id: str) -> JSONResponse:
    """
    Get detailed event info for SPA event detail page.
    """
    try:
        event_detail = await db.get_event_detail(poster_id)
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

        return JSONResponse(
            content=response_data,
            headers={
                "Cache-Control": build_cache_control(
                    EVENTS_CACHE_MAX_AGE_SECONDS,
                    EVENTS_CACHE_SWR_SECONDS,
                )
            },
        )

    except HTTPException:
        raise
    except Exception as exc:
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message="Error in SPA event detail endpoint",
            detail="Failed to load event",
        )
