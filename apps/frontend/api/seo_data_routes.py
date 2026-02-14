"""API contract consumed by external SEO renderer services (SolidStart SSR)."""

from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from apps.frontend.database import db
from apps.frontend.services.seo_metadata_service import build_event_page_metadata
from apps.frontend.services.serialization_service import serialize_event_detail
from apps.frontend.utils.perf_logging import log_timing, log_timing_always, start_timer

logger = logging.getLogger(__name__)
router = APIRouter()

SEO_DATA_CACHE_CONTROL = "public, max-age=300, stale-while-revalidate=3600"


async def _load_event_detail(city_slug: str | None, event_slug: str) -> Any:
    event_detail = await db.get_event_by_slug(city_slug or "", event_slug)
    if event_detail:
        return event_detail

    if city_slug:
        # Graceful fallback for city mismatches, preserving canonicalization behavior.
        fallback = await db.get_event_by_slug("", event_slug)
        if fallback:
            return fallback

    return None


@router.get("/api/seo/events/{event_slug}")
async def get_seo_event_by_slug(
    event_slug: str,
    city_slug: str | None = Query(default=None, max_length=120),
) -> JSONResponse:
    """Return canonical event payload consumed by SSR renderer routes."""
    total_start = start_timer()
    try:
        db_start = start_timer()
        event_detail = await _load_event_detail(city_slug, event_slug)
        log_timing(logger=logger, label="api.seo.event_by_slug.db", start=db_start)

        if not event_detail:
            raise HTTPException(status_code=404, detail="Event not found")

        metadata = build_event_page_metadata(event_detail)
        payload = {
            "canonical_path": metadata["canonical_path"],
            "metadata": metadata,
            "event_detail": serialize_event_detail(
                event_detail,
                log_context=f"GET /api/seo/events/{event_slug}",
            ),
        }
        log_timing_always(logger=logger, label="api.seo.event_by_slug.total", start=total_start)
        return JSONResponse(
            content=payload,
            headers={"Cache-Control": SEO_DATA_CACHE_CONTROL},
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error in /api/seo/events/%s: %s", event_slug, exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load SEO event data") from exc
