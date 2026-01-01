"""
Local Pulse Frontend Web Application.

@summary: FastAPI server for displaying enriched event data from Cloud SQL.
"""

import logging
import os
from pathlib import Path
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import FileResponse, JSONResponse
from pydantic import BaseModel, ConfigDict, Field
from starlette.middleware.base import BaseHTTPMiddleware

from apps.frontend.api import edit_routes
from apps.frontend.config import (
    get_poster_storage_dir,
    get_settings,
    get_supabase_anon_key,
    get_supabase_browser_url,
)
from apps.frontend.database import db
from apps.frontend.services.event_service import sort_events_by_recency
from apps.frontend.services.serialization_service import (
    entity_to_dict,
    event_summary_to_dict,
    venue_to_dict,
)
from apps.shared.auth import get_current_user, get_optional_user
from apps.shared.constants import DRAFT_SIGNED_URL_TTL_SECONDS
from apps.shared.fastapi_app import configure_logging
from apps.shared.html_sanitizer import sanitize_pulse_script
from apps.shared.path_utils import normalize_storage_key
from apps.shared.sentry_config import init_sentry
from apps.shared.supabase_client import create_signed_storage_url


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    """
    Middleware to add security headers to all HTTP responses.

    Implements Content Security Policy (CSP) and other security headers
    to mitigate XSS, clickjacking, and other client-side attacks.

    @summary: Adds CSP, X-Content-Type-Options, X-Frame-Options, and
              Referrer-Policy headers to all responses.
    """

    async def dispatch(self, request: Request, call_next):
        """
        Process request and add security headers to response.

        @type request: Request
        @param request: The incoming HTTP request

        @type call_next: Callable
        @param call_next: The next middleware/handler in the chain

        @rtype: Response
        @return: The response with security headers added
        """
        response = await call_next(request)

        # Content Security Policy - restricts sources for scripts, styles, etc.
        # Note: 'unsafe-inline' needed for inline styles (CSS-in-JS patterns)
        # script-src includes CDNs used: cdnjs (GSAP, Cropper), unpkg (SplitType), apis.google.com (Google Sign-In popup), jsdelivr (Supabase)
        # frame-src allows Spotify embeds, Google Sign-In popup, and Supabase Auth
        # connect-src allows Google APIs, Cloud Run services (ingestion API), Supabase, and localhost for dev
        connect_src = "'self' https://*.googleapis.com https://*.run.app https://apis.google.com https://*.supabase.co http://localhost:* ws://localhost:* http://127.0.0.1:*"
        img_src = "'self' data: https: blob:"
        if os.getenv("LOCAL_MODE") == "true":
            img_src = f"{img_src} http://localhost:* http://127.0.0.1:*"

        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' https://cdnjs.cloudflare.com https://unpkg.com https://apis.google.com https://maps.googleapis.com https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; "
            f"img-src {img_src}; "
            "frame-src https://open.spotify.com https://accounts.google.com https://*.supabase.co; "
            f"connect-src {connect_src} https://cdnjs.cloudflare.com https://maps.googleapis.com https://cdn.jsdelivr.net; "
            "font-src 'self';"
        )

        # Prevent MIME type sniffing
        response.headers["X-Content-Type-Options"] = "nosniff"

        # Prevent clickjacking by disallowing framing
        response.headers["X-Frame-Options"] = "SAMEORIGIN"

        # Control referrer information sent with requests
        response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"

        # Enable XSS filter in browsers that support it (legacy, but doesn't hurt)
        response.headers["X-XSS-Protection"] = "1; mode=block"

        if (
            request.url.path.startswith(STATIC_PATH_PREFIXES)
            and "Cache-Control" not in response.headers
        ):
            response.headers["Cache-Control"] = STATIC_CACHE_CONTROL

        return response


# Configure logging with standardized format
configure_logging()
logger = logging.getLogger(__name__)

# Initialize Sentry for error tracking and performance monitoring
init_sentry(service_name="frontend")

settings = get_settings()

EVENTS_CACHE_MAX_AGE_SECONDS = 60
EVENTS_CACHE_SWR_SECONDS = 300
FILTERS_CACHE_MAX_AGE_SECONDS = 600
FILTERS_CACHE_SWR_SECONDS = 3600
SEARCH_QUERY_MIN_LENGTH = 2
SEARCH_QUERY_MAX_LENGTH = 200
SEARCH_LIMIT_DEFAULT = 30
SEARCH_LIMIT_MAX = 50
SEARCH_CACHE_CONTROL = "no-store"
STATIC_CACHE_MAX_AGE_SECONDS = 31536000
STATIC_CACHE_CONTROL = f"public, max-age={STATIC_CACHE_MAX_AGE_SECONDS}, immutable"
STATIC_PATH_PREFIXES = ("/static/", "/fonts/", "/assets/")
POSTER_STORAGE_DIR = Path(get_poster_storage_dir()).resolve()


def build_cache_control(max_age_seconds: int, swr_seconds: int) -> str:
    """
    Build Cache-Control header value for public endpoints.

    @type max_age_seconds: int
    @param max_age_seconds: Browser cache max-age in seconds

    @type swr_seconds: int
    @param swr_seconds: Stale-while-revalidate window in seconds

    @rtype: str
    @return: Cache-Control header value
    """
    return f"public, max-age={max_age_seconds}, stale-while-revalidate={swr_seconds}"


# Initialize FastAPI app
app = FastAPI(
    title=settings.app_name, description="Event discovery platform for Utrecht", version="1.0.0"
)

# Add security headers middleware (must be added before routes)
app.add_middleware(SecurityHeadersMiddleware)

# Note: Static file mounts removed - Vite handles static assets now
# Poster images are served from Supabase Storage


@app.get("/api/posters/{poster_path:path}")
async def get_local_poster(poster_path: str):
    """
    Serve locally stored poster images during development.

    Validates path to prevent traversal and only serves from POSTER_STORAGE_DIR.
    """
    try:
        safe_key = normalize_storage_key(poster_path)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid poster path") from None

    file_path = (POSTER_STORAGE_DIR / safe_key).resolve()
    # Use is_relative_to() for proper path containment check.
    # startswith() is vulnerable to prefix collision (e.g., /posters vs /posters2)
    if not file_path.is_relative_to(POSTER_STORAGE_DIR):
        raise HTTPException(status_code=400, detail="Invalid poster path")

    if not file_path.exists():
        raise HTTPException(status_code=404, detail="Poster not found")

    return FileResponse(
        file_path,
        headers={"Cache-Control": STATIC_CACHE_CONTROL},
    )


@app.on_event("startup")
async def startup_event():
    """
    Initialize database connection on startup.

    In visual test mode, skips database connection and uses mock data.

    @raise Exception: If database connection fails (not in visual test mode)
    """
    logger.info(f"🚀 Starting {settings.app_name}...")

    if settings.visual_test_mode:
        logger.info("🧪 VISUAL_TEST_MODE: Starting without database (mock data)")
    else:
        logger.info(f"📊 Database: {settings.database_url}")

    try:
        await db.connect()
        logger.info("✅ Startup complete!")
    except Exception as e:
        logger.error(f"❌ Startup failed: {e}")
        raise


@app.on_event("shutdown")
async def shutdown_event():
    """Close database connection on shutdown."""
    logger.info("🛑 Shutting down...")
    await db.disconnect()
    logger.info("👋 Goodbye!")


# Note: Landing page route removed - SPA handles this


# Note: Single event detail endpoint is defined below as get_spa_event_detail
# This provides the full event detail response for the SPA


class BatchEventsRequest(BaseModel):
    """Request body for batch event fetching."""

    poster_ids: list[str] = Field(..., min_length=1, max_length=10)


@app.post("/api/events/batch")
async def get_events_batch(request: BatchEventsRequest):
    """
    Batch fetch event details for multiple posters.

    Efficiently fetches multiple events in a single database query.
    Used by frontend prefetching to load adjacent cards.

    @type request: BatchEventsRequest
    @param request: Request body with list of poster IDs (max 10)

    @rtype: JSONResponse
    @return: Dictionary mapping poster_id to event data
    """
    try:
        events = await db.get_events_batch(request.poster_ids)

        # Serialize each event using the same logic as get_event_json
        result = {}
        for poster_id, event_detail in events.items():
            # Filter performers (exclude organizations/venues)
            filtered_performers = [
                p
                for p in event_detail.performers
                if "organization" not in (p.entity_type or "").lower()
                and "venue" not in (p.entity_type or "").lower()
            ]

            # Format event_datetimes array for JSON serialization
            event_datetimes_iso = None
            if event_detail.event.event_datetimes:
                event_datetimes_iso = [
                    dt.isoformat() for dt in event_detail.event.event_datetimes if dt
                ]

            # Sanitize compiled_pulse_script on output for defense-in-depth (CWE-79)
            sanitized_pulse_script = sanitize_pulse_script(
                event_detail.poster.compiled_pulse_script,
                log_context=f"POST /api/events/batch poster_id={poster_id}",
            )

            result[poster_id] = {
                "poster_id": poster_id,
                "poster": {
                    "poster_id": poster_id,
                    "compiled_pulse_script": sanitized_pulse_script,
                },
                "event": {
                    "title": event_detail.event.title,
                    "description": event_detail.event.description,
                    "event_datetime": event_detail.event.event_datetime.isoformat()
                    if event_detail.event.event_datetime
                    else None,
                    "event_datetimes": event_datetimes_iso,
                    "pricing": event_detail.event.pricing,
                    "location": event_detail.event.location,
                    "schedule": event_detail.event.schedule,
                    "event_page_url": event_detail.event.event_page_url,
                    "is_cancelled": event_detail.event.is_cancelled or False,
                    "is_sold_out": event_detail.event.is_sold_out or False,
                    "is_postponed": event_detail.event.is_postponed or False,
                    "ticketing_url": event_detail.poster.ticketing_url,
                },
                "venue": venue_to_dict(event_detail.venue),
                "performers": [entity_to_dict(p) for p in filtered_performers],
                "poster_url": event_detail.poster_url,
            }

        logger.info(f"📦 Batch API: Returning {len(result)} events")
        return JSONResponse(
            content=result,
            headers={
                "Cache-Control": build_cache_control(
                    EVENTS_CACHE_MAX_AGE_SECONDS,
                    EVENTS_CACHE_SWR_SECONDS,
                )
            },
        )

    except Exception as e:
        logger.error(f"Error in batch fetch: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


# Note: /about route removed - SPA handles this page


@app.get("/favicon.ico")
async def favicon():
    """
    Favicon endpoint - returns 204 No Content to suppress 404 errors.

    @rtype: Response
    @return: 204 No Content response
    """
    from fastapi.responses import Response

    return Response(status_code=204)


# =============================================================================
# Auth Configuration API (exposes auth mode and keys to frontend)
# =============================================================================


@app.get("/api/auth/config")
async def get_auth_config():
    """
    Get authentication configuration for frontend.

    Returns Supabase auth configuration.

    @rtype: dict
    @return: Supabase URL and anon key
    """
    return {
        "provider": "supabase",
        "supabase_url": get_supabase_browser_url(),
        "supabase_anon_key": get_supabase_anon_key(),
    }


# =============================================================================
# User Profile API
# =============================================================================


@app.get("/api/users/me")
async def get_current_user_profile(user: dict = Depends(get_current_user)):  # noqa: B008
    """
    Get current user's profile.

    @type user: dict
    @param user: Authenticated user from auth dependency

    @rtype: dict
    @return: User profile with likes
    """
    profile = await db.get_user_profile(user["id"])
    likes = await db.get_user_likes(user["id"])

    return {
        "id": user["id"],
        "email": user["email"],
        "display_name": profile.get("display_name") if profile else None,
        "likes_count": len(likes),
        "likes": likes,
    }


@app.get("/api/drafts/{draft_id}/image-url")
async def get_draft_image_url(
    draft_id: UUID,
    user: dict = Depends(get_current_user),  # noqa: B008
):
    """
    Get a signed URL for a user's draft image.

    @type draft_id: UUID
    @param draft_id: Draft ID (UUID)

    @type user: dict
    @param user: Authenticated user from auth dependency

    @rtype: dict
    @return: Signed URL payload
    """
    user_email = user.get("email")
    if not user_email:
        raise HTTPException(status_code=401, detail="Token missing email claim")

    if not db.pool:
        raise HTTPException(status_code=500, detail="Database unavailable")

    async with db.pool.acquire() as conn:
        row = await conn.fetchrow(
            """
            SELECT image_storage_path
            FROM poster_drafts
            WHERE id = $1
              AND user_email = $2
            LIMIT 1
            """,
            draft_id,
            user_email,
        )

    if not row or not row["image_storage_path"]:
        raise HTTPException(status_code=404, detail="Draft image not found")

    try:
        signed_url = await create_signed_storage_url("drafts", row["image_storage_path"])
    except Exception as e:
        logger.error(
            "Failed to create signed draft URL for %s",
            draft_id,
            exc_info=True,
        )
        raise HTTPException(status_code=500, detail="Failed to create signed URL") from e

    return {
        "signed_url": signed_url,
        "expires_in": DRAFT_SIGNED_URL_TTL_SECONDS,
    }


# =============================================================================
# Event Likes API
# =============================================================================


@app.get("/api/events/{poster_id}/like")
async def check_like(poster_id: str, user: dict = Depends(get_optional_user)):  # noqa: B008
    """
    Check if current user has liked an event.

    @type poster_id: str
    @param poster_id: Poster ID (UUID)

    @type user: dict
    @param user: Optional authenticated user

    @rtype: dict
    @return: Like status and count
    """
    like_count = await db.get_poster_like_count(poster_id)

    if user:
        like = await db.get_like(user["id"], poster_id)
        return {"liked": like is not None, "count": like_count}

    return {"liked": False, "count": like_count}


@app.post("/api/events/{poster_id}/like")
async def toggle_like(poster_id: str, user: dict = Depends(get_current_user)):  # noqa: B008
    """
    Toggle like on an event (like if not liked, unlike if already liked).

    Uses atomic database operation to prevent race conditions from concurrent requests.

    @type poster_id: str
    @param poster_id: Poster ID (UUID)

    @type user: dict
    @param user: Authenticated user

    @rtype: dict
    @return: New like status
    """
    # Use atomic toggle_like method to avoid TOCTOU race conditions
    liked, _ = await db.toggle_like(user["id"], poster_id)

    count = await db.get_poster_like_count(poster_id)

    return {"liked": liked, "count": count}


@app.delete("/api/events/{poster_id}/like")
async def remove_like(poster_id: str, user: dict = Depends(get_current_user)):  # noqa: B008
    """
    Remove like from an event.

    @type poster_id: str
    @param poster_id: Poster ID (UUID)

    @type user: dict
    @param user: Authenticated user

    @rtype: dict
    @return: Result status
    """
    deleted = await db.delete_like(user["id"], poster_id)
    count = await db.get_poster_like_count(poster_id)

    return {"deleted": deleted, "count": count}


# =============================================================================
# SPA API Endpoints (for Solid.js frontend)
# =============================================================================


class EventsQueryParams(BaseModel):
    """Query parameters for SPA events endpoint."""

    city: str | None = Field(None, description="Filter by city name")
    event_type: str | None = Field(None, description="Filter by event type")
    genre: str | None = Field(None, description="Filter by genre(s) - comma-separated")
    venue: str | None = Field(None, description="Filter by venue name")
    date_bucket: str | None = Field(None, description="Filter by date bucket")
    limit: int = Field(50, ge=1, le=100, description="Maximum events to return")
    offset: int = Field(0, ge=0, description="Offset for pagination")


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


@app.get("/api/events")
async def get_spa_events(
    city: str | None = Query(None),
    event_type: str | None = Query(None),
    genre: str | None = Query(None),
    venue: str | None = Query(None),
    date_bucket: str | None = Query(None),
    limit: int = Query(50, ge=1, le=100),
    offset: int = Query(0, ge=0),
):
    """
    Get paginated events for SPA landing page.

    Returns event summaries with pagination info for the Solid.js frontend.
    Uses the same filtering logic as the Jinja2 landing page.

    @type city: Optional[str]
    @param city: Filter by city name (case-insensitive)

    @type event_type: Optional[str]
    @param event_type: Filter by event type (music, art, activism, etc.)

    @type genre: Optional[str]
    @param genre: Filter by genre/tag hint(s) - comma-separated

    @type venue: Optional[str]
    @param venue: Filter by venue name (case-insensitive)

    @type date_bucket: Optional[str]
    @param date_bucket: Filter by date bucket: 'today', 'this_week', 'next_week'

    @type limit: int
    @param limit: Maximum number of events (1-100, default 50)

    @type offset: int
    @param offset: Pagination offset (default 0)

    @rtype: JSONResponse
    @return: JSON with events array, total count, and has_more flag
    """
    try:
        # Fetch ALL matching events (no DB limit) because we need to sort in Python
        # before pagination. The DB orders by event_datetime DESC, but we need
        # upcoming events first (ASC) then past events (DESC). Applying a DB limit
        # before Python sorting would return incorrect results for non-first pages.
        events = await db.get_all_events(
            limit=10000,  # High limit to get all matching events
            city=city,
            event_type=event_type,
            genre=genre,
            venue=venue,
            date_bucket=date_bucket,
        )

        # Sort events: upcoming first (ascending), then past (descending)
        events = sort_events_by_recency(events)

        # Now paginate the correctly sorted list
        page_events = events[offset : offset + limit + 1]

        # Check if there are more events beyond this page
        has_more = len(page_events) > limit
        if has_more:
            page_events = page_events[:limit]
        events = page_events

        events_json = [event_summary_to_dict(event) for event in events]

        logger.info(
            f"📡 SPA API: Returning {len(events_json)} events (offset={offset}, has_more={has_more})"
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

    except Exception as e:
        logger.error(f"Error in SPA events endpoint: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to load events: {str(e)}") from e


@app.post("/api/events/search")
async def search_spa_events(
    request: SearchEventsRequest,
    _user: dict = Depends(get_current_user),  # noqa: B008
):
    """
    Search events for SPA landing page.

    Requires authentication and performs full-text search on search_blob.full_text.
    """
    try:
        events = await db.search_events(request.query, request.limit)
        events_json = [event_summary_to_dict(event) for event in events]
        has_more = len(events_json) >= request.limit

        return JSONResponse(
            content={
                "events": events_json,
                "count": len(events_json),
                "has_more": has_more,
            },
            headers={"Cache-Control": SEARCH_CACHE_CONTROL},
        )

    except Exception as e:
        logger.error(f"Error in SPA search endpoint: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to search events") from e


@app.get("/api/events/{poster_id}")
async def get_spa_event_detail(poster_id: str):
    """
    Get detailed event info for SPA event detail page.

    Returns full event details including poster, venue, performers, and pulse script.

    @type poster_id: str
    @param poster_id: Poster UUID

    @rtype: JSONResponse
    @return: Full event detail JSON
    """
    try:
        event_detail = await db.get_event_detail(poster_id)
        if not event_detail:
            raise HTTPException(status_code=404, detail="Event not found")

        # Filter performers (exclude organizations/venues)
        filtered_performers = [
            p
            for p in event_detail.performers
            if "organization" not in (p.entity_type or "").lower()
            and "venue" not in (p.entity_type or "").lower()
        ]

        # Serialize performers
        performers_json = []
        for p in filtered_performers:
            performers_json.append(
                {
                    "entity_id": str(p.entity_id),
                    "name": p.name,
                    "entity_type": p.entity_type,
                    "confidence": p.confidence,
                    "is_musical": p.is_musical,
                    "description": p.description,
                    "event_role": p.event_role,
                    "social_media": p.social_media,
                    "google_places": p.google_places,
                    "spotify": p.spotify,
                    "google_kg": p.google_kg,
                    "enriched_at": p.enriched_at.isoformat() if p.enriched_at else None,
                }
            )

        # Serialize venue
        venue_json = None
        if event_detail.venue:
            v = event_detail.venue
            venue_json = {
                "entity_id": str(v.entity_id),
                "name": v.name,
                "entity_type": v.entity_type,
                "confidence": v.confidence,
                "is_musical": v.is_musical,
                "description": v.description,
                "event_role": v.event_role,
                "social_media": v.social_media,
                "google_places": v.google_places,
                "spotify": v.spotify,
                "google_kg": v.google_kg,
                "enriched_at": v.enriched_at.isoformat() if v.enriched_at else None,
            }

        # Sanitize pulse script
        sanitized_pulse_script = sanitize_pulse_script(
            event_detail.poster.compiled_pulse_script,
            log_context=f"GET /api/events/{poster_id}",
        )

        # Build response
        response_data = {
            "poster": {
                "poster_id": str(event_detail.poster.poster_id),
                "file_path": event_detail.poster.file_path,
                "status": event_detail.poster.status,
                "poster_text": event_detail.poster.poster_text,
                "overall_theme": event_detail.poster.overall_theme,
                "visual_style": event_detail.poster.visual_style,
                "atmosphere": event_detail.poster.atmosphere,
                "atmosphere_tags": event_detail.poster.atmosphere_tags,
                "target_audience": event_detail.poster.target_audience,
                "audience_tags": event_detail.poster.audience_tags,
                "website_url": event_detail.poster.website_url,
                "website_source": event_detail.poster.website_source,
                "user_provided_urls": event_detail.poster.user_provided_urls,
                "ticketing_url": event_detail.poster.ticketing_url,
                "vision_status": None,
                "vision_completed_at": None,
                "enriched_at": event_detail.poster.enriched_at.isoformat()
                if event_detail.poster.enriched_at
                else None,
                "uploaded_by": event_detail.poster.uploaded_by,
                "compiled_pulse_script": sanitized_pulse_script,
            },
            "event": {
                "event_id": str(event_detail.event.event_id),
                "title": event_detail.event.title,
                "description": event_detail.event.description,
                "schedule": event_detail.event.schedule,
                "event_datetime": event_detail.event.event_datetime.isoformat()
                if event_detail.event.event_datetime
                else None,
                "event_datetimes": [
                    dt.isoformat() for dt in event_detail.event.event_datetimes if dt
                ]
                if event_detail.event.event_datetimes
                else None,
                "location": event_detail.event.location,
                "performers": event_detail.event.performers,
                "pricing": event_detail.event.pricing,
                "event_page_url": event_detail.event.event_page_url,
                "is_recurring": event_detail.event.is_recurring,
                "recurrence_pattern": event_detail.event.recurrence_pattern,
                "is_cancelled": event_detail.event.is_cancelled or False,
                "is_sold_out": event_detail.event.is_sold_out or False,
                "is_postponed": event_detail.event.is_postponed or False,
                "is_multi_day": event_detail.event.is_multi_day,
                "is_series_instance": event_detail.event.is_series_instance,
                "series_name": event_detail.event.series_name,
            },
            "performers": performers_json,
            "venue": venue_json,
            "poster_url": event_detail.poster_url,
        }

        logger.info(
            f"📡 SPA API: Returning event detail for {poster_id} ({len(performers_json)} performers)"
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
    except Exception as e:
        logger.error(f"Error in SPA event detail endpoint: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to load event: {str(e)}") from e


# -----------------------------------------------------------------------------
# SPA Filter Options Endpoint
# -----------------------------------------------------------------------------


@app.get("/api/filters")
async def get_spa_filter_options():
    """
    Get available filter options for the SPA.

    Returns distinct values for cities, event_types, genres, and venues
    that exist in the database. Used to populate filter dropdowns.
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
    except Exception as e:
        logger.error(f"Error fetching filter options: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail="Failed to load filter options") from e


# Include edit routes
app.include_router(edit_routes.router)


@app.get("/health")
async def health_check():
    """
    Health check endpoint.

    @rtype: dict
    @return: Health status
    """
    # Test database connection
    db_status = "disconnected"
    try:
        if db.pool:
            async with db.pool.acquire() as conn:
                await conn.fetchval("SELECT 1")
            db_status = "connected"
        else:
            db_status = "no_pool"
    except Exception as e:
        # Health check endpoints must always return a response, even when database is unavailable.
        # This allows monitoring systems to detect degraded state without causing cascading failures.
        # The error is logged for debugging, but we return a degraded status instead of raising.
        logger.error(f"Health check database test failed: {e}")
        db_status = f"error: {str(e)}"

    return {
        "status": "healthy" if db_status == "connected" else "degraded",
        "service": settings.app_name,
        "database": db_status,
    }


if __name__ == "__main__":
    import os

    import uvicorn

    # Bind to all interfaces for container deployment (required for Docker/Cloud Run)
    host = os.environ.get("HOST", "0.0.0.0")  # nosec B104
    port = int(os.environ.get("PORT", "8000"))
    uvicorn.run("main:app", host=host, port=port, reload=settings.debug, log_level="info")
