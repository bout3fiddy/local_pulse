"""Venue autocomplete endpoints for publish flow."""

import logging
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from local_pulse.public_runtime.api.auth import verify_auth_token
from local_pulse.public_runtime.services.venue_autocomplete_service import fetch_venue_suggestions
from local_pulse.shared.entity_limits import MAX_LOCATION_HINT_LENGTH
from local_pulse.shared.venue_constants import (
    VENUE_AUTOCOMPLETE_MAX_RESULTS,
    VENUE_AUTOCOMPLETE_MIN_QUERY_LENGTH,
)

logger = logging.getLogger(__name__)
router = APIRouter()


class VenueSuggestion(BaseModel):
    """Autocomplete suggestion returned by venue providers."""

    model_config = ConfigDict(str_strip_whitespace=True)

    name: str | None = None
    address: str = Field(default="")
    label: str
    place_id: str | None = None
    google_maps_uri: str | None = None
    provider: str | None = None


class VenueAutocompleteResponse(BaseModel):
    """Response payload for venue autocomplete."""

    suggestions: list[VenueSuggestion]


@router.get("/api/venues/autocomplete")
async def venue_autocomplete(
    query: Annotated[str, Query(min_length=1, max_length=MAX_LOCATION_HINT_LENGTH)],
    user_email: str = Depends(verify_auth_token),
) -> JSONResponse:
    """
    Provide venue autocomplete suggestions.

    @param query: Search string for venues/addresses
    @param user_email: Authenticated user email
    @return: JSONResponse with suggestions list
    """
    _ = user_email
    cleaned = query.strip()
    if len(cleaned) < VENUE_AUTOCOMPLETE_MIN_QUERY_LENGTH:
        return JSONResponse(content=VenueAutocompleteResponse(suggestions=[]).model_dump())

    try:
        suggestions = await fetch_venue_suggestions(
            query=cleaned,
            max_results=VENUE_AUTOCOMPLETE_MAX_RESULTS,
        )
    except Exception as exc:
        logger.error("Venue autocomplete failed: %s", exc, exc_info=True)
        raise HTTPException(
            status_code=500,
            detail="Failed to fetch venue suggestions",
        ) from exc

    response = VenueAutocompleteResponse(suggestions=suggestions)
    return JSONResponse(content=response.model_dump())
