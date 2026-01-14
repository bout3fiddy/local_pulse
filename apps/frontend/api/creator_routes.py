"""Curator and artist profile routes."""

from __future__ import annotations

import logging
from typing import Any
from uuid import UUID

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from apps.frontend.api.route_constants import (
    EVENTS_CACHE_MAX_AGE_SECONDS,
    EVENTS_CACHE_SWR_SECONDS,
    SEARCH_LIMIT_DEFAULT,
    SEARCH_LIMIT_MAX,
    build_cache_control,
)
from apps.frontend.database import db
from apps.frontend.models import CuratorProfile
from apps.frontend.services.curator_service import resolve_curator_avatar_urls
from apps.frontend.services.serialization_service import event_summary_to_dict
from apps.frontend.utils.perf_logging import log_timing, log_timing_always, start_timer
from apps.shared.constants import DEFAULT_CURATOR_DISPLAY_NAME

logger = logging.getLogger(__name__)
router = APIRouter()


def _paginate_events(events: list[Any], limit: int) -> tuple[list[Any], bool]:
    has_more = len(events) > limit
    return (events[:limit], has_more) if has_more else (events, has_more)


@router.get("/api/curators/{curator_id}")
async def get_curator_profile(
    curator_id: UUID,
    limit: int = Query(SEARCH_LIMIT_DEFAULT, ge=1, le=SEARCH_LIMIT_MAX),
    offset: int = Query(0, ge=0),
) -> JSONResponse:
    total_start = start_timer()
    try:
        profile_start = start_timer()
        profile = await db.get_user_profile(str(curator_id))
        log_timing(logger=logger, label="api.curators.profile.db", start=profile_start)
        if not profile:
            raise HTTPException(status_code=404, detail="Curator not found")

        curator = CuratorProfile(
            curator_id=str(curator_id),
            display_name=profile.get("display_name") or DEFAULT_CURATOR_DISPLAY_NAME,
            avatar_url=profile.get("avatar_url"),
        )
        await resolve_curator_avatar_urls(curator)

        events_start = start_timer()
        events = await db.get_curator_events(
            str(curator_id),
            limit=limit + 1,
            offset=offset,
        )
        log_timing(logger=logger, label="api.curators.events.db", start=events_start)

        events_page, has_more = _paginate_events(events, limit)
        events_json = [event_summary_to_dict(event) for event in events_page]

        log_timing_always(logger=logger, label="api.curators.total", start=total_start)
        return JSONResponse(
            content={
                "curator": curator.model_dump(),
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
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Failed to fetch curator profile: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load curator profile") from exc


@router.get("/api/artists/{artist_slug}")
async def get_artist_profile(
    artist_slug: str,
    limit: int = Query(SEARCH_LIMIT_DEFAULT, ge=1, le=SEARCH_LIMIT_MAX),
    offset: int = Query(0, ge=0),
) -> JSONResponse:
    total_start = start_timer()
    try:
        profile_start = start_timer()
        artist = await db.get_artist_profile(artist_slug)
        log_timing(logger=logger, label="api.artists.profile.db", start=profile_start)
        if not artist:
            raise HTTPException(status_code=404, detail="Artist not found")

        events_start = start_timer()
        events = await db.get_artist_events(
            artist_slug,
            limit=limit + 1,
            offset=offset,
        )
        log_timing(logger=logger, label="api.artists.events.db", start=events_start)

        events_page, has_more = _paginate_events(events, limit)
        events_json = [event_summary_to_dict(event) for event in events_page]

        log_timing_always(logger=logger, label="api.artists.total", start=total_start)
        return JSONResponse(
            content={
                "artist": artist,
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
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Failed to fetch artist profile: %s", exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load artist profile") from exc
