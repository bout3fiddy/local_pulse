"""API contract consumed by external SEO renderer services (SolidStart SSR)."""

import logging

from fastapi import APIRouter, HTTPException, Query
from fastapi.responses import JSONResponse

from local_pulse.public_runtime.api.route_constants import SEO_CACHE_CONTROL
from local_pulse.public_runtime.services.seo_event_lookup_service import load_event_detail_by_slug
from local_pulse.public_runtime.services.seo_metadata_service import build_event_page_metadata
from local_pulse.public_runtime.services.serialization_service import serialize_event_detail
from local_pulse.public_runtime.utils.event_expiration import is_event_expired
from local_pulse.public_runtime.utils.perf_logging import log_timing, log_timing_always, start_timer

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/api/seo/events/{event_slug}")
async def get_seo_event_by_slug(
    event_slug: str,
    city_slug: str | None = Query(default=None, max_length=120),
) -> JSONResponse:
    """Return canonical event payload consumed by SSR renderer routes."""
    total_start = start_timer()
    try:
        db_start = start_timer()
        event_detail = await load_event_detail_by_slug(city_slug, event_slug)
        log_timing(logger=logger, label="api.seo.event_by_slug.db", start=db_start)

        if not event_detail:
            raise HTTPException(status_code=404, detail="Event not found")

        if is_event_expired(
            event_detail.event.event_datetime,
            event_detail.event.event_datetimes,
        ):
            raise HTTPException(status_code=410, detail="Event expired")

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
            headers={"Cache-Control": SEO_CACHE_CONTROL},
        )
    except HTTPException:
        raise
    except Exception as exc:
        logger.error("Error in /api/seo/events/%s: %s", event_slug, exc, exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load SEO event data") from exc
