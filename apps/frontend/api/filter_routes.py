"""Filter option routes for the frontend API."""

from __future__ import annotations

import logging

from fastapi import APIRouter
from fastapi.responses import JSONResponse

from apps.frontend.api.error_responses import raise_internal_error
from apps.frontend.api.route_constants import (
    FILTERS_CACHE_MAX_AGE_SECONDS,
    FILTERS_CACHE_SWR_SECONDS,
    build_cache_control,
)
from apps.frontend.database import db

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/api/filters")
async def get_spa_filter_options() -> JSONResponse:
    """
    Get available filter options for the SPA.
    """
    try:
        filter_options = await db.get_filter_options()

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
