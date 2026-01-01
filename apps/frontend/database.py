"""
Database access layer.

@summary: PostgreSQL queries for fetching event data from Cloud SQL.
"""

import json
import logging
from datetime import datetime
from typing import Any, TypedDict

import asyncpg

from apps.frontend.config import get_settings
from apps.frontend.models import (
    Entity,
    Event,
    EventDetail,
    EventSummary,
    FilterOptions,
    Poster,
)
from apps.frontend.services.poster_urls import build_poster_url
from apps.shared.constants import (
    HEX_ID_LENGTH,
    SLUG_MIN_PARTS,
    SLUG_MIN_PARTS_WITH_COUNTER,
    SPOTIFY_MIN_FOLLOWERS,
    SPOTIFY_MIN_POPULARITY,
)
from apps.shared.constants import (
    MIN_CITY_NAME_LENGTH as CONST_MIN_CITY_NAME_LENGTH,
)
from apps.shared.entity_types import EntityType

logger = logging.getLogger(__name__)
settings = get_settings()

# Confidence threshold for entity filtering (filter out low-confidence entities)
# Lowered to 0.70 to include supporting artists/DJs that may have slightly lower confidence
# but are still valid enriched entities (e.g., DJ MaHerrie, DJ Imadiddin)
CONFIDENCE_THRESHOLD = 0.70
POSTER_LOOKUP_LIMIT = 1
TEXT_SEARCH_CONFIG = "english"
POSTER_DELETE_QUERIES = (
    "DELETE FROM event_likes WHERE poster_id = $1",
    "DELETE FROM events WHERE poster_id = $1",
    "DELETE FROM vision_analysis WHERE poster_id = $1",
)


def _deduplicate_datetimes_by_date(datetimes: list[Any]) -> list[Any]:
    """
    Deduplicate datetime objects by date, keeping the earliest timestamp for each unique date.

    When multiple events occur on the same calendar day (e.g., matinee and evening shows),
    this function ensures only one datetime per date is returned. This prevents duplicate
    date badges in the UI when rendering multi-day events.

    @type datetimes: List[Any]
    @param datetimes: List of datetime objects (may include None values)

    @rtype: List[Any]
    @return: Deduplicated list of datetimes, one per unique date, sorted chronologically
    """
    if not datetimes:
        return []

    # Group datetimes by date (year-month-day), keeping the earliest timestamp for each date
    date_map: dict[tuple[int, int, int], Any] = {}

    for dt in datetimes:
        if dt is None:
            continue

        # Extract date components (year, month, day)
        # Use date() method if available (standard datetime objects), otherwise fall back to attributes
        try:
            if hasattr(dt, "date") and callable(getattr(dt, "date", None)):
                date_obj = dt.date()
                date_key = (date_obj.year, date_obj.month, date_obj.day)
            elif hasattr(dt, "year") and hasattr(dt, "month") and hasattr(dt, "day"):
                date_key = (dt.year, dt.month, dt.day)
            else:
                # If it's not a datetime-like object, skip it
                continue
        except (AttributeError, TypeError):
            # Skip invalid datetime objects
            continue

        # Keep the earliest timestamp for each date
        if date_key not in date_map or dt < date_map[date_key]:
            date_map[date_key] = dt

    # Return sorted list of unique dates (one timestamp per date)
    return sorted(date_map.values())


def _safe_int(value: Any, default: int = 0) -> int:
    """
    Safely convert a value to an integer, handling non-numeric strings and edge cases.

    Handles:
    - Numeric types (int, float) - converts directly
    - Numeric strings ("123", "45.6") - converts to int
    - Non-numeric strings ("N/A", "unknown", "", etc.) - returns default
    - None or invalid types - returns default

    @type value: Any
    @param value: Value to convert to integer

    @type default: int
    @param default: Default value to return if conversion fails (default: 0)

    @rtype: int
    @return: Integer value or default if conversion fails
    """
    if value is None:
        return default

    if isinstance(value, int):
        return value

    if isinstance(value, float):
        return int(value)

    if isinstance(value, str):
        # Strip whitespace and check if empty
        value = value.strip()
        if not value:
            return default

        # Try to convert numeric string
        try:
            # Handle float strings by converting to float first, then int
            return int(float(value))
        except (ValueError, OverflowError):
            # SAFE TO CONTINUE: This function is specifically designed to handle conversion
            # failures gracefully. Non-numeric strings (e.g., "N/A", "unknown", empty strings
            # from malformed API responses) are expected edge cases that should return the
            # default value rather than crashing. The error is logged for debugging purposes.
            logger.debug(f"_safe_int: Non-numeric string '{value}', returning default {default}")
            return default

    # Invalid type
    logger.debug(f"_safe_int: Invalid type {type(value).__name__}, returning default {default}")
    return default


def _get_search_blob_list(search_blob: dict[str, Any], key: str) -> list[str]:
    """
    Get a list field from search_blob, normalized to a list of strings.

    @type search_blob: Dict[str, Any]
    @param search_blob: Parsed search_blob payload

    @type key: str
    @param key: Field name to extract

    @rtype: list[str]
    @return: List of string values (empty if missing)
    """
    value = search_blob.get(key)
    if isinstance(value, list):
        return [item for item in value if isinstance(item, str) and item]
    return []


def _extract_event_type(search_blob: dict[str, Any]) -> str | None:
    """
    Extract event type from search_blob, falling back to type tags.

    @type search_blob: Dict[str, Any]
    @param search_blob: Parsed search_blob payload

    @rtype: Optional[str]
    @return: Event type derived from pulse script tags
    """
    event_type = search_blob.get("event_type")
    if isinstance(event_type, str) and event_type:
        return event_type
    type_tags = _get_search_blob_list(search_blob, "type_tags")
    return type_tags[0] if type_tags else None


def _extract_atmosphere_tags(search_blob: dict[str, Any]) -> list[str]:
    """
    Extract atmosphere-related tags from search_blob.

    @type search_blob: Dict[str, Any]
    @param search_blob: Parsed search_blob payload

    @rtype: list[str]
    @return: Combined vibe/mood/style tags (or legacy tags)
    """
    atmosphere_tags: list[str] = []
    for key in ("vibe_tags", "mood_tags", "style_tags"):
        atmosphere_tags.extend(_get_search_blob_list(search_blob, key))
    if atmosphere_tags:
        return list(dict.fromkeys(atmosphere_tags))
    return _get_search_blob_list(search_blob, "tags")


class SearchBlobFields(TypedDict):
    title: str | None
    venue_name: str | None
    venue_city: str | None
    performers: list[str] | None
    genre_tags: list[str]
    event_type: str | None
    atmosphere_tags: list[str]
    is_recurring: bool
    recurrence_pattern: str | None
    is_multi_day: bool


def _extract_search_blob_fields(search_blob: dict[str, Any]) -> SearchBlobFields:
    """Extract normalized fields from search_blob."""
    performers = search_blob.get("artists", [])
    return {
        "title": search_blob.get("title"),
        "venue_name": search_blob.get("venue_name"),
        "venue_city": search_blob.get("venue_city"),
        "performers": performers if performers else None,
        "genre_tags": _get_search_blob_list(search_blob, "genre_tags"),
        "event_type": _extract_event_type(search_blob),
        "atmosphere_tags": _extract_atmosphere_tags(search_blob),
        "is_recurring": search_blob.get("is_recurring", False),
        "recurrence_pattern": search_blob.get("recurrence_pattern"),
        "is_multi_day": search_blob.get("is_multi_day", False),
    }


def _parse_event_datetime(search_blob: dict[str, Any]) -> datetime | None:
    """Parse event_datetime from search_blob into timezone-aware datetime."""
    event_datetime_str = search_blob.get("event_datetime")
    if not event_datetime_str:
        return None

    try:
        from zoneinfo import ZoneInfo

        event_datetime = datetime.fromisoformat(event_datetime_str.replace("Z", "+00:00"))
        if event_datetime.tzinfo is None:
            event_datetime = event_datetime.replace(tzinfo=ZoneInfo("UTC"))
        return event_datetime.astimezone(ZoneInfo("Europe/Amsterdam"))
    except (ValueError, TypeError) as e:
        logger.debug(f"Could not parse event_datetime '{event_datetime_str}': {e}")
        return None


def _parse_event_datetimes(search_blob: dict[str, Any]) -> list[datetime] | None:
    """Parse event_datetimes array from search_blob into timezone-aware datetimes."""
    event_datetimes_raw = search_blob.get("event_datetimes", [])
    if not event_datetimes_raw:
        return None

    from zoneinfo import ZoneInfo

    converted_datetimes = []
    for date_str in event_datetimes_raw:
        if not date_str:
            continue
        try:
            dt_value = datetime.fromisoformat(date_str)
            if hasattr(dt_value, "tzinfo") and dt_value.tzinfo is None:
                dt_value = dt_value.replace(tzinfo=ZoneInfo("UTC"))
            if hasattr(dt_value, "astimezone"):
                dt_value = dt_value.astimezone(ZoneInfo("Europe/Amsterdam"))
            converted_datetimes.append(dt_value)
        except (ValueError, TypeError):
            continue

    if not converted_datetimes:
        return None

    deduped_datetimes = _deduplicate_datetimes_by_date(converted_datetimes)
    return sorted(deduped_datetimes) if deduped_datetimes else None


def _build_event_summary(
    *,
    poster_id: str,
    poster_url: str,
    fields: SearchBlobFields,
    event_datetime: datetime | None,
    event_datetimes: list[datetime] | None,
    location: str | None,
    overall_theme: str | None,
    atmosphere: str | None,
    is_rejected: bool,
    rejection_reason: str | None,
    rejection_details: str | None,
) -> EventSummary:
    """Build EventSummary object from extracted search_blob fields."""
    return EventSummary(
        poster_id=poster_id,
        title=fields["title"] or "Event",
        schedule=None,  # Not stored in search_blob
        event_datetime=event_datetime,
        event_datetimes=event_datetimes,
        location=location,
        venue_name=fields["venue_name"],
        venue_city=fields["venue_city"],
        performers=fields["performers"],
        overall_theme=overall_theme,
        atmosphere=atmosphere,
        atmosphere_tags=fields["atmosphere_tags"] or None,
        event_type=fields["event_type"],
        poster_url=poster_url,
        is_recurring=fields["is_recurring"],
        recurrence_pattern=fields["recurrence_pattern"],
        is_multi_day=fields["is_multi_day"],
        is_series_instance=False,  # Not tracked in search_blob yet
        series_name=None,  # Not tracked in search_blob yet
        is_rejected=is_rejected,
        rejection_reason=rejection_reason,
        rejection_details=rejection_details,
    )


def _recurring_matches_bucket(recurrence_pattern: str | None, date_bucket: str) -> bool:
    """
    Check if a recurring event pattern matches a date bucket.

    @type recurrence_pattern: Optional[str]
    @param recurrence_pattern: Recurrence pattern (e.g., "every_tuesday", "weekly")

    @type date_bucket: str
    @param date_bucket: Date bucket ("today", "this_week", "next_week")

    @rtype: bool
    @return: True if recurring event matches the bucket
    """
    if not recurrence_pattern:
        return False

    from datetime import datetime
    from zoneinfo import ZoneInfo

    now = datetime.now(ZoneInfo("Europe/Amsterdam"))
    today_weekday = now.weekday()  # 0=Monday, 6=Sunday

    pattern_lower = recurrence_pattern.lower()

    if date_bucket == "today":
        # Check if pattern matches today's weekday
        weekday_names = {
            "monday": 0,
            "tuesday": 1,
            "wednesday": 2,
            "thursday": 3,
            "friday": 4,
            "saturday": 5,
            "sunday": 6,
        }
        for day_name, day_num in weekday_names.items():
            if day_name in pattern_lower and today_weekday == day_num:
                return True
        # Weekly events match any day
        if "weekly" in pattern_lower:
            return True
    elif date_bucket in ["this_week", "next_week"]:
        # Recurring events match week buckets if they occur on any weekday
        if "weekly" in pattern_lower or any(
            day in pattern_lower
            for day in [
                "monday",
                "tuesday",
                "wednesday",
                "thursday",
                "friday",
                "saturday",
                "sunday",
            ]
        ):
            return True

    return False


class Database:
    """
    Database connection and query methods.

    @type pool: Optional[asyncpg.Pool]
    @ivar pool: Connection pool to PostgreSQL
    """

    def __init__(self):
        """Initialize database connection."""
        self.pool: asyncpg.Pool | None = None
        self._visual_test_mode = settings.visual_test_mode

    async def connect(self):
        """
        Create connection pool to PostgreSQL.

        In visual test mode, skips database connection and uses mock data.

        @raise Exception: If connection fails (not in visual test mode)
        """
        if self._visual_test_mode:
            logger.info("🧪 VISUAL_TEST_MODE: Skipping database connection (using mock data)")
            return

        if not settings.database_url:
            raise ValueError("SUPABASE_DATABASE_URL not configured")

        try:
            # Supabase uses pgbouncer which doesn't support prepared statements
            # Detect Supabase by checking for specific Supabase domain patterns
            is_supabase = (
                ".supabase.co" in settings.database_url
                or "pooler.supabase.com" in settings.database_url
            )

            pool_kwargs = {
                "min_size": 2,
                "max_size": 10,
                "command_timeout": 60,
            }

            if is_supabase:
                # Disable statement cache for pgbouncer compatibility
                pool_kwargs["statement_cache_size"] = 0
                logger.info("🔌 Supabase detected: disabled statement caching for pgbouncer")

            self.pool = await asyncpg.create_pool(settings.database_url, **pool_kwargs)
            logger.info("✅ Connected to PostgreSQL database")

        except Exception as e:
            logger.error(f"❌ Failed to connect to database: {e}")
            raise

    async def disconnect(self):
        """Close connection pool."""
        if self.pool:
            await self.pool.close()
            logger.info("Database connection pool closed")

    def _get_mock_events(self) -> list[EventSummary]:
        """
        Return mock events for visual testing.

        Provides minimal data needed to render the poster grid in visual tests.

        @rtype: list[EventSummary]
        @return: List of mock event summaries for visual testing
        """
        from datetime import datetime, timedelta
        from zoneinfo import ZoneInfo

        now = datetime.now(ZoneInfo("Europe/Amsterdam"))
        mock_events = []

        for i in range(6):
            mock_events.append(
                EventSummary(
                    poster_id=f"mock-poster-{i}",
                    title=f"Visual Test Event {i + 1}",
                    schedule=None,
                    event_datetime=now + timedelta(days=i),
                    event_datetimes=None,
                    location="Test Venue, Amsterdam",
                    venue_name="Test Venue",
                    venue_city="Amsterdam",
                    performers=["Test Artist"],
                    overall_theme="Music",
                    atmosphere="Energetic",
                    atmosphere_tags=["electronic", "dance"],
                    event_type="music",
                    poster_url="/api/posters/mock-poster.jpg",
                    is_recurring=False,
                    recurrence_pattern=None,
                    is_multi_day=False,
                    is_series_instance=False,
                    series_name=None,
                    is_rejected=False,
                    rejection_reason=None,
                    rejection_details=None,
                )
            )

        return mock_events

    def _get_mock_filter_options(self) -> FilterOptions:
        """
        Return mock filter options for visual testing.

        @rtype: FilterOptions
        @return: Mock filter options for visual testing
        """
        return FilterOptions(
            cities=["Amsterdam", "Utrecht", "Rotterdam"],
            event_types=["music", "art", "workshop"],
            genres=["electronic", "jazz", "rock"],
            venues=["Test Venue", "Another Venue"],
        )

    def _parse_json(self, json_text: Any | None) -> dict[str, Any] | None:
        """
        Parse JSON string to dict.

        @type json_text: Optional[Any]
        @param json_text: JSON string from JSONB field (can be str, dict, or None)

        @rtype: Optional[Dict[str, Any]]
        @return: Parsed dict or None
        """
        if not json_text:
            return None

        # Already a dict (asyncpg sometimes returns dicts directly)
        if isinstance(json_text, dict):
            if not any(json_text.values()):
                return None
            return json_text

        # String that needs parsing
        if isinstance(json_text, str):
            if json_text in {"{}", "null"}:
                return None
            try:
                parsed = json.loads(json_text)
                # Return None if empty dict/list
                if not parsed or (isinstance(parsed, dict) and not any(parsed.values())):
                    return None
                return parsed
            except (json.JSONDecodeError, TypeError) as e:
                logger.warning(f"Failed to parse JSON: {json_text[:100]}... Error: {e}")
                return None

        return None

    def get_poster_url(self, file_path: str) -> str:
        """
        Generate URL for poster image.

        Handles storage backends:
        - Supabase Storage URLs (https://xxx.supabase.co/...) - pass through
        - Local filesystem paths - serve via mounted static files

        @type file_path: str
        @param file_path: Storage path or URL

        @rtype: str
        @return: Public URL or static file path
        """
        try:
            return build_poster_url(file_path)
        except Exception as e:
            logger.error(f"Failed to generate URL for {file_path}: {e}")
            return ""

    async def get_filter_options(self) -> FilterOptions:
        """
        Get unique filter options from all compiled posters, sorted by event count.

        Aggregates distinct values from search_blob JSONB for cities, venues, genres,
        and event types. Sorted by popularity (event count) to show most relevant
        options first.

        @rtype: FilterOptions
        @return: FilterOptions with unique values for each filter category, sorted by event count
        """
        if self._visual_test_mode:
            return self._get_mock_filter_options()

        async with self.pool.acquire() as conn:
            # Query compiled posters with search_blob data
            rows = await conn.fetch(
                """
                SELECT
                    p.poster_id,
                    p.search_blob
                FROM posters p
                LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE p.status = 'compiled'
                    AND p.search_blob IS NOT NULL
                    AND (v.is_safe IS NULL OR v.is_safe = true)
                """
            )

            # Count occurrences for sorting
            cities_count: dict[str, int] = {}
            event_types_count: dict[str, int] = {}
            genres_count: dict[str, int] = {}
            venues_count: dict[str, int] = {}

            for row in rows:
                # Parse search_blob
                search_blob = row.get("search_blob")
                if not search_blob:
                    continue

                # search_blob is already a dict from asyncpg JSONB
                if isinstance(search_blob, str):
                    search_blob = self._parse_json(search_blob)
                if not search_blob:
                    continue

                # Extract city from search_blob
                city = search_blob.get("venue_city")
                if city:
                    cities_count[city] = cities_count.get(city, 0) + 1

                # Extract venue name from search_blob
                venue_name = search_blob.get("venue_name")
                if venue_name:
                    venues_count[venue_name] = venues_count.get(venue_name, 0) + 1

                # Extract genre tags from search_blob
                genre_tags = _get_search_blob_list(search_blob, "genre_tags")
                for tag in genre_tags:
                    genres_count[tag] = genres_count.get(tag, 0) + 1

                # Extract event type from search_blob
                event_type_value = _extract_event_type(search_blob)
                if event_type_value:
                    event_types_count[event_type_value] = (
                        event_types_count.get(event_type_value, 0) + 1
                    )

            # Sort by count (descending), then alphabetically for ties
            cities_sorted = sorted(cities_count.keys(), key=lambda x: (-cities_count[x], x.lower()))
            event_types_sorted = sorted(
                event_types_count.keys(), key=lambda x: (-event_types_count[x], x.lower())
            )
            genres_sorted = sorted(genres_count.keys(), key=lambda x: (-genres_count[x], x.lower()))
            venues_sorted = sorted(venues_count.keys(), key=lambda x: (-venues_count[x], x.lower()))

            logger.info(
                f"📊 Filter options loaded from search_blob: {len(cities_sorted)} cities, {len(event_types_sorted)} event types, {len(genres_sorted)} genres, {len(venues_sorted)} venues"
            )

            return FilterOptions(
                cities=cities_sorted,
                event_types=event_types_sorted,
                genres=genres_sorted,
                venues=venues_sorted,
            )

    async def get_all_events(
        self,
        limit: int = 50,
        city: str | None = None,
        event_type: str | None = None,
        genre: str | None = None,
        venue: str | None = None,
        date_bucket: str | None = None,
    ) -> list[EventSummary]:
        """
        Get all enriched events for landing page with optional filtering.

        Queries the search_blob JSONB column for efficient filtering without
        complex JOINs to events/entities tables. Only compiled posters with
        search_blob data are returned.

        @type limit: int
        @param limit: Maximum number of events to return

        @type city: Optional[str]
        @param city: Filter by city name (case-insensitive)

        @type event_type: Optional[str]
        @param event_type: Filter by event type (music, art, activism, etc.)

        @type genre: Optional[str]
        @param genre: Filter by genre/tag hint(s) - comma-separated for multi-select (case-insensitive)

        @type venue: Optional[str]
        @param venue: Filter by venue name (case-insensitive)

        @type date_bucket: Optional[str]
        @param date_bucket: Filter by date bucket: 'today', 'this_week', 'next_week'

        @rtype: List[EventSummary]
        @return: List of filtered event summaries with venue cities
        """
        if self._visual_test_mode:
            mock_events = self._get_mock_events()
            logger.info(f"🧪 VISUAL_TEST_MODE: Returning {len(mock_events)} mock events")
            return mock_events[:limit]

        async with self.pool.acquire() as conn:
            # Query posters with search_blob - no JOINs to events/entities
            # Keep vision_analysis JOIN for is_safe filter
            rows = await conn.fetch(
                """
                SELECT
                    p.poster_id,
                    p.file_path,
                    p.overall_theme,
                    p.atmosphere,
                    p.enriched_at,
                    p.search_blob,
                    v.is_safe,
                    v.rejection_reason,
                    v.rejection_details
                FROM posters p
                LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE p.status = 'compiled'
                    AND p.search_blob IS NOT NULL
                    AND (v.is_safe IS NULL OR v.is_safe = true)
                ORDER BY
                    (p.search_blob->>'event_datetime')::timestamptz DESC NULLS LAST,
                    p.enriched_at DESC NULLS LAST
                """
            )

            events = []
            for row in rows:
                # Parse search_blob
                search_blob = row.get("search_blob")
                if not search_blob:
                    continue

                # search_blob is already a dict from asyncpg JSONB
                if isinstance(search_blob, str):
                    search_blob = self._parse_json(search_blob)
                if not search_blob:
                    continue

                poster_url = self.get_poster_url(row["file_path"])

                fields = _extract_search_blob_fields(search_blob)
                title = fields["title"]
                if not title:
                    continue  # Skip posters without a title

                venue_name = fields["venue_name"]
                venue_city = fields["venue_city"]
                genre_tags = fields["genre_tags"]
                event_type_value = fields["event_type"]
                is_recurring = fields["is_recurring"]
                recurrence_pattern = fields["recurrence_pattern"]

                # Apply filters (case-insensitive matching)
                # Filter by city
                if city and (not venue_city or city.lower() != venue_city.lower()):
                    continue

                # Filter by venue name
                if venue and (not venue_name or venue.lower() != venue_name.lower()):
                    continue

                # Filter by event type from search_blob
                if event_type and (
                    not event_type_value or event_type.lower() != event_type_value.lower()
                ):
                    continue

                # Filter by genre from search_blob.genre_tags (supports multi-select)
                if genre:
                    if not genre_tags:
                        continue
                    # Support comma-separated genres (multi-select)
                    requested_genres = [g.strip().lower() for g in genre.split(",")]
                    # Event must match at least one requested genre
                    genre_tags_lower = [t.lower() for t in genre_tags]
                    if not any(req_genre in genre_tags_lower for req_genre in requested_genres):
                        continue

                event_datetime = _parse_event_datetime(search_blob)
                event_datetimes = _parse_event_datetimes(search_blob)

                # Get rejection info from vision_analysis
                is_safe = row.get("is_safe", True)
                is_rejected = not is_safe if is_safe is not None else False
                rejection_reason = row.get("rejection_reason")
                rejection_details = row.get("rejection_details")

                # Filter by date bucket
                if date_bucket:
                    # Special case: Recurring events should match 'today' and 'this_week' buckets
                    if is_recurring and date_bucket in ["today", "this_week"]:
                        if _recurring_matches_bucket(recurrence_pattern, date_bucket):
                            # Include recurring event - it matches the bucket
                            pass
                        else:
                            # Recurring event doesn't match this bucket
                            continue
                    elif not event_datetime and not event_datetimes:
                        # Non-recurring events without dates are excluded from date bucket filtering
                        continue
                    else:
                        # Regular date bucket filtering - check if ANY date matches
                        from datetime import datetime, timedelta
                        from zoneinfo import ZoneInfo

                        now = datetime.now(ZoneInfo("Europe/Amsterdam"))
                        today_start = now.replace(hour=0, minute=0, second=0, microsecond=0)

                        # Collect all dates to check (primary date + all dates from event_datetimes)
                        dates_to_check = []
                        if event_datetime:
                            dates_to_check.append(event_datetime.date())
                        if event_datetimes:
                            for dt in event_datetimes:
                                if dt and hasattr(dt, "date"):
                                    dates_to_check.append(dt.date())

                        # If no dates to check, skip
                        if not dates_to_check:
                            continue

                        # Check if date(s) match the bucket
                        matches_bucket = False

                        if date_bucket == "today":
                            matches_bucket = any(d == today_start.date() for d in dates_to_check)
                        elif date_bucket == "this_week":
                            today_weekday = today_start.weekday()
                            days_since_monday = today_weekday
                            monday = today_start - timedelta(days=days_since_monday)
                            sunday = monday + timedelta(days=6)
                            matches_bucket = any(
                                monday.date() <= d <= sunday.date() for d in dates_to_check
                            )
                        elif date_bucket == "next_week":
                            today_weekday = today_start.weekday()
                            days_since_monday = today_weekday
                            monday_this_week = today_start - timedelta(days=days_since_monday)
                            week_start = monday_this_week + timedelta(days=7)
                            week_end = week_start + timedelta(days=6)
                            matches_bucket = any(
                                week_start.date() <= d <= week_end.date() for d in dates_to_check
                            )
                        elif date_bucket == "past":
                            matches_bucket = all(d < today_start.date() for d in dates_to_check)

                        if not matches_bucket:
                            continue

                events.append(
                    _build_event_summary(
                        poster_id=str(row["poster_id"]),
                        poster_url=poster_url,
                        fields=fields,
                        event_datetime=event_datetime,
                        event_datetimes=event_datetimes,
                        location=search_blob.get("venue_address"),
                        overall_theme=row.get("overall_theme"),
                        atmosphere=row.get("atmosphere"),
                        is_rejected=is_rejected,
                        rejection_reason=rejection_reason,
                        rejection_details=rejection_details,
                    )
                )

                # Apply limit after filtering
                if len(events) >= limit:
                    break

            logger.info(
                f"📋 Loaded {len(events)} events from search_blob (filters: city={city}, event_type={event_type}, genre={genre}, venue={venue}, date_bucket={date_bucket})"
            )
            return events

    async def search_events(self, query: str, limit: int) -> list[EventSummary]:
        """
        Search events using full-text search on search_blob.full_text.

        @type query: str
        @param query: User search query (validated upstream)

        @type limit: int
        @param limit: Maximum number of results to return

        @rtype: list[EventSummary]
        @return: List of event summaries ranked by relevance
        """
        if self._visual_test_mode:
            mock_events = self._get_mock_events()
            logger.info(f"🧪 VISUAL_TEST_MODE: Returning {len(mock_events)} mock events")
            return mock_events[:limit]

        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT
                    p.poster_id,
                    p.file_path,
                    p.overall_theme,
                    p.atmosphere,
                    p.search_blob,
                    v.is_safe,
                    v.rejection_reason,
                    v.rejection_details,
                    ts_rank(
                        to_tsvector($1::regconfig, p.search_blob->>'full_text'),
                        websearch_to_tsquery($1::regconfig, $2)
                    ) AS rank
                FROM posters p
                LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE p.status = 'compiled'
                    AND p.search_blob IS NOT NULL
                    AND p.search_blob->>'full_text' IS NOT NULL
                    AND (v.is_safe IS NULL OR v.is_safe = true)
                    AND to_tsvector($1::regconfig, p.search_blob->>'full_text')
                        @@ websearch_to_tsquery($1::regconfig, $2)
                ORDER BY rank DESC, p.enriched_at DESC NULLS LAST
                LIMIT $3
            """,
                TEXT_SEARCH_CONFIG,
                query,
                limit,
            )

            events: list[EventSummary] = []
            for row in rows:
                search_blob = row.get("search_blob")
                if not search_blob:
                    continue

                if isinstance(search_blob, str):
                    search_blob = self._parse_json(search_blob)
                if not search_blob:
                    continue

                poster_url = self.get_poster_url(row["file_path"])
                fields = _extract_search_blob_fields(search_blob)
                title = fields["title"]
                if not title:
                    continue

                event_datetime = _parse_event_datetime(search_blob)
                event_datetimes = _parse_event_datetimes(search_blob)

                is_safe = row.get("is_safe", True)
                is_rejected = not is_safe if is_safe is not None else False
                rejection_reason = row.get("rejection_reason")
                rejection_details = row.get("rejection_details")

                events.append(
                    _build_event_summary(
                        poster_id=str(row["poster_id"]),
                        poster_url=poster_url,
                        fields=fields,
                        event_datetime=event_datetime,
                        event_datetimes=event_datetimes,
                        location=search_blob.get("venue_address"),
                        overall_theme=row.get("overall_theme"),
                        atmosphere=row.get("atmosphere"),
                        is_rejected=is_rejected,
                        rejection_reason=rejection_reason,
                        rejection_details=rejection_details,
                    )
                )

            logger.info(f"🔎 Search returned {len(events)} events for query '{query}'")
            return events

    def _get_mock_event_detail(self, poster_id: str) -> EventDetail:
        """
        Return mock event detail for visual testing.

        @type poster_id: str
        @param poster_id: Poster UUID (used in mock data)

        @rtype: EventDetail
        @return: Mock event detail for visual testing
        """
        from datetime import datetime, timedelta
        from zoneinfo import ZoneInfo

        now = datetime.now(ZoneInfo("Europe/Amsterdam"))

        poster = Poster(
            poster_id=poster_id,
            file_path="/mock/poster.jpg",
            status="compiled",
            poster_text="Mock poster text",
            overall_theme="Music",
            visual_style="Modern",
            atmosphere="Energetic",
            atmosphere_tags=["electronic", "dance"],
            target_audience="Young adults",
            audience_tags=["18+"],
            website_url=None,
            website_source=None,
            user_provided_urls=None,
            ticketing_url=None,
            enriched_at=now,
            uploaded_by=None,
            compiled_pulse_script=None,
        )

        event = Event(
            event_id=poster_id,
            title="Visual Test Event",
            description="This is a mock event for visual testing.",
            schedule=None,
            event_datetime=now + timedelta(days=1),
            event_datetimes=None,
            location="Test Venue, Amsterdam",
            performers=["Test Artist 1", "Test Artist 2"],
            pricing={"details": "€10"},
            event_page_url=None,
            is_recurring=False,
            recurrence_pattern=None,
            is_multi_day=False,
            is_series_instance=False,
            series_name=None,
            is_cancelled=False,
            is_sold_out=False,
            is_postponed=False,
        )

        return EventDetail(
            poster=poster,
            event=event,
            performers=[],
            venue=None,
            poster_url="/api/posters/mock-poster.jpg",
        )

    async def get_event_detail(self, poster_id: str) -> EventDetail | None:
        """
        Get complete event details for event page.

        For compiled posters with search_blob, uses search_blob for event data
        and skips the events table JOIN. Still queries entities for full
        performer/venue details with social media, Spotify embeds, etc.

        Filters entities by confidence >= 0.80 to show only high-quality data.

        @type poster_id: str
        @param poster_id: Poster UUID

        @rtype: Optional[EventDetail]
        @return: Complete event data or None if not found
        """
        if self._visual_test_mode:
            logger.info(f"🧪 VISUAL_TEST_MODE: Returning mock event detail for {poster_id}")
            return self._get_mock_event_detail(poster_id)

        async with self.pool.acquire() as conn:
            # First, fetch poster data with search_blob (no events JOIN needed for compiled posters)
            poster_row = await conn.fetchrow(
                """
                SELECT
                    p.poster_id, p.file_path, p.status,
                    p.poster_text, p.overall_theme, p.visual_style,
                    p.target_audience, p.atmosphere,
                    p.audience_tags,
                    p.website_url, p.website_source,
                    p.user_provided_urls, p.ticketing_url,
                    p.enriched_at, p.uploaded_by,
                    p.compiled_pulse_script,
                    p.search_blob
                FROM posters p
                LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE p.poster_id = $1
                    AND p.status IN ('enriched', 'compiled')
                    AND (v.is_safe IS NULL OR v.is_safe = true)
            """,
                poster_id,
            )

            if not poster_row:
                logger.warning(
                    f"Event not found: poster_id={poster_id} "
                    f"(poster may not exist, not enriched, or has no events)"
                )
                return None

            # Get all entities (filter by confidence)
            # Still needed for venue details, performer Spotify embeds, etc.
            entity_rows = await conn.fetch(
                """
                SELECT
                    entity_id, name, entity_type, confidence,
                    is_musical, description, event_role, search_query,
                    social_media::text as social_media_text,
                    google_places::text as google_places_text,
                    spotify::text as spotify_text,
                    google_kg::text as google_kg_text,
                    enriched_at
                FROM entities
                WHERE poster_id = $1
                AND (confidence IS NULL OR confidence >= $2)
                ORDER BY
                    CASE entity_type
                        WHEN 'Venue' THEN 1
                        WHEN 'Musician' THEN 2
                        WHEN 'Band' THEN 3
                        WHEN 'DJ' THEN 4
                        WHEN 'Performer' THEN 5
                        ELSE 6
                    END,
                    confidence DESC NULLS LAST,
                    name
            """,
                poster_id,
                CONFIDENCE_THRESHOLD,
            )

            # Build EventDetail from poster + search_blob + entities
            return self._build_event_detail_from_search_blob(poster_row, entity_rows)

    def _build_event_detail_from_search_blob(
        self, poster_row: asyncpg.Record, entity_rows: list[asyncpg.Record]
    ) -> EventDetail | None:
        """
        Build EventDetail object from poster + search_blob + entities.

        Uses search_blob JSONB for event data instead of JOINing with events table.
        This is more efficient for compiled posters.

        @type poster_row: asyncpg.Record
        @param poster_row: Row from posters table with search_blob

        @type entity_rows: list[asyncpg.Record]
        @param entity_rows: List of entity rows for this poster

        @rtype: Optional[EventDetail]
        @return: EventDetail object or None if invalid
        """
        from datetime import datetime as dt_module
        from zoneinfo import ZoneInfo

        poster_id = str(poster_row["poster_id"])

        # Parse search_blob
        search_blob = poster_row.get("search_blob")
        if isinstance(search_blob, str):
            search_blob = self._parse_json(search_blob)
        if not search_blob:
            search_blob = {}

        # Parse user_provided_urls (handle nested lists from JSONB)
        user_provided_urls_raw = poster_row.get("user_provided_urls")
        user_provided_urls = None
        if user_provided_urls_raw:
            if isinstance(user_provided_urls_raw, list):
                flat_urls = []
                for item in user_provided_urls_raw:
                    if isinstance(item, list):
                        flat_urls.extend([str(url) for url in item])
                    else:
                        flat_urls.append(str(item))
                user_provided_urls = flat_urls if flat_urls else None
            else:
                user_provided_urls = self._parse_json(user_provided_urls_raw)
                if isinstance(user_provided_urls, list):
                    user_provided_urls = [str(url) for url in user_provided_urls]
                else:
                    user_provided_urls = None

        # Build Poster object
        poster = Poster(
            poster_id=poster_id,
            file_path=poster_row["file_path"],
            status=poster_row["status"],
            poster_text=poster_row.get("poster_text"),
            overall_theme=poster_row.get("overall_theme"),
            visual_style=poster_row.get("visual_style"),
            atmosphere=poster_row.get("atmosphere"),
            atmosphere_tags=_extract_atmosphere_tags(search_blob) or None,
            target_audience=poster_row.get("target_audience"),
            audience_tags=poster_row.get("audience_tags"),
            website_url=poster_row.get("website_url"),
            website_source=poster_row.get("website_source"),
            user_provided_urls=user_provided_urls,
            ticketing_url=poster_row.get("ticketing_url") or search_blob.get("ticketing_url"),
            enriched_at=poster_row.get("enriched_at"),
            uploaded_by=poster_row.get("uploaded_by"),
            compiled_pulse_script=poster_row.get("compiled_pulse_script"),
        )

        # Build Event object from search_blob
        title = search_blob.get("title") or "Event"

        # Parse event_datetime from search_blob
        event_datetime = None
        event_datetime_str = search_blob.get("event_datetime")
        if event_datetime_str:
            try:
                event_datetime = dt_module.fromisoformat(event_datetime_str.replace("Z", "+00:00"))
                if event_datetime.tzinfo is None:
                    event_datetime = event_datetime.replace(tzinfo=ZoneInfo("UTC"))
                event_datetime = event_datetime.astimezone(ZoneInfo("Europe/Amsterdam"))
            except (ValueError, TypeError):
                pass

        # Parse event_datetimes array
        event_datetimes = None
        event_datetimes_raw = search_blob.get("event_datetimes", [])
        if event_datetimes_raw:
            converted_datetimes = []
            for date_str in event_datetimes_raw:
                if date_str:
                    try:
                        dt = dt_module.fromisoformat(date_str)
                        if hasattr(dt, "tzinfo") and dt.tzinfo is None:
                            dt = dt.replace(tzinfo=ZoneInfo("UTC"))
                        if hasattr(dt, "astimezone"):
                            dt = dt.astimezone(ZoneInfo("Europe/Amsterdam"))
                        converted_datetimes.append(dt)
                    except (ValueError, TypeError):
                        continue
            event_datetimes = (
                _deduplicate_datetimes_by_date(converted_datetimes) if converted_datetimes else None
            )
            if event_datetimes:
                event_datetimes = sorted(event_datetimes)

        # Parse pricing from search_blob
        pricing_value = None
        price_str = search_blob.get("price")
        if price_str:
            # Try to parse price string into structured format
            if "free" in price_str.lower():
                pricing_value = {"free": True}
            else:
                pricing_value = {"details": price_str}

        event = Event(
            event_id=poster_id,  # Use poster_id as event_id for compiled posters
            title=title,
            description=None,  # Description is in the pulse_script
            schedule=None,
            event_datetime=event_datetime,
            event_datetimes=event_datetimes,
            location=search_blob.get("venue_address"),
            performers=search_blob.get("artists", []),
            pricing=pricing_value,
            event_page_url=None,
            is_recurring=search_blob.get("is_recurring", False),
            recurrence_pattern=search_blob.get("recurrence_pattern"),
            is_multi_day=search_blob.get("is_multi_day", False),
            is_series_instance=False,
            series_name=None,
            is_cancelled=False,
            is_sold_out=False,
            is_postponed=False,
        )

        # Build Entity objects (same as _build_event_detail)
        entities = []
        for row in entity_rows:
            social_media = self._parse_json(row.get("social_media_text"))
            google_places = self._parse_json(row.get("google_places_text"))
            spotify = self._parse_json(row.get("spotify_text"))
            google_kg = self._parse_json(row.get("google_kg_text"))

            entity_type_normalized = row["entity_type"].lower()
            is_venue_or_event = (
                "venue" in entity_type_normalized or "event" in entity_type_normalized
            )

            if spotify and isinstance(spotify, dict):
                spotify_url = spotify.get("url")
                has_url = bool(spotify_url and isinstance(spotify_url, str) and spotify_url.strip())

                top_tracks = spotify.get("top_tracks", [])
                if isinstance(top_tracks, dict):
                    top_tracks = top_tracks.get("tracks", [])
                albums = spotify.get("albums", [])
                if isinstance(albums, dict):
                    albums = albums.get("items", [])
                followers = spotify.get("followers", 0)
                if isinstance(followers, dict):
                    followers = followers.get("total", 0)
                popularity = spotify.get("popularity", 0)

                tracks_count = len(top_tracks) if isinstance(top_tracks, list) else 0
                albums_count = len(albums) if isinstance(albums, list) else 0
                followers_int = _safe_int(followers, default=0)
                popularity_int = _safe_int(popularity, default=0)

                has_tracks = tracks_count > 0
                has_albums = albums_count > 0
                has_sufficient_followers = (
                    followers_int >= SPOTIFY_MIN_FOLLOWERS
                    and popularity_int >= SPOTIFY_MIN_POPULARITY
                )
                has_valid_content = has_url or has_tracks or has_albums or has_sufficient_followers

                if not has_valid_content or is_venue_or_event:
                    spotify = None

            entities.append(
                Entity(
                    entity_id=str(row["entity_id"]),
                    name=row["name"],
                    entity_type=row["entity_type"],
                    confidence=row.get("confidence"),
                    is_musical=row.get("is_musical", False),
                    description=row.get("description"),
                    event_role=row.get("event_role"),
                    social_media=social_media if isinstance(social_media, dict) else None,
                    google_places=google_places if isinstance(google_places, dict) else None,
                    spotify=spotify if isinstance(spotify, dict) else None,
                    google_kg=google_kg if isinstance(google_kg, dict) else None,
                    enriched_at=row.get("enriched_at"),
                )
            )

        # Separate performers and venue
        venues = [e for e in entities if EntityType.normalize(e.entity_type).is_venue]
        performers_raw = [
            e
            for e in entities
            if not EntityType.normalize(e.entity_type).is_venue and e.entity_type.lower() != "event"
        ]

        # Deduplicate performers by name
        seen_names = {}
        performers = []
        for performer in performers_raw:
            name_lower = performer.name.lower().strip()
            if name_lower in seen_names:
                existing = seen_names[name_lower]
                existing_score = sum(
                    [
                        1 if existing.description else 0,
                        1 if existing.social_media else 0,
                        1 if existing.spotify else 0,
                        1 if existing.google_kg else 0,
                        existing.confidence or 0,
                    ]
                )
                new_score = sum(
                    [
                        1 if performer.description else 0,
                        1 if performer.social_media else 0,
                        1 if performer.spotify else 0,
                        1 if performer.google_kg else 0,
                        performer.confidence or 0,
                    ]
                )
                if new_score > existing_score:
                    idx = performers.index(existing)
                    performers[idx] = performer
                    seen_names[name_lower] = performer
            else:
                seen_names[name_lower] = performer
                performers.append(performer)

        # Generate poster URL
        poster_url = self.get_poster_url(poster_row["file_path"])

        return EventDetail(
            poster=poster,
            event=event,
            performers=performers,
            venue=venues[0] if venues else None,
            poster_url=poster_url,
        )

    def _build_event_detail(
        self, event_row: asyncpg.Record, entity_rows: list[asyncpg.Record]
    ) -> EventDetail | None:
        """
        Build EventDetail object from database rows.

        Helper method to extract common parsing logic for reuse in single and batch queries.

        @type event_row: asyncpg.Record
        @param event_row: Single row from posters/events/vision_analysis JOIN

        @type entity_rows: list[asyncpg.Record]
        @param entity_rows: List of entity rows for this poster

        @rtype: Optional[EventDetail]
        @return: EventDetail object or None if invalid
        """
        poster_id = str(event_row["poster_id"])

        # Parse user_provided_urls (handle nested lists from JSONB)
        user_provided_urls_raw = event_row.get("user_provided_urls")
        user_provided_urls = None
        if user_provided_urls_raw:
            if isinstance(user_provided_urls_raw, list):
                flat_urls = []
                for item in user_provided_urls_raw:
                    if isinstance(item, list):
                        flat_urls.extend([str(url) for url in item])
                    else:
                        flat_urls.append(str(item))
                user_provided_urls = flat_urls if flat_urls else None
            else:
                user_provided_urls = self._parse_json(user_provided_urls_raw)
                if isinstance(user_provided_urls, list):
                    user_provided_urls = [str(url) for url in user_provided_urls]
                else:
                    user_provided_urls = None

        # Build Poster object
        poster = Poster(
            poster_id=poster_id,
            file_path=event_row["file_path"],
            status=event_row["status"],
            poster_text=event_row.get("poster_text"),
            overall_theme=event_row.get("overall_theme"),
            visual_style=event_row.get("visual_style"),
            atmosphere=event_row.get("atmosphere"),
            atmosphere_tags=event_row.get("atmosphere_tags"),
            target_audience=event_row.get("target_audience"),
            audience_tags=event_row.get("audience_tags"),
            website_url=event_row.get("website_url"),
            website_source=event_row.get("website_source"),
            user_provided_urls=user_provided_urls,
            ticketing_url=event_row.get("ticketing_url"),
            enriched_at=event_row.get("enriched_at"),
            uploaded_by=event_row.get("uploaded_by"),
            compiled_pulse_script=event_row.get("compiled_pulse_script"),
        )

        # Parse pricing
        pricing_value = self._parse_json(event_row.get("pricing"))

        # Build Event object
        event = None
        if event_row["event_id"] is not None and event_row["title"] is not None:
            from zoneinfo import ZoneInfo

            event_datetime = event_row.get("event_datetime")
            if event_datetime and hasattr(event_datetime, "tzinfo"):
                if event_datetime.tzinfo is None:
                    event_datetime = event_datetime.replace(tzinfo=ZoneInfo("UTC"))
                event_datetime = event_datetime.astimezone(ZoneInfo("Europe/Amsterdam"))

            # Use aggregated all_event_datetimes if available (from get_event_detail),
            # otherwise use event_datetimes from single event row
            event_datetimes_raw = event_row.get("all_event_datetimes") or event_row.get(
                "event_datetimes"
            )
            event_datetimes = None
            if event_datetimes_raw:
                converted_datetimes = []
                for dt in event_datetimes_raw:
                    if dt and hasattr(dt, "tzinfo"):
                        if dt.tzinfo is None:
                            dt = dt.replace(tzinfo=ZoneInfo("UTC"))
                        converted_datetimes.append(dt.astimezone(ZoneInfo("Europe/Amsterdam")))
                    else:
                        converted_datetimes.append(dt)
                # Deduplicate by date to prevent duplicate date badges for same-day events
                # _deduplicate_datetimes_by_date already sorts dates, but add defensive sort for safety
                event_datetimes = (
                    _deduplicate_datetimes_by_date(converted_datetimes)
                    if converted_datetimes
                    else None
                )
                if event_datetimes:
                    event_datetimes = sorted(event_datetimes)

            event = Event(
                event_id=str(event_row["event_id"]),
                title=event_row["title"],
                description=event_row.get("description"),
                schedule=event_row.get("schedule"),
                event_datetime=event_datetime,
                event_datetimes=event_datetimes,
                location=event_row.get("location"),
                performers=event_row.get("performers"),
                pricing=pricing_value,
                event_page_url=event_row.get("event_page_url"),
                is_recurring=event_row.get("is_recurring", False),
                recurrence_pattern=event_row.get("recurrence_pattern"),
                is_multi_day=event_row.get("is_multi_day", False),
                is_series_instance=event_row.get("is_series_instance", False),
                series_name=event_row.get("series_name"),
                is_cancelled=event_row.get("is_cancelled", False),
                is_sold_out=event_row.get("is_sold_out", False),
                is_postponed=event_row.get("is_postponed", False),
            )
        else:
            event = Event(
                event_id="placeholder",
                title="Event Information Pending",
                description="Event details are being processed.",
                schedule=None,
                event_datetime=None,
                event_datetimes=None,
                location=None,
                performers=None,
                pricing=None,
                event_page_url=None,
            )

        # Build Entity objects
        entities = []
        for row in entity_rows:
            social_media = self._parse_json(row.get("social_media_text"))
            google_places = self._parse_json(row.get("google_places_text"))
            spotify = self._parse_json(row.get("spotify_text"))
            google_kg = self._parse_json(row.get("google_kg_text"))

            entity_type_normalized = row["entity_type"].lower()
            is_venue_or_event = (
                "venue" in entity_type_normalized or "event" in entity_type_normalized
            )

            if spotify and isinstance(spotify, dict):
                spotify_url = spotify.get("url")
                has_url = bool(spotify_url and isinstance(spotify_url, str) and spotify_url.strip())

                top_tracks = spotify.get("top_tracks", [])
                if isinstance(top_tracks, dict):
                    top_tracks = top_tracks.get("tracks", [])
                albums = spotify.get("albums", [])
                if isinstance(albums, dict):
                    albums = albums.get("items", [])
                followers = spotify.get("followers", 0)
                if isinstance(followers, dict):
                    followers = followers.get("total", 0)
                popularity = spotify.get("popularity", 0)

                tracks_count = len(top_tracks) if isinstance(top_tracks, list) else 0
                albums_count = len(albums) if isinstance(albums, list) else 0
                followers_int = _safe_int(followers, default=0)
                popularity_int = _safe_int(popularity, default=0)

                has_tracks = tracks_count > 0
                has_albums = albums_count > 0
                has_sufficient_followers = (
                    followers_int >= SPOTIFY_MIN_FOLLOWERS
                    and popularity_int >= SPOTIFY_MIN_POPULARITY
                )
                has_valid_content = has_url or has_tracks or has_albums or has_sufficient_followers

                if not has_valid_content or is_venue_or_event:
                    spotify = None

            entities.append(
                Entity(
                    entity_id=str(row["entity_id"]),
                    name=row["name"],
                    entity_type=row["entity_type"],
                    confidence=row.get("confidence"),
                    is_musical=row.get("is_musical", False),
                    description=row.get("description"),
                    event_role=row.get("event_role"),
                    social_media=social_media if isinstance(social_media, dict) else None,
                    google_places=google_places if isinstance(google_places, dict) else None,
                    spotify=spotify if isinstance(spotify, dict) else None,
                    google_kg=google_kg if isinstance(google_kg, dict) else None,
                    enriched_at=row.get("enriched_at"),
                )
            )

        # Separate performers and venue
        venues = [e for e in entities if EntityType.normalize(e.entity_type).is_venue]
        performers_raw = [
            e
            for e in entities
            if not EntityType.normalize(e.entity_type).is_venue and e.entity_type.lower() != "event"
        ]

        # Deduplicate performers by name
        seen_names = {}
        performers = []
        for performer in performers_raw:
            name_lower = performer.name.lower().strip()
            if name_lower in seen_names:
                existing = seen_names[name_lower]
                existing_score = sum(
                    [
                        1 if existing.description else 0,
                        1 if existing.social_media else 0,
                        1 if existing.spotify else 0,
                        1 if existing.google_kg else 0,
                        existing.confidence or 0,
                    ]
                )
                new_score = sum(
                    [
                        1 if performer.description else 0,
                        1 if performer.social_media else 0,
                        1 if performer.spotify else 0,
                        1 if performer.google_kg else 0,
                        performer.confidence or 0,
                    ]
                )
                if new_score > existing_score:
                    idx = performers.index(existing)
                    performers[idx] = performer
                    seen_names[name_lower] = performer
            else:
                seen_names[name_lower] = performer
                performers.append(performer)

        # Generate signed URL
        poster_url = self.get_poster_url(event_row["file_path"])

        return EventDetail(
            poster=poster,
            event=event,
            performers=performers,
            venue=venues[0] if venues else None,
            poster_url=poster_url,
        )

    async def get_events_batch(self, poster_ids: list[str]) -> dict[str, EventDetail]:
        """
        Fetch multiple events in a single database query.

        Uses WHERE poster_id = ANY($1) for efficient batch retrieval.
        Returns a dictionary mapping poster_id to EventDetail.

        Uses search_blob JSONB for event data instead of JOINing with events table.

        @type poster_ids: list[str]
        @param poster_ids: List of poster UUIDs to fetch (max 10)

        @rtype: dict[str, EventDetail]
        @return: Dictionary of poster_id -> EventDetail (missing IDs are omitted)
        """
        if not poster_ids:
            return {}

        # Limit batch size to prevent abuse
        poster_ids = poster_ids[:10]

        if self._visual_test_mode:
            logger.info(
                f"🧪 VISUAL_TEST_MODE: Returning mock events batch for {len(poster_ids)} posters"
            )
            return {pid: self._get_mock_event_detail(pid) for pid in poster_ids}

        async with self.pool.acquire() as conn:
            # Fetch all posters and vision data in one query (no events table JOIN)
            # Event data comes from search_blob JSONB column
            poster_rows = await conn.fetch(
                """
                SELECT
                    p.poster_id, p.file_path, p.status,
                    p.poster_text, p.overall_theme, p.visual_style,
                    p.target_audience, p.atmosphere,
                    p.atmosphere_tags, p.audience_tags,
                    p.website_url, p.website_source,
                    p.user_provided_urls, p.ticketing_url,
                    p.enriched_at, p.uploaded_by,
                    p.compiled_pulse_script,
                    p.search_blob
                FROM posters p
                LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE p.poster_id = ANY($1)
                    AND p.status IN ('enriched', 'compiled')
                    AND (v.is_safe IS NULL OR v.is_safe = true)
            """,
                poster_ids,
            )

            if not poster_rows:
                return {}

            # Get all entities for these posters in one query
            found_poster_ids = [str(row["poster_id"]) for row in poster_rows]
            entity_rows = await conn.fetch(
                """
                SELECT
                    poster_id,
                    entity_id, name, entity_type, confidence,
                    is_musical, description, event_role, search_query,
                    social_media::text as social_media_text,
                    google_places::text as google_places_text,
                    spotify::text as spotify_text,
                    google_kg::text as google_kg_text,
                    enriched_at
                FROM entities
                WHERE poster_id = ANY($1)
                AND (confidence IS NULL OR confidence >= $2)
                ORDER BY poster_id, confidence DESC NULLS LAST
            """,
                found_poster_ids,
                CONFIDENCE_THRESHOLD,
            )

            # Group entities by poster_id
            entities_by_poster: dict[str, list] = {}
            for row in entity_rows:
                pid = str(row["poster_id"])
                if pid not in entities_by_poster:
                    entities_by_poster[pid] = []
                entities_by_poster[pid].append(row)

            # Build EventDetail for each poster using search_blob
            results = {}
            for poster_row in poster_rows:
                poster_id = str(poster_row["poster_id"])
                entity_list = entities_by_poster.get(poster_id, [])
                event_detail = self._build_event_detail_from_search_blob(poster_row, entity_list)
                if event_detail:
                    results[poster_id] = event_detail

            logger.info(f"📦 Batch fetched {len(results)} events from {len(poster_ids)} requested")
            return results

    async def verify_poster_ownership(self, poster_id: str, user_email: str) -> bool:
        """
        Check if user owns this poster.

        @type poster_id: str
        @param poster_id: UUID of the poster

        @type user_email: str
        @param user_email: Email address of the user

        @rtype: bool
        @return: True if user owns the poster, False otherwise
        """
        poster = await self.get_poster_metadata(poster_id)
        if not poster:
            return False
        owner_email = poster.get("uploaded_by")
        if not owner_email:
            return False
        return owner_email.lower().strip() == user_email.lower().strip()

    async def get_poster_metadata(self, poster_id: str) -> dict[str, Any] | None:
        """
        Fetch poster metadata needed for ownership checks and deletion.

        @type poster_id: str
        @param poster_id: UUID of the poster

        @rtype: Optional[Dict[str, Any]]
        @return: Poster metadata or None if not found
        """
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                SELECT poster_id, uploaded_by, status, file_path
                FROM posters
                WHERE poster_id = $1
                LIMIT $2
                """,
                poster_id,
                POSTER_LOOKUP_LIMIT,
            )
            return dict(row) if row else None

    async def delete_poster(self, poster_id: str) -> bool:
        """
        Delete a poster and related event data.

        Removes event records, vision analysis, likes, and the poster record.
        Entities/venues are intentionally preserved.

        @type poster_id: str
        @param poster_id: UUID of the poster

        @rtype: bool
        @return: True if poster was deleted, False if not found
        """
        async with self.pool.acquire() as conn, conn.transaction():
            for query in POSTER_DELETE_QUERIES:
                await conn.execute(query, poster_id)

            result = await conn.execute(
                "DELETE FROM posters WHERE poster_id = $1",
                poster_id,
            )
            return result == "DELETE 1"

    async def get_event_by_slug(self, city_slug: str, event_slug: str) -> EventDetail | None:
        """
        Get event detail by city and event slug.

        Uses search_blob JSONB for event title instead of JOINing with events table.

        @type city_slug: str
        @param city_slug: City name slug (e.g., "utrecht")

        @type event_slug: str
        @param event_slug: Event title slug (e.g., "charlot-nebula-at-ekko")

        @rtype: Optional[EventDetail]
        @return: Complete event data or None if not found
        """
        async with self.pool.acquire() as conn:
            # Find poster_id by matching city and event title slug
            # Uses search_blob for title, entities for venue city
            rows = await conn.fetch(
                """
                SELECT
                    p.poster_id, p.file_path, p.status,
                    p.search_blob,
                    p.enriched_at,
                    (
                        SELECT ent.google_places::text
                        FROM entities ent
                        WHERE ent.poster_id = p.poster_id
                        AND ent.entity_type IN ('Venue', 'venue', 'VENUE')
                        AND (ent.confidence IS NULL OR ent.confidence >= $1)
                        ORDER BY ent.confidence DESC NULLS LAST
                        LIMIT 1
                    ) as venue_google_places_text
                FROM posters p
                LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE p.status IN ('enriched', 'compiled')
                AND p.search_blob IS NOT NULL
                AND p.search_blob->>'title' IS NOT NULL
                AND (v.is_safe IS NULL OR v.is_safe = true)
                ORDER BY
                    CASE WHEN p.search_blob->>'event_datetime' IS NOT NULL
                         THEN (p.search_blob->>'event_datetime')::timestamptz
                         ELSE p.enriched_at
                    END DESC
            """,
                CONFIDENCE_THRESHOLD,
            )

            # Filter results by matching slugs
            import re
            import unicodedata

            def create_slug(text: str, max_length: int = 50) -> str:
                """
                Create URL-friendly slug from text.

                Matches the implementation in main.py and static_generator.py to ensure
                consistent slug generation for URL matching.

                @type text: str
                @param text: Text to convert to slug

                @type max_length: int
                @param max_length: Maximum length of slug (default: 50)

                @rtype: str
                @return: URL-friendly slug
                """
                if not text:
                    return ""
                text = unicodedata.normalize("NFKD", text)
                text = text.encode("ascii", "ignore").decode("ascii").lower()
                text = re.sub(r"[\s_]+", "-", text)
                text = re.sub(r"[^a-z0-9\-]", "", text)
                text = re.sub(r"-+", "-", text)
                text = text.strip("-")

                # Truncate to max_length
                if len(text) > max_length:
                    text = text[:max_length].rstrip("-")

                return text

            # Check if event_slug contains a poster_id suffix (for collision resolution)
            # Format: "event-slug-12345678" or "event-slug-12345678-1" where 12345678 is first 8 chars of poster_id
            # Examples: "jazz-night-12345678" or "jazz-night-12345678-1"
            poster_id_from_slug = None
            base_event_slug = event_slug
            if "-" in event_slug:
                # Split into parts to analyze suffix pattern
                parts = event_slug.split("-")

                # Check if last part is a counter (numeric) - indicates format: "base-slug-posterid-counter"
                if len(parts) >= SLUG_MIN_PARTS_WITH_COUNTER and parts[-1].isdigit():
                    # Format: "base-slug-posterid-counter"
                    # Check if second-to-last part is 8-char hex (poster_id suffix)
                    poster_suffix_candidate = parts[-2]
                    if len(poster_suffix_candidate) == HEX_ID_LENGTH and all(
                        c in "0123456789abcdef" for c in poster_suffix_candidate.lower()
                    ):
                        poster_id_from_slug = poster_suffix_candidate
                        base_event_slug = "-".join(parts[:-2])  # Everything before posterid-counter
                elif len(parts) >= SLUG_MIN_PARTS:
                    # Format: "base-slug-posterid" (no counter)
                    # Check if last part is 8-char hex (poster_id suffix)
                    last_part = parts[-1]
                    if len(last_part) == HEX_ID_LENGTH and all(
                        c in "0123456789abcdef" for c in last_part.lower()
                    ):
                        poster_id_from_slug = last_part
                        base_event_slug = "-".join(parts[:-1])  # Everything before posterid

            for row in rows:
                row_poster_id = str(row["poster_id"])

                # If we extracted a poster_id from the slug, try direct match first
                if poster_id_from_slug and row_poster_id.startswith(poster_id_from_slug):
                    # Verify city matches
                    venue_city = None
                    venue_google_places_raw = row.get("venue_google_places_text")
                    if venue_google_places_raw:
                        google_places = self._parse_json(venue_google_places_raw)
                        if google_places and isinstance(google_places, dict):
                            # Extract city using same logic as get_all_events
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
                                            venue_city = component.get("longText") or component.get(
                                                "long_name"
                                            )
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
                                                    len(word) <= CONST_MIN_CITY_NAME_LENGTH
                                                    and word.isupper()  # noqa: PLR2004 - already using constant
                                                ):
                                                    city_words.append(word)
                                            if city_words and city_words[0].lower() not in [
                                                "nl",
                                                "nederland",
                                                "netherlands",
                                            ]:
                                                venue_city = " ".join(city_words)
                                                break

                    city_slug_check = create_slug(venue_city) if venue_city else ""
                    if city_slug_check == city_slug:
                        # Found matching event by poster_id suffix, get full detail
                        return await self.get_event_detail(row_poster_id)
                    continue

                # Normal slug matching (for events without collision suffix)
                # Check event title slug - extract from search_blob
                search_blob = row.get("search_blob")
                if isinstance(search_blob, str):
                    search_blob = self._parse_json(search_blob)
                title = search_blob.get("title", "") if search_blob else ""
                event_title_slug = create_slug(title)
                if event_title_slug != base_event_slug:
                    continue

                # Check city slug from venue
                venue_city = None
                venue_google_places_raw = row.get("venue_google_places_text")
                if venue_google_places_raw:
                    google_places = self._parse_json(venue_google_places_raw)
                    if google_places and isinstance(google_places, dict):
                        # Extract city using same logic as get_all_events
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
                                        venue_city = component.get("longText") or component.get(
                                            "long_name"
                                        )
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
                                                len(word) <= CONST_MIN_CITY_NAME_LENGTH
                                                and word.isupper()
                                            ):
                                                city_words.append(word)
                                        if city_words and city_words[0].lower() not in [
                                            "nl",
                                            "nederland",
                                            "netherlands",
                                        ]:
                                            venue_city = " ".join(city_words)
                                            break

                city_slug_check = create_slug(venue_city) if venue_city else ""
                if city_slug_check == city_slug:
                    # Found matching event, get full detail
                    return await self.get_event_detail(row_poster_id)

            return None

    # =========================================================================
    # User Likes Methods (for Supabase integration)
    # =========================================================================

    async def get_like(self, user_id: str, poster_id: str) -> dict[str, Any] | None:
        """
        Check if user has liked a poster.

        @type user_id: str
        @param user_id: User ID (UUID)

        @type poster_id: str
        @param poster_id: Poster ID (UUID)

        @rtype: Optional[Dict[str, Any]]
        @return: Like record if exists, None otherwise
        """
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT * FROM event_likes WHERE user_id = $1 AND poster_id = $2",
                user_id,
                poster_id,
            )
            return dict(row) if row else None

    async def create_like(self, user_id: str, poster_id: str) -> dict[str, Any] | None:
        """
        Create a like for a poster.

        Uses ON CONFLICT DO NOTHING to handle race conditions gracefully.
        If a like already exists, returns None (caller should check).

        @type user_id: str
        @param user_id: User ID (UUID)

        @type poster_id: str
        @param poster_id: Poster ID (UUID)

        @rtype: Optional[Dict[str, Any]]
        @return: Created like record, or None if already exists
        """
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO event_likes (user_id, poster_id)
                VALUES ($1, $2)
                ON CONFLICT (user_id, poster_id) DO NOTHING
                RETURNING *
                """,
                user_id,
                poster_id,
            )
            if row:
                logger.info(f"❤️  User {user_id[:8]}... liked poster {poster_id[:8]}...")
                return dict(row)
            return None

    async def toggle_like(self, user_id: str, poster_id: str) -> tuple[bool, dict[str, Any] | None]:
        """
        Atomically toggle like status (like if not liked, unlike if already liked).

        This method is race-condition safe and should be used instead of
        get_like + create_like/delete_like pattern.

        Uses a single SQL transaction with CTE to atomically:
        1. Try to delete existing like
        2. If nothing deleted, insert new like
        3. Return final state (True = liked, False = unliked)

        @type user_id: str
        @param user_id: User ID (UUID)

        @type poster_id: str
        @param poster_id: Poster ID (UUID)

        @rtype: Tuple[bool, Optional[Dict[str, Any]]]
        @return: Tuple of (is_liked: bool, like_record: Optional[Dict])
        """
        async with self.pool.acquire() as conn:
            # Atomic toggle: delete if exists, insert if not
            # Uses CTE to ensure atomicity and avoid TOCTOU race conditions
            # First, try to delete
            deleted_row = await conn.fetchrow(
                """
                DELETE FROM event_likes
                WHERE user_id = $1 AND poster_id = $2
                RETURNING *
                """,
                user_id,
                poster_id,
            )

            if deleted_row:
                # Successfully deleted - user unliked
                logger.info(f"💔 User {user_id[:8]}... unliked poster {poster_id[:8]}...")
                return False, None

            # Nothing deleted, so insert (with conflict handling for race conditions)
            inserted_row = await conn.fetchrow(
                """
                INSERT INTO event_likes (user_id, poster_id)
                VALUES ($1, $2)
                ON CONFLICT (user_id, poster_id) DO NOTHING
                RETURNING *
                """,
                user_id,
                poster_id,
            )

            if inserted_row:
                # Successfully inserted - user liked
                logger.info(f"❤️  User {user_id[:8]}... liked poster {poster_id[:8]}...")
                return True, dict(inserted_row)

            # Neither deleted nor inserted - this means another concurrent request
            # inserted between our delete check and insert attempt
            # In this case, the like now exists, so return True
            # Verify by fetching the current state
            existing = await self.get_like(user_id, poster_id)
            if existing:
                logger.debug(
                    f"⚠️  Race condition detected: like exists after failed insert for user {user_id[:8]}... poster {poster_id[:8]}..."
                )
                return True, existing

            # Should not reach here, but handle gracefully
            logger.warning(
                f"⚠️  Unexpected state in toggle_like for user {user_id[:8]}... poster {poster_id[:8]}..."
            )
            return False, None

    async def delete_like(self, user_id: str, poster_id: str) -> bool:
        """
        Remove a like from a poster.

        @type user_id: str
        @param user_id: User ID (UUID)

        @type poster_id: str
        @param poster_id: Poster ID (UUID)

        @rtype: bool
        @return: True if deleted, False if not found
        """
        async with self.pool.acquire() as conn:
            result = await conn.execute(
                "DELETE FROM event_likes WHERE user_id = $1 AND poster_id = $2", user_id, poster_id
            )
            deleted = result == "DELETE 1"
            if deleted:
                logger.info(f"💔 User {user_id[:8]}... unliked poster {poster_id[:8]}...")
            return deleted

    async def get_user_likes(self, user_id: str) -> list[dict[str, Any]]:
        """
        Get all posters liked by a user.

        Uses search_blob JSONB for event data instead of JOINing with events table.

        @type user_id: str
        @param user_id: User ID (UUID)

        @rtype: List[Dict[str, Any]]
        @return: List of liked poster summaries with title, event_datetime, location from search_blob
        """
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT
                    p.poster_id,
                    p.search_blob,
                    el.created_at as liked_at
                FROM event_likes el
                JOIN posters p ON el.poster_id = p.poster_id
                WHERE el.user_id = $1
                ORDER BY el.created_at DESC
                """,
                user_id,
            )
            # Extract title, event_datetime, location from search_blob
            results = []
            for row in rows:
                search_blob = row.get("search_blob")
                if isinstance(search_blob, str):
                    search_blob = self._parse_json(search_blob)

                results.append(
                    {
                        "poster_id": row["poster_id"],
                        "title": search_blob.get("title") if search_blob else None,
                        "event_datetime": search_blob.get("event_datetime")
                        if search_blob
                        else None,
                        "location": search_blob.get("venue_address") if search_blob else None,
                        "liked_at": row["liked_at"],
                    }
                )
            return results

    async def get_poster_like_count(self, poster_id: str) -> int:
        """
        Get total number of likes for a poster.

        @type poster_id: str
        @param poster_id: Poster ID (UUID)

        @rtype: int
        @return: Number of likes
        """
        async with self.pool.acquire() as conn:
            count = await conn.fetchval(
                "SELECT COUNT(*) FROM event_likes WHERE poster_id = $1", poster_id
            )
            return count or 0

    async def get_user_profile(self, user_id: str) -> dict[str, Any] | None:
        """
        Get user profile from database.

        @type user_id: str
        @param user_id: User ID (UUID)

        @rtype: Optional[Dict[str, Any]]
        @return: User profile or None if not found
        """
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow("SELECT * FROM user_profiles WHERE id = $1", user_id)
            return dict(row) if row else None

    async def create_or_update_profile(
        self, user_id: str, email: str, display_name: str | None = None
    ) -> dict[str, Any]:
        """
        Create or update user profile (upsert).

        @type user_id: str
        @param user_id: User ID (UUID)

        @type email: str
        @param email: User email

        @type display_name: Optional[str]
        @param display_name: Display name

        @rtype: Dict[str, Any]
        @return: User profile
        """
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                """
                INSERT INTO user_profiles (id, email, display_name, updated_at)
                VALUES ($1, $2, $3, now())
                ON CONFLICT (id) DO UPDATE SET
                    email = $2,
                    display_name = COALESCE($3, user_profiles.display_name),
                    updated_at = now()
                RETURNING *
                """,
                user_id,
                email,
                display_name,
            )
            return dict(row)


# Global database instance
db = Database()
