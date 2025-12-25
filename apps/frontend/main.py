"""
Local Pulse Frontend Web Application.

@summary: FastAPI server for displaying enriched event data from Cloud SQL.
"""

import hashlib
import logging
import os
import re
import unicodedata
from datetime import datetime
from pathlib import Path
from typing import Optional
from zoneinfo import ZoneInfo

from dateutil import parser as dateutil_parser
from fastapi import Depends, FastAPI, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from fastapi.staticfiles import StaticFiles
from fastapi.templating import Jinja2Templates
from pydantic import BaseModel, Field
from starlette.middleware.base import BaseHTTPMiddleware

from apps.frontend.api import edit_routes
from apps.frontend.config import (
    get_google_places_api_key,
    get_settings,
    get_supabase_anon_key,
    get_supabase_url,
)
from apps.frontend.database import db
from apps.shared.auth import get_current_user, get_optional_user
from apps.shared.constants import (
    MAX_SLUG_SUFFIX_ATTEMPTS,
    MIN_CITY_NAME_LENGTH,
    MIN_TEXT_LENGTH_FOR_DATE,
)
from apps.shared.html_sanitizer import sanitize_pulse_script
from apps.shared.sentry_config import init_sentry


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

        response.headers["Content-Security-Policy"] = (
            "default-src 'self'; "
            "script-src 'self' https://cdnjs.cloudflare.com https://unpkg.com https://apis.google.com https://maps.googleapis.com https://cdn.jsdelivr.net; "
            "style-src 'self' 'unsafe-inline' https://cdnjs.cloudflare.com; "
            "img-src 'self' data: https: blob:; "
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

        return response


# Configure logging
logging.basicConfig(
    level=logging.INFO, format="%(asctime)s - %(name)s - %(levelname)s - %(message)s"
)
logger = logging.getLogger(__name__)

# Initialize Sentry for error tracking and performance monitoring
init_sentry(service_name="frontend")

settings = get_settings()

# Initialize FastAPI app
app = FastAPI(
    title=settings.app_name, description="Event discovery platform for Utrecht", version="1.0.0"
)

# Add security headers middleware (must be added before routes)
app.add_middleware(SecurityHeadersMiddleware)

# Get directory paths
BASE_DIR = Path(__file__).resolve().parent

# Mount local poster storage for development (BEFORE /static to avoid path interception)
# In LOCAL_MODE, always mount local storage regardless of GCS_BUCKET_NAME
if os.getenv("LOCAL_MODE") == "true":
    storage_base = os.getenv("POSTER_STORAGE_DIR", "storage/posters")
    # Files are stored in {storage_base}/accepted/, so mount that directory
    local_poster_dir = os.path.join(storage_base, "accepted")
    if os.path.exists(local_poster_dir):
        app.mount("/static/posters", StaticFiles(directory=local_poster_dir), name="local_posters")
        logger.info(f"📁 Mounted local posters (LOCAL_MODE=true): {local_poster_dir}")
    else:
        logger.warning(f"⚠️  Local poster directory not found: {local_poster_dir}")

# Mount static files (AFTER /static/posters so more specific paths are matched first)
app.mount("/static", StaticFiles(directory=str(BASE_DIR / "static")), name="static")

# Setup templates
templates = Jinja2Templates(directory=str(BASE_DIR / "templates"))


# Add custom Jinja filters
def safe_dict(value):
    """
    Return value if it's a dict, otherwise None.

    @type value: any
    @param value: Value to check

    @rtype: dict or None
    @return: Value if dict, otherwise None
    """
    return value if isinstance(value, dict) else None


def format_entity_type(value):
    """
    Format entity type: visual_artist → Visual Artist.

    @type value: str
    @param value: Entity type string

    @rtype: str
    @return: Formatted entity type
    """
    if not value:
        return value
    return value.replace("_", " ").title()


def create_slug(text: str, max_length: int = 50) -> str:
    """
    Create URL-friendly slug from text.

    Converts text to lowercase, removes special characters, replaces spaces with hyphens.
    Handles Unicode characters by normalizing them.

    @type text: str
    @param text: Text to convert to slug

    @type max_length: int
    @param max_length: Maximum length of slug (default: 50)

    @rtype: str
    @return: URL-friendly slug
    """
    if not text:
        return ""

    # Normalize Unicode characters (e.g., é -> e)
    text = unicodedata.normalize("NFKD", text)

    # Convert to lowercase and remove non-ASCII characters
    text = text.encode("ascii", "ignore").decode("ascii").lower()

    # Replace spaces and underscores with hyphens
    text = re.sub(r"[\s_]+", "-", text)

    # Remove all non-alphanumeric characters except hyphens
    text = re.sub(r"[^a-z0-9\-]", "", text)

    # Replace multiple hyphens with single hyphen
    text = re.sub(r"-+", "-", text)

    # Remove leading/trailing hyphens
    text = text.strip("-")

    # Truncate to max_length
    if len(text) > max_length:
        text = text[:max_length].rstrip("-")

    return text


def compute_resolved_slugs(
    events,
) -> tuple[dict[str, str], dict[tuple[str | None, str], list[str]]]:
    """
    Compute collision-resolved slugs for all events.

    When multiple events share the same title and city, their slugs are made
    unique by appending a poster_id suffix (e.g., "event-title-12345678").
    This ensures each event has a unique URL path.

    @type events: list
    @param events: List of event summary objects with poster_id, title, venue_city

    @rtype: tuple[dict[str, str], dict[tuple[str | None, str], list[str]]]
    @return: Tuple of (resolved_slugs dict, slug_usage dict)
        - resolved_slugs: Dictionary mapping poster_id -> resolved event slug
        - slug_usage: Dictionary mapping (city_slug, event_slug) -> list of poster_ids
    """
    # Key: (city_slug, event_slug) tuple, Value: list of poster_ids using this slug
    slug_usage: dict[tuple[str | None, str], list[str]] = {}
    # Map poster_id -> resolved event slug
    resolved_slugs: dict[str, str] = {}

    for event in events:
        # Generate base slug from title
        event_slug = create_slug(event.title)
        city_slug = None

        # Extract city slug if available
        if event.venue_city:
            city_slug = create_slug(event.venue_city)

        # Check for slug collision
        slug_key = (city_slug, event_slug)
        if slug_key in slug_usage:
            # Collision detected - append poster_id suffix for uniqueness
            slug_usage[slug_key].append(event.poster_id)

            # Generate unique slug by appending poster_id suffix
            poster_suffix = event.poster_id[:8]
            event_slug_unique = f"{event_slug}-{poster_suffix}"
            unique_slug_key = (city_slug, event_slug_unique)
            suffix_counter = 1

            # If the unique slug is also taken (rare but possible), append counter
            while unique_slug_key in slug_usage:
                event_slug_unique = f"{event_slug}-{poster_suffix}-{suffix_counter}"
                unique_slug_key = (city_slug, event_slug_unique)
                suffix_counter += 1
                if suffix_counter > MAX_SLUG_SUFFIX_ATTEMPTS:  # Safety limit
                    logger.error(
                        f"❌ Unable to generate unique slug after 1000 attempts for "
                        f"poster_id {event.poster_id}. This should never happen."
                    )
                    raise RuntimeError(f"Failed to generate unique slug for {event.poster_id}")

            # Track the unique slug
            slug_key = unique_slug_key
            slug_usage[slug_key] = [event.poster_id]
        else:
            # First use of this slug combination
            slug_usage[slug_key] = [event.poster_id]
            event_slug_unique = event_slug

        # Store resolved slug for this poster_id
        resolved_slugs[event.poster_id] = event_slug_unique

    return resolved_slugs, slug_usage


def city_to_color(city):
    """
    Generate a consistent color for a city using hash-based color generation.

    Uses MD5 hash to ensure same city always gets same color.
    Returns a color from a curated palette of distinct, readable colors.

    @type city: str
    @param city: City name

    @rtype: str
    @return: CSS color value (hex or color name)
    """
    if not city:
        return "#64748b"  # Default gray

    # Curated palette of distinct, vibrant colors for terminal theme
    color_palette = [
        "#8b5cf6",  # Purple (like music tag)
        "#06b6d4",  # Cyan (like art tag)
        "#10b981",  # Green
        "#f97316",  # Orange
        "#ec4899",  # Pink
        "#eab308",  # Yellow
        "#ef4444",  # Red
        "#3b82f6",  # Blue
        "#14b8a6",  # Teal
        "#f59e0b",  # Amber
        "#8b5cf6",  # Violet
        "#84cc16",  # Lime
    ]

    # Generate hash from city name
    hash_value = int(hashlib.md5(city.encode()).hexdigest(), 16)

    # Select color from palette based on hash
    color_index = hash_value % len(color_palette)
    return color_palette[color_index]


def _contains_date_info(text: str) -> bool:
    """
    Check if a string contains date information using robust date parsing.

    Uses dateutil.parser which supports multiple languages and date formats.
    This is more robust than hardcoded language detection.

    @type text: str
    @param text: Text string to check for date information

    @rtype: bool
    @return: True if text appears to contain date information, False otherwise
    """
    if not text or not isinstance(text, str):
        return False

    text = text.strip()
    if not text:
        return False

    # Try to parse as date using dateutil (supports multiple languages)
    try:
        # Use fuzzy=True to allow parsing dates within text
        # This handles cases like "Saturday, December 13" or "13 décembre"
        parsed_date = dateutil_parser.parse(text, fuzzy=True, default=datetime.now())

        # Check if we actually parsed meaningful date components
        # Reject pure time strings (e.g., "19:00", "7 PM")
        # Accept strings that contain day/month/year information
        text_lower = text.lower()

        # If it's just a time (HH:MM format), it's not a date
        if re.match(r"^\d{1,2}[:\.]\d{2}(\s*(am|pm|AM|PM))?$", text.strip()):
            return False

        # Check for common date indicators (day names, month names, year patterns)
        # dateutil can parse these in multiple languages
        has_day_name = any(
            day in text_lower
            for day in [
                "monday",
                "tuesday",
                "wednesday",
                "thursday",
                "friday",
                "saturday",
                "sunday",
                "maandag",
                "dinsdag",
                "woensdag",
                "donderdag",
                "vrijdag",
                "zaterdag",
                "zondag",
                "lundi",
                "mardi",
                "mercredi",
                "jeudi",
                "vendredi",
                "samedi",
                "dimanche",
                "montag",
                "dienstag",
                "mittwoch",
                "donnerstag",
                "freitag",
                "samstag",
                "sonntag",
                "lunes",
                "martes",
                "miércoles",
                "jueves",
                "viernes",
                "sábado",
                "domingo",
            ]
        )

        has_month_name = any(
            month in text_lower
            for month in [
                "january",
                "february",
                "march",
                "april",
                "may",
                "june",
                "july",
                "august",
                "september",
                "october",
                "november",
                "december",
                "januari",
                "februari",
                "maart",
                "mei",
                "juni",
                "juli",
                "augustus",
                "oktober",
                "janvier",
                "février",
                "mars",
                "avril",
                "mai",
                "juin",
                "juillet",
                "août",
                "septembre",
                "octobre",
                "novembre",
                "décembre",
                "januar",
                "februar",
                "märz",
                "april",
                "mai",
                "juni",
                "juli",
                "august",
                "september",
                "oktober",
                "november",
                "dezember",
                "enero",
                "febrero",
                "marzo",
                "abril",
                "mayo",
                "junio",
                "julio",
                "agosto",
                "septiembre",
                "octubre",
                "noviembre",
                "diciembre",
            ]
        )

        # Check for date patterns (DD/MM/YYYY, DD-MM-YYYY, etc.)
        has_date_pattern = bool(re.search(r"\d{1,2}[/\-\.]\d{1,2}[/\-\.]\d{2,4}", text))

        # Check for year mention
        has_year = bool(re.search(r"\b(19|20)\d{2}\b", text))

        # If we have day name, month name, date pattern, or year, it's likely a date
        if has_day_name or has_month_name or has_date_pattern or has_year:
            return True

        # Additional check: if dateutil parsed it and it's not just a time,
        # and the original text is longer than a simple time string, consider it a date
        if len(text) > MIN_TEXT_LENGTH_FOR_DATE and parsed_date:
            # Check if parsed date has meaningful date components (not just defaulted)
            # This is a heuristic - dateutil might default to today, so we check text content
            return True

    except (ValueError, TypeError, OverflowError):
        # dateutil couldn't parse it as a date
        pass

    return False


def _contains_time_info(text: str) -> bool:
    """
    Check if a string contains time information.

    @type text: str
    @param text: Text string to check for time information

    @rtype: bool
    @return: True if text appears to contain time information, False otherwise
    """
    if not text or not isinstance(text, str):
        return False

    text_lower = text.lower().strip()
    if not text_lower:
        return False

    # Check for time patterns (HH:MM, HH.MM, etc.)
    if re.search(r"\d{1,2}[:\.]\d{2}", text):
        return True

    # Check for time-related keywords
    time_keywords = [
        "doors",
        "support",
        "open",
        "act",
        "starts",
        "begins",
        "ends",
        "deuren",
        "openen",
        "begint",
        "eindigt",  # Dutch
        "portes",
        "ouvre",
        "commence",
        "finit",  # French
        "türen",
        "öffnet",
        "beginnt",
        "endet",  # German
        "puertas",
        "abre",
        "comienza",
        "termina",  # Spanish
    ]

    return any(keyword in text_lower for keyword in time_keywords)


def separate_schedule_strings(schedule: Optional[list[str]]) -> dict:
    """
    Separate schedule strings into date strings and time strings.

    Uses robust date parsing to detect dates in multiple languages,
    replacing the fragile hardcoded language detection approach.

    @type schedule: Optional[List[str]]
    @param schedule: List of schedule strings (can be dates, times, or mixed)

    @rtype: dict
    @return: Dictionary with 'dates' and 'times' keys containing lists of strings
    """
    if not schedule:
        return {"dates": [], "times": []}

    date_strings = []
    time_strings = []

    for s in schedule:
        if not s or not isinstance(s, str):
            continue

        s = s.strip()
        if not s:
            continue

        # Check if it contains date information
        if _contains_date_info(s):
            date_strings.append(s)
        # Check if it contains time information (but not date)
        elif _contains_time_info(s):
            time_strings.append(s)
        # If neither, default to treating as date string (fallback)
        # This handles edge cases where dateutil might miss something
        else:
            date_strings.append(s)

    return {"dates": date_strings, "times": time_strings}


templates.env.filters["safe_dict"] = safe_dict
templates.env.filters["format_entity_type"] = format_entity_type
templates.env.filters["city_to_color"] = city_to_color
templates.env.filters["create_slug"] = create_slug
templates.env.filters["separate_schedule"] = separate_schedule_strings


@app.on_event("startup")
async def startup_event():
    """
    Initialize database connection on startup.

    @raise Exception: If database connection fails
    """
    logger.info(f"🚀 Starting {settings.app_name}...")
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


@app.get("/", response_class=HTMLResponse)
async def landing_page(
    request: Request,
    city: Optional[str] = Query(None, description="Filter by city name"),
    event_type: Optional[str] = Query(
        None, description="Filter by event type (music, art, activism)"
    ),
    genre: Optional[str] = Query(
        None, description="Filter by genre(s) - comma-separated for multi-select"
    ),
    venue: Optional[str] = Query(None, description="Filter by venue name"),
    date_bucket: Optional[str] = Query(
        None, description="Filter by date bucket: today, this_week, next_week"
    ),
):
    """
    Landing page with all events and filter support.

    Computes collision-resolved slugs for all events to ensure URLs match
    those generated by static_generator.py. This prevents broken links when
    multiple events share the same title and city.

    @type request: Request
    @param request: FastAPI request object

    @type city: Optional[str]
    @param city: Filter events by city name

    @type event_type: Optional[str]
    @param event_type: Filter events by type (music, art, activism, etc.)

    @type genre: Optional[str]
    @param genre: Filter events by genre

    @type venue: Optional[str]
    @param venue: Filter events by venue name

    @rtype: HTMLResponse
    @return: Rendered landing page HTML
    """
    try:
        # Check database connection before queries
        if not db.pool:
            logger.error("Database pool is None - connection not initialized")
            raise HTTPException(
                status_code=503,
                detail="Database connection not available. Please check server logs.",
            )

        # Fetch filter options for UI
        filter_options = await db.get_filter_options()

        # Fetch events with optional filters
        events = await db.get_all_events(
            limit=50,
            city=city,
            event_type=event_type,
            genre=genre,
            venue=venue,
            date_bucket=date_bucket,
        )

        # Sort events by recency: soonest upcoming first, then most recent past first
        def get_sort_key(event):
            if event.event_datetime:
                return event.event_datetime
            # Fallback: events without dates go to the end
            return datetime.max.replace(tzinfo=ZoneInfo("Europe/Amsterdam"))

        # Sort: upcoming events first (ascending), then past events (descending)
        now = datetime.now(ZoneInfo("Europe/Amsterdam"))
        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

        upcoming_events = []
        past_events_list = []

        for event in events:
            if event.event_datetime:
                event_date = event.event_datetime.date()
                if event_date < today_start.date():
                    past_events_list.append(event)
                else:
                    upcoming_events.append(event)
            else:
                # Events without dates treated as upcoming
                upcoming_events.append(event)

        # Sort upcoming ascending (soonest first), past descending (most recent first)
        upcoming_events.sort(key=get_sort_key, reverse=False)
        past_events_list.sort(key=get_sort_key, reverse=True)

        # Combine: upcoming first, then past
        events = upcoming_events + past_events_list

        # Compute collision-resolved slugs (same logic as static_generator.py)
        resolved_slugs, slug_usage = compute_resolved_slugs(events)

        # Build active filters dict for template
        active_filters = {
            "city": city,
            "event_type": event_type,
            "genre": genre,
            "venue": venue,
            "date_bucket": date_bucket,
        }
        has_active_filters = any(v for v in active_filters.values())

        logger.info(f"📋 Rendering landing page with {len(events)} events")
        if has_active_filters:
            logger.info(f"   Active filters: {active_filters}")
        if len(slug_usage) < len(events):
            collisions = len(events) - len(slug_usage)
            logger.info(f"   Resolved {collisions} slug collision(s)")

        return templates.TemplateResponse(
            "landing.html.j2",
            {
                "request": request,
                "events": events,
                "resolved_slugs": resolved_slugs,
                "filter_options": filter_options,
                "active_filters": active_filters,
                "has_active_filters": has_active_filters,
                "site_name": settings.app_name,
                "ingestion_api_url": settings.ingestion_api_url,
                "supabase_url": get_supabase_url(),
                "supabase_anon_key": get_supabase_anon_key(),
                "google_places_api_key": get_google_places_api_key(),
            },
        )
    except Exception as e:
        logger.error(f"Error rendering landing page: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to load events: {str(e)}") from e


@app.get("/events/{city_slug}/{event_slug}", response_class=HTMLResponse)
async def event_page_slug(request: Request, city_slug: str, event_slug: str):
    """
    Individual event detail page using slug format.

    URL format: /events/{city_slug}/{event_slug}
    Example: /events/utrecht/charlot-nebula-at-ekko

    @type request: Request
    @param request: FastAPI request object

    @type city_slug: str
    @param city_slug: City name slug (e.g., "utrecht")

    @type event_slug: str
    @param event_slug: Event title slug (e.g., "charlot-nebula-at-ekko")

    @rtype: HTMLResponse
    @return: Rendered event page HTML

    @raise HTTPException: 404 if event not found
    """
    try:
        event_detail = await db.get_event_by_slug(city_slug, event_slug)
        if not event_detail:
            raise HTTPException(status_code=404, detail="Event not found")

        # Generate canonical URL with slug format
        canonical_url = f"{settings.site_url}/events/{city_slug}/{event_slug}/"

        logger.info(f"🎫 Rendering event (slug): {event_detail.event.title}")
        logger.info(f"   Performers: {len(event_detail.performers)}")
        logger.info(f"   Venue: {event_detail.venue.name if event_detail.venue else 'None'}")
        logger.info(f"   Canonical URL: {canonical_url}")

        return templates.TemplateResponse(
            "event_page.html.j2",
            {
                "request": request,
                "poster": event_detail.poster,
                "event": event_detail.event,
                "performers": event_detail.performers,
                "venue": event_detail.venue,
                "poster_url": event_detail.poster_url,
                "vision_context": event_detail.vision_context,
                "site_name": settings.app_name,
                "site_url": settings.site_url,
                "canonical_url": canonical_url,
                "ingestion_api_url": settings.ingestion_api_url,
                "supabase_url": get_supabase_url(),
                "supabase_anon_key": get_supabase_anon_key(),
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error rendering event page for {city_slug}/{event_slug}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to load event: {str(e)}") from e


@app.get("/event/{poster_id}")
async def event_page(request: Request, poster_id: str):
    """
    Individual event detail page using UUID format - redirects to slug-based URL.

    URL format: /event/{poster_id}
    Example: /event/6dd320e2-e5ec-4ba5-9133-dd1fd2076aa4

    When venue city is available, this endpoint performs a 301 redirect to the
    human-readable slug-based URL (e.g., /events/utrecht/event-name/). This ensures
    users always see and share readable URLs in their browser address bar.

    If no city is available, falls back to rendering the page directly with UUID URL.

    Returns the earliest event for multi-date posters, with all dates in event_datetimes.

    @type request: Request
    @param request: FastAPI request object

    @type poster_id: str
    @param poster_id: Poster UUID

    @rtype: RedirectResponse or HTMLResponse
    @return: 301 redirect to slug URL if city available, otherwise rendered event page

    @raise HTTPException: 404 if event not found
    """
    try:
        event_detail = await db.get_event_detail(poster_id)
        if not event_detail:
            raise HTTPException(status_code=404, detail="Event not found")

        # Try to extract city from venue for slug-based redirect
        venue_city = None
        if event_detail.venue:
            google_places = event_detail.venue.google_places
            if google_places and isinstance(google_places, dict):
                # Strategy 1: Try addressComponents (New API format)
                address_components = google_places.get("addressComponents", [])
                if address_components:
                    for component in address_components:
                        types = component.get("types", [])
                        if "locality" in types:
                            venue_city = (
                                component.get("longText")
                                or component.get("longName")
                                or component.get("long_name")
                            )
                            break

                # Strategy 2: Try address_components (old format)
                if not venue_city:
                    address_components_old = google_places.get("address_components", [])
                    if address_components_old:
                        for component in address_components_old:
                            types = component.get("types", [])
                            if "locality" in types:
                                venue_city = component.get("longText") or component.get("long_name")
                                break

                # Strategy 3: Parse from formatted address
                if not venue_city:
                    address = google_places.get("address", "") or google_places.get(
                        "formattedAddress", ""
                    )
                    if address:
                        parts = [p.strip() for p in address.split(",")]
                        for part in parts[1:]:
                            words = part.split()
                            if words and any(c.isdigit() for c in words[0]):
                                city_words = []
                                for word in words:
                                    if not any(c.isdigit() for c in word) and not (
                                        len(word) <= MIN_CITY_NAME_LENGTH and word.isupper()
                                    ):
                                        city_words.append(word)
                                if city_words and city_words[0].lower() not in [
                                    "nl",
                                    "nederland",
                                    "netherlands",
                                ]:
                                    venue_city = " ".join(city_words)
                                    break

        # If we have venue city, redirect to slug-based URL for human-readable URLs
        if venue_city:
            # Fetch all events to compute collision-resolved slugs
            all_events = await db.get_all_events(limit=50)
            resolved_slugs, _ = compute_resolved_slugs(all_events)

            # Get collision-resolved slug for this event
            city_slug_url = create_slug(venue_city)
            event_slug_url = resolved_slugs.get(poster_id, create_slug(event_detail.event.title))
            slug_url = f"/events/{city_slug_url}/{event_slug_url}/"

            logger.info(f"🔄 Redirecting UUID to slug: /event/{poster_id} -> {slug_url}")
            return RedirectResponse(url=slug_url, status_code=301)

        # Fallback: No city available, render page directly with UUID-based canonical URL
        canonical_url = f"{settings.site_url}/event/{poster_id}/"

        logger.info(f"🎫 Rendering event (UUID, no city): {event_detail.event.title}")
        logger.info(f"   Performers: {len(event_detail.performers)}")
        logger.info(f"   Venue: {event_detail.venue.name if event_detail.venue else 'None'}")
        logger.info(f"   Canonical URL: {canonical_url}")

        return templates.TemplateResponse(
            "event_page.html.j2",
            {
                "request": request,
                "poster": event_detail.poster,
                "event": event_detail.event,
                "performers": event_detail.performers,
                "venue": event_detail.venue,
                "poster_url": event_detail.poster_url,
                "vision_context": event_detail.vision_context,
                "site_name": settings.app_name,
                "site_url": settings.site_url,
                "canonical_url": canonical_url,
                "ingestion_api_url": settings.ingestion_api_url,
                "supabase_url": get_supabase_url(),
                "supabase_anon_key": get_supabase_anon_key(),
                "google_places_api_key": get_google_places_api_key(),
            },
        )
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error rendering event page: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to load event: {str(e)}") from e


@app.get("/api/events/{poster_id}")
async def get_event_json(poster_id: str):
    """
    Get event details as JSON for expandable card.

    Returns event data including event info, venue, and performers (excluding Organization entities).
    Used by the frontend JavaScript to populate expanded poster cards.

    Returns the earliest event for multi-date posters, with all dates in event_datetimes array.

    @type poster_id: str
    @param poster_id: Poster UUID

    @rtype: JSONResponse
    @return: JSON object with event details

    @raise HTTPException: 404 if event not found
    """
    try:
        event_detail = await db.get_event_detail(poster_id)
        if not event_detail:
            raise HTTPException(status_code=404, detail="Event not found")

        # Filter out Organization entities from performers
        # Only include artists/performers, NOT organizations
        filtered_performers = []
        for performer in event_detail.performers:
            entity_type = (performer.entity_type or "").lower()
            # Exclude organizations and venues
            if "organization" not in entity_type and "venue" not in entity_type:
                filtered_performers.append(performer)

        # Build response (using module-level helper functions)
        # Format event_datetimes array for JSON serialization
        event_datetimes_iso = None
        if event_detail.event.event_datetimes:
            event_datetimes_iso = [
                dt.isoformat() for dt in event_detail.event.event_datetimes if dt
            ]

        # Sanitize compiled_pulse_script on output for defense-in-depth (CWE-79)
        sanitized_pulse_script = sanitize_pulse_script(
            event_detail.poster.compiled_pulse_script,
            log_context=f"GET /api/events/{poster_id}",
        )

        response_data = {
            "poster_id": str(event_detail.poster.poster_id),
            "poster": {
                "poster_id": str(event_detail.poster.poster_id),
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
            "vision_context": vision_context_to_dict(event_detail.vision_context),
            "poster_url": event_detail.poster_url,
        }

        logger.info(
            f"📡 API: Returning event JSON for {poster_id} ({len(filtered_performers)} performers)"
        )

        return JSONResponse(content=response_data)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Error fetching event JSON for {poster_id}: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to load event: {str(e)}") from e


# Helper functions for JSON serialization (reused by single and batch endpoints)
def entity_to_dict(entity):
    """Convert Entity model to dict."""
    return {
        "entity_id": str(entity.entity_id),
        "name": entity.name,
        "entity_type": entity.entity_type,
        "confidence": entity.confidence,
        "description": entity.description,
        "event_role": entity.event_role,
        "social_media": entity.social_media if isinstance(entity.social_media, dict) else None,
        "spotify": entity.spotify if isinstance(entity.spotify, dict) else None,
        "google_kg": entity.google_kg if isinstance(entity.google_kg, dict) else None,
    }


def venue_to_dict(venue):
    """Convert venue Entity to dict."""
    if not venue:
        return None
    gp = venue.google_places if isinstance(venue.google_places, dict) else {}
    return {
        "name": venue.name,
        "confidence": venue.confidence,
        "google_places": {
            "address": gp.get("address") or gp.get("formattedAddress"),
            "rating": gp.get("rating"),
            "user_rating_count": gp.get("user_rating_count") or gp.get("userRatingCount"),
            "website": gp.get("website") or gp.get("websiteUri"),
            "phone": gp.get("phone")
            or gp.get("phone_international")
            or gp.get("internationalPhoneNumber"),
            "phone_international": gp.get("phone_international")
            or gp.get("internationalPhoneNumber"),
            "editorial_summary": gp.get("editorial_summary") or gp.get("editorialSummary"),
            "google_maps_uri": gp.get("google_maps_uri") or gp.get("googleMapsUri"),
        }
        if gp
        else None,
    }


def vision_context_to_dict(vc):
    """Convert VisionContext to dict."""
    if not vc:
        return None
    return {
        "event_type": vc.event_type,
        "genre_hints": vc.genre_hints,
        "art_style_tags": vc.art_style_tags,
        "movement_tags": vc.movement_tags,
    }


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
                "vision_context": vision_context_to_dict(event_detail.vision_context),
                "poster_url": event_detail.poster_url,
            }

        logger.info(f"📦 Batch API: Returning {len(result)} events")
        return JSONResponse(content=result)

    except Exception as e:
        logger.error(f"Error in batch fetch: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=str(e)) from e


@app.get("/about", response_class=HTMLResponse)
async def about_page(request: Request):
    """
    About page with mission, values, and founder information.

    @type request: Request
    @param request: FastAPI request object

    @rtype: HTMLResponse
    @return: Rendered about page HTML
    """
    try:
        logger.info("📖 Rendering about page")

        return templates.TemplateResponse(
            "about.html.j2",
            {
                "request": request,
                "site_name": settings.app_name,
                "ingestion_api_url": settings.ingestion_api_url,
                "supabase_url": get_supabase_url(),
                "supabase_anon_key": get_supabase_anon_key(),
                "google_places_api_key": get_google_places_api_key(),
            },
        )
    except Exception as e:
        logger.error(f"Error rendering about page: {e}", exc_info=True)
        raise HTTPException(status_code=500, detail=f"Failed to load about page: {str(e)}") from e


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
        "supabase_url": get_supabase_url(),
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
    import uvicorn

    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=settings.debug, log_level="info")
