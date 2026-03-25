"""Dedicated REST read surface for the Local Pulse CLI."""

import logging
from typing import Literal

from fastapi import APIRouter, HTTPException, Query
from pydantic import BaseModel, ConfigDict, Field, model_validator

from local_pulse.backend.read_service import (
    AVAILABLE_DETAIL_SECTIONS,
    get_event_detail_payload,
    get_event_summary_payload,
    search_event_cards,
)
from local_pulse.mcp.services.ingest_policy import (
    INGEST_DIRECTIVES_VERSION,
    cached_ingest_directives_payload,
)
from local_pulse.public_runtime.api._route_helpers import json_with_cache, run_timed_json_route
from local_pulse.public_runtime.api.route_constants import (
    EVENTS_CACHE_MAX_AGE_SECONDS,
    EVENTS_CACHE_SWR_SECONDS,
    SEARCH_CACHE_CONTROL,
)
from local_pulse.public_runtime.services.seo_url_service import to_absolute_url
from local_pulse.public_runtime.utils.time_window import resolve_timezone_name

logger = logging.getLogger(__name__)
router = APIRouter()

CLI_API_VERSION = "v1"
CLI_SEARCH_LIMIT_DEFAULT = 10
CLI_SEARCH_LIMIT_MAX = 25
CLI_SEARCH_WINDOW_MAX = 200
CLI_DETAIL_SECTIONS_MAX = len(AVAILABLE_DETAIL_SECTIONS)
CLI_DETAIL_TEXT_MAX_CHARS = 4_000


def _events_cache_control() -> str:
    return (
        f"public, max-age={EVENTS_CACHE_MAX_AGE_SECONDS}, "
        f"stale-while-revalidate={EVENTS_CACHE_SWR_SECONDS}"
    )


class CliSearchRequest(BaseModel):
    """Query params for CLI search endpoint."""

    model_config = ConfigDict(str_strip_whitespace=True)

    query: str = Field(..., min_length=1, max_length=200)
    time_intent: Literal["today", "weekend", "upcoming"] | None = None
    city: str | None = Field(default=None, min_length=1, max_length=120)
    timezone: str | None = Field(default=None, max_length=64)
    limit: int = Field(default=CLI_SEARCH_LIMIT_DEFAULT, ge=1, le=CLI_SEARCH_LIMIT_MAX)
    cursor: int = Field(default=0, ge=0)

    @model_validator(mode="after")
    def validate_timezone(self) -> "CliSearchRequest":
        if self.timezone and not self.time_intent:
            raise ValueError("timezone is only supported when time_intent is provided")
        if self.timezone:
            resolve_timezone_name(self.timezone)
        return self


@router.get("/api/cli/info")
async def get_cli_info() -> dict[str, object]:
    """Return static metadata for the CLI surface."""
    return {
        "version": CLI_API_VERSION,
        "mode": "read_write",
        "surface": "rest",
        "ingest_directives_version": INGEST_DIRECTIVES_VERSION,
        "links": {
            "onboarding_url": to_absolute_url("/dev"),
            "website_url": to_absolute_url("/"),
        },
    }


@router.get("/api/cli/directives")
async def get_cli_directives() -> object:
    """Return CLI ingest directives over REST."""
    return json_with_cache(
        dict(cached_ingest_directives_payload()),
        cache_control=SEARCH_CACHE_CONTROL,
    )


@router.get("/api/cli/events/search")
async def search_cli_events(
    query: str = Query(..., min_length=1, max_length=200),
    time_intent: Literal["today", "weekend", "upcoming"] | None = Query(default=None),
    city: str | None = Query(default=None, min_length=1, max_length=120),
    timezone: str | None = Query(default=None, max_length=64),
    limit: int = Query(default=CLI_SEARCH_LIMIT_DEFAULT, ge=1, le=CLI_SEARCH_LIMIT_MAX),
    cursor: int = Query(default=0, ge=0),
) -> object:
    """Search events for CLI consumers using compact cards and cursor pagination."""
    request = CliSearchRequest(
        query=query,
        time_intent=time_intent,
        city=city,
        timezone=timezone,
        limit=limit,
        cursor=cursor,
    )

    async def _fetch_search() -> dict[str, object]:
        return await search_event_cards(
            query=request.query,
            limit=request.limit,
            cursor=request.cursor,
            max_search_window=CLI_SEARCH_WINDOW_MAX,
            time_intent=request.time_intent,
            city=request.city,
            timezone=request.timezone,
        )

    def _to_response(payload: dict[str, object]):
        return json_with_cache(payload, cache_control=SEARCH_CACHE_CONTROL)

    return await run_timed_json_route(
        fetch_data=_fetch_search,
        to_response=_to_response,
        db_timing_label="api.cli.search.db",
        total_timing_label="api.cli.search.total",
        error_log_message="Error in CLI search endpoint",
        error_detail="Failed to search events",
    )


@router.get("/api/cli/events/{poster_id}/summary")
async def get_cli_event_summary(poster_id: str) -> object:
    """Return a compact event summary for CLI consumers."""

    async def _fetch_summary():
        payload = await get_event_summary_payload(poster_id)
        if payload is None:
            raise HTTPException(status_code=404, detail="Event not found")
        return payload

    def _to_response(payload: dict[str, object]):
        return json_with_cache(payload, cache_control=_events_cache_control())

    return await run_timed_json_route(
        fetch_data=_fetch_summary,
        to_response=_to_response,
        db_timing_label="api.cli.event_summary.db",
        total_timing_label="api.cli.event_summary.total",
        error_log_message="Error in CLI event summary endpoint",
        error_detail="Failed to load event",
    )


@router.get("/api/cli/events/{poster_id}")
async def get_cli_event_detail(
    poster_id: str,
    sections: str | None = Query(default=None, max_length=200),
) -> object:
    """Return sectioned event detail for CLI consumers."""
    requested_sections = (
        [part.strip() for part in sections.split(",") if part.strip()]
        if sections
        else AVAILABLE_DETAIL_SECTIONS
    )

    async def _fetch_detail():
        try:
            payload = await get_event_detail_payload(
                poster_id=poster_id,
                sections=requested_sections,
                max_detail_sections=CLI_DETAIL_SECTIONS_MAX,
                max_detail_text_chars=CLI_DETAIL_TEXT_MAX_CHARS,
            )
        except ValueError as exc:
            raise HTTPException(status_code=400, detail=str(exc)) from exc
        if payload is None:
            raise HTTPException(status_code=404, detail="Event not found")
        return payload

    def _to_response(payload: dict[str, object]):
        return json_with_cache(payload, cache_control=_events_cache_control())

    return await run_timed_json_route(
        fetch_data=_fetch_detail,
        to_response=_to_response,
        db_timing_label="api.cli.event_detail.db",
        total_timing_label="api.cli.event_detail.total",
        error_log_message="Error in CLI event detail endpoint",
        error_detail="Failed to load event",
    )
