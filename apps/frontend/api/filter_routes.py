"""Filter option routes for the frontend API."""

from __future__ import annotations

import logging
import time
from dataclasses import dataclass

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from apps.frontend.api.error_responses import raise_internal_error
from apps.frontend.api.route_constants import (
    FILTERS_CACHE_MAX_AGE_SECONDS,
    FILTERS_CACHE_SWR_SECONDS,
    build_cache_control,
)
from apps.frontend.database import db
from apps.frontend.models import FilterOptions
from apps.frontend.utils.perf_logging import log_timing, log_timing_always, start_timer

logger = logging.getLogger(__name__)
router = APIRouter()

FILTER_CACHE_TTL_SECONDS = 300  # 5 minutes


@dataclass
class FilterCacheEntry:
    """Cache entry for filter options."""

    value: FilterOptions
    expires_at: float


_filter_cache: FilterCacheEntry | None = None


async def _get_filter_options_cached(*, bust: bool) -> FilterOptions:
    """Get filter options with in-memory caching.

    Args:
        bust: If True, bypass cache and fetch fresh data.

    Returns:
        Cached or freshly fetched filter options.
    """
    global _filter_cache

    now = time.time()

    if not bust and _filter_cache is not None and _filter_cache.expires_at > now:
        return _filter_cache.value

    db_start = start_timer()
    filter_options = await db.get_filter_options()
    log_timing(logger=logger, label="api.filters.db", start=db_start)
    _filter_cache = FilterCacheEntry(
        value=filter_options,
        expires_at=now + FILTER_CACHE_TTL_SECONDS,
    )
    return filter_options


@router.get("/api/filters")
async def get_spa_filter_options() -> JSONResponse:
    """
    Get available filter options for the SPA.
    """
    total_start = start_timer()
    try:
        filter_options = await _get_filter_options_cached(bust=False)

        log_timing_always(logger=logger, label="api.filters.total", start=total_start)
        return JSONResponse(
            content={
                "cities": filter_options.cities,
                "event_types": filter_options.event_types,
                "genres": filter_options.genres,
                "venues": filter_options.venues,
            },
            headers={
                "Cache-Control": build_cache_control(
                    FILTERS_CACHE_MAX_AGE_SECONDS,
                    FILTERS_CACHE_SWR_SECONDS,
                )
            },
        )
    except Exception as exc:
        raise_internal_error(
            logger=logger,
            exc=exc,
            log_message="Error fetching filter options",
            detail="Failed to load filter options",
        )
