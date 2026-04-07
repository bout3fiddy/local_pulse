"""Event list/search/detail routes for the frontend API."""

from __future__ import annotations

import logging
from datetime import datetime, timezone
from typing import Any, Literal

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field, model_validator

from local_pulse.public_runtime.api._route_helpers import json_with_cache, run_timed_json_route
from local_pulse.public_runtime.api.auth import get_optional_user_email
from local_pulse.public_runtime.api.route_constants import (
    EVENTS_CACHE_MAX_AGE_SECONDS,
    EVENTS_CACHE_SWR_SECONDS,
    SEARCH_CACHE_CONTROL,
    SEARCH_LIMIT_DEFAULT,
    SEARCH_LIMIT_MAX,
    SEARCH_QUERY_MAX_LENGTH,
    SEARCH_QUERY_MIN_LENGTH,
    build_cache_control,
)
from local_pulse.public_runtime.database import db
from local_pulse.public_runtime.models import EventSummary
from local_pulse.public_runtime.services.serialization_service import (
    event_summary_to_dict,
    serialize_event_detail,
)
from local_pulse.public_runtime.utils.time_window import resolve_timezone_name
from local_pulse.shared.auth import get_optional_user

logger = logging.getLogger(__name__)
router = APIRouter()
PRIVATE_EVENT_DETAIL_CACHE_CONTROL = "private, no-store"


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


def _paginate_events(events: list[EventSummary], limit: int) -> tuple[list[EventSummary], bool]:
    has_more = len(events) > limit
    return (events[:limit], has_more) if has_more else (events, has_more)


def _events_cache_control() -> str:
    return build_cache_control(
        EVENTS_CACHE_MAX_AGE_SECONDS,
        EVENTS_CACHE_SWR_SECONDS,
    )


def _event_detail_cache_control(user_email: str | None) -> str:
    if user_email:
        return PRIVATE_EVENT_DETAIL_CACHE_CONTROL
    return _events_cache_control()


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
            result[poster_id] = serialize_event_detail(event_detail)
        return result

    def _to_batch_response(result: dict[str, dict[str, Any]]) -> JSONResponse:
        logger.info("📦 Batch API: Returning %s events", len(result))
        return json_with_cache(result, cache_control=_events_cache_control())

    return await run_timed_json_route(
        fetch_data=_fetch_batch,
        to_response=_to_batch_response,
        db_timing_label="api.events.batch.db",
        total_timing_label="api.events.batch.total",
        error_log_message="Error in batch fetch",
        error_detail="Failed to fetch events",
    )


def _parse_window_start(raw: str | None) -> datetime | None:
    """Parse an ISO-8601 window_start string into a timezone-aware datetime."""
    if not raw:
        return None
    try:
        dt = datetime.fromisoformat(raw)
        if dt.tzinfo is None:
            dt = dt.replace(tzinfo=timezone.utc)
        return dt
    except (ValueError, TypeError):
        return None


@router.get("/api/events")
async def get_spa_events(
    city: str | None = Query(None),
    event_type: str | None = Query(None),
    genre: str | None = Query(None),
    venue: str | None = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
    window_start: str | None = Query(None),
) -> JSONResponse:
    """
    Get paginated events for SPA landing page.
    """
    parsed_window_start = _parse_window_start(window_start)

    async def _fetch_events() -> list[EventSummary]:
        # Fetch limit + 1 to detect pagination without full-table scans.
        return await db.get_all_events(
            limit=limit + 1,
            offset=offset,
            city=city,
            event_type=event_type,
            genre=genre,
            venue=venue,
            window_start=parsed_window_start,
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
        return json_with_cache(
            {
                "events": events_json,
                "count": len(events_json),
                "has_more": has_more,
            },
            cache_control=_events_cache_control(),
        )

    return await run_timed_json_route(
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

        return json_with_cache(
            {
                "events": events_json,
                "count": len(events_json),
                "has_more": has_more,
            },
            cache_control=SEARCH_CACHE_CONTROL,
        )

    return await run_timed_json_route(
        fetch_data=_fetch_search_events,
        to_response=_to_search_response,
        db_timing_label="api.events.search.db",
        total_timing_label="api.events.search.total",
        error_log_message="Error in SPA search endpoint",
        error_detail="Failed to search events",
    )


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

        response_data = serialize_event_detail(event_detail)

        logger.info(
            "📡 SPA API: Returning event detail for %s (%s performers)",
            poster_id,
            len(response_data.get("performers", [])),
        )
        return json_with_cache(
            response_data,
            cache_control=_event_detail_cache_control(user_email),
        )

    return await run_timed_json_route(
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
    user_email: str | None = Depends(get_optional_user_email),
) -> JSONResponse:
    """Get event detail for SPA deep links using canonical event slug resolution.

    Owner-aware: when an authenticated owner visits their own event page,
    the detail response may include owner-only poster states (e.g. enriched
    but not yet compiled).
    """

    async def _fetch_event_detail_by_slug() -> Any:
        return await db.get_event_by_slug(
            city_slug=city_slug,
            event_slug=event_slug,
            owner_email=user_email,
        )

    def _to_detail_by_slug_response(event_detail: Any) -> JSONResponse:
        if not event_detail:
            raise HTTPException(status_code=404, detail="Event not found")

        poster_id = event_detail.poster.poster_id
        response_data = serialize_event_detail(event_detail)

        logger.info(
            "📡 SPA API: Returning slug-resolved event detail for %s (%s performers)",
            poster_id,
            len(response_data.get("performers", [])),
        )
        return json_with_cache(
            response_data,
            cache_control=_event_detail_cache_control(user_email),
        )

    return await run_timed_json_route(
        fetch_data=_fetch_event_detail_by_slug,
        to_response=_to_detail_by_slug_response,
        db_timing_label="api.events.detail_by_slug.db",
        total_timing_label="api.events.detail_by_slug.total",
        error_log_message="Error in SPA event detail-by-slug endpoint",
        error_detail="Failed to load event",
    )
