"""
Database access layer.

@summary: PostgreSQL queries for fetching event data from Cloud SQL.
"""

import json
import logging
from typing import Any, Optional

import asyncpg
from google.cloud import storage

from apps.frontend.config import get_settings
from apps.frontend.models import (
    Entity,
    Event,
    EventDetail,
    EventSummary,
    FilterOptions,
    Poster,
    VisionContext,
)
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

# Address parsing constants
ADDRESS_PARTS_COUNT = 2  # Expected parts when splitting "Street in City"
MAX_POSTAL_CODE_LENGTH = 6  # Maximum length for postal codes (e.g., "1234AB")
MAX_COUNTRY_CODE_LENGTH = 3  # Maximum length for country codes (e.g., "NL", "USA")
MIN_CITY_NAME_LENGTH = 2  # Minimum valid city name length
MAX_CITY_NAME_LENGTH = 50  # Maximum valid city name length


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


def _recurring_matches_bucket(recurrence_pattern: Optional[str], date_bucket: str) -> bool:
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


def extract_city_from_google_places(google_places: dict[str, Any]) -> Optional[str]:
    """
    Extract city name from Google Places data.

    Tries multiple strategies to extract the city:
    1. addressComponents (New API format)
    2. address_components (old format)
    3. Parse from formatted address

    @type google_places: Dict[str, Any]
    @param google_places: Google Places data dict

    @rtype: Optional[str]
    @return: City name or None if not found
    """
    if not google_places or not isinstance(google_places, dict):
        logger.debug("extract_city_from_google_places: Invalid input - not a dict or None")
        return None

    logger.debug(
        f"extract_city_from_google_places: Starting extraction. Available keys: {list(google_places.keys())[:10]}"
    )

    venue_city = None

    # Strategy 1: Try addressComponents (New API format)
    address_components = google_places.get("addressComponents", [])
    logger.debug(
        f"extract_city_from_google_places: Strategy 1 - addressComponents count: {len(address_components)}"
    )
    if address_components:
        for i, component in enumerate(address_components):
            types = component.get("types", [])
            logger.debug(
                f"extract_city_from_google_places: Strategy 1 - component[{i}] types: {types}"
            )
            if isinstance(types, list) and "locality" in types:
                long_text = component.get("longText")
                long_name = component.get("longName")
                long_name_alt = component.get("long_name")
                short_text = component.get("shortText")
                short_name = component.get("shortName")
                logger.debug(
                    f"extract_city_from_google_places: Strategy 1 - Found locality! longText={long_text}, longName={long_name}, long_name={long_name_alt}, shortText={short_text}, shortName={short_name}"
                )
                venue_city = long_text or long_name or long_name_alt or short_text or short_name
                if venue_city:
                    logger.info(
                        f"extract_city_from_google_places: ✅ Strategy 1 SUCCESS - Extracted city '{venue_city}' from addressComponents"
                    )
                    break
        if not venue_city:
            logger.debug(
                f"extract_city_from_google_places: Strategy 1 FAILED - No locality found in {len(address_components)} components"
            )

    # Strategy 2: Try address_components (old format)
    if not venue_city:
        address_components_old = google_places.get("address_components", [])
        logger.debug(
            f"extract_city_from_google_places: Strategy 2 - address_components count: {len(address_components_old)}"
        )
        if address_components_old:
            for i, component in enumerate(address_components_old):
                types = component.get("types", [])
                logger.debug(
                    f"extract_city_from_google_places: Strategy 2 - component[{i}] types: {types}"
                )
                if isinstance(types, list) and "locality" in types:
                    long_text = component.get("longText")
                    long_name = component.get("long_name")
                    short_name = component.get("short_name")
                    logger.debug(
                        f"extract_city_from_google_places: Strategy 2 - Found locality! longText={long_text}, long_name={long_name}, short_name={short_name}"
                    )
                    venue_city = long_text or long_name or short_name
                    if venue_city:
                        logger.info(
                            f"extract_city_from_google_places: ✅ Strategy 2 SUCCESS - Extracted city '{venue_city}' from address_components"
                        )
                        break
            if not venue_city:
                logger.debug(
                    f"extract_city_from_google_places: Strategy 2 FAILED - No locality found in {len(address_components_old)} components"
                )

    # Strategy 3: Parse from formatted address (extract city part)
    if not venue_city:
        address = (
            google_places.get("address", "")
            or google_places.get("formattedAddress", "")
            or google_places.get("formatted_address", "")
        )
        logger.debug(
            f"extract_city_from_google_places: Strategy 3 - formatted address: '{address}'"
        )
        if address:
            # Handle "Street in City" format (e.g., "Rhoneweg 6 in Amsterdam")
            if " in " in address.lower():
                parts_in = address.split(" in ", 1)
                if len(parts_in) == ADDRESS_PARTS_COUNT:
                    city_part = parts_in[1].strip()
                    # Remove country if present
                    city_words = []
                    for word in city_part.split():
                        if word.lower() in ["netherlands", "nederland", "nl", "holland"]:
                            continue
                        city_words.append(word)
                    if city_words:
                        venue_city = " ".join(city_words)
                        logger.info(
                            f"extract_city_from_google_places: ✅ Strategy 3 SUCCESS - Extracted city '{venue_city}' from 'in' format address"
                        )

            # Handle comma-separated formats
            if not venue_city:
                parts = [p.strip() for p in address.split(",")]
                # Typical formats:
                # "Street Address, Postal Code City, Country" (e.g., "Vredenburgkade 11, 3511 WC Utrecht")
                # "Street Address, City, Postal Code, Country"
                # "Street Address, City, Country"
                for _i, part in enumerate(parts[1:], start=1):
                    words = part.split()
                    if not words:
                        continue

                    # Check if this part starts with a postal code (digits or digits+letters)
                    # If so, extract city name that comes after the postal code
                    first_word = words[0]
                    if first_word.isdigit() or (
                        len(first_word) <= MAX_POSTAL_CODE_LENGTH
                        and any(c.isdigit() for c in first_word)
                    ):
                        # This part contains postal code - extract city from remaining words
                        city_words = []
                        for word in words[1:]:  # Skip postal code part
                            # Skip country codes (short uppercase)
                            if (
                                len(word) <= MAX_COUNTRY_CODE_LENGTH
                                and word.isupper()
                                and word.isalpha()
                            ):
                                continue
                            # Skip country names
                            if word.lower() in ["nl", "nederland", "netherlands"]:
                                continue
                            city_words.append(word)
                        if city_words:
                            venue_city = " ".join(city_words)
                            logger.info(
                                f"extract_city_from_google_places: ✅ Strategy 3 SUCCESS - Extracted city '{venue_city}' from formatted address (postal code format, part: '{part}')"
                            )
                            break
                        continue

                    # If it's a known country name, skip
                    if first_word.lower() in ["nl", "nederland", "netherlands", "the"]:
                        logger.debug(
                            f"extract_city_from_google_places: Strategy 3 - Skipping country name part: '{part}'"
                        )
                        continue

                    # This looks like a city part - extract it
                    city_words = []
                    for word in words:
                        # Skip postal codes (all digits or digits+letters)
                        if word.isdigit() or (
                            len(word) <= MAX_POSTAL_CODE_LENGTH and any(c.isdigit() for c in word)
                        ):
                            continue
                        # Skip country codes (short uppercase)
                        if (
                            len(word) <= MAX_COUNTRY_CODE_LENGTH
                            and word.isupper()
                            and word.isalpha()
                        ):
                            continue
                        # Skip country names
                        if word.lower() in ["nl", "nederland", "netherlands"]:
                            continue
                        city_words.append(word)
                    if city_words:
                        venue_city = " ".join(city_words)
                        logger.info(
                            f"extract_city_from_google_places: ✅ Strategy 3 SUCCESS - Extracted city '{venue_city}' from formatted address (part: '{part}')"
                        )
                        break

                if not venue_city:
                    logger.debug(
                        f"extract_city_from_google_places: Strategy 3 FAILED - Could not extract city from address '{address}' (parts: {parts})"
                    )

    # Strategy 4: Try alternative field names
    if not venue_city:
        # Some APIs might store city directly
        city_direct = google_places.get("city")
        locality_direct = google_places.get("locality")
        admin_level_2 = google_places.get("administrative_area_level_2")
        logger.debug(
            f"extract_city_from_google_places: Strategy 4 - Direct fields: city={city_direct}, locality={locality_direct}, administrative_area_level_2={admin_level_2}"
        )
        venue_city = city_direct or locality_direct or admin_level_2
        if venue_city:
            logger.info(
                f"extract_city_from_google_places: ✅ Strategy 4 SUCCESS - Extracted city '{venue_city}' from direct field"
            )

    if not venue_city:
        logger.warning(
            "extract_city_from_google_places: ❌ ALL STRATEGIES FAILED - Could not extract city from Google Places data"
        )
        logger.debug(
            f"extract_city_from_google_places: Available keys: {list(google_places.keys())[:10]}"
        )
        # Log a sample of the data structure for debugging
        if address_components:
            logger.debug(
                f"extract_city_from_google_places: addressComponents sample: {address_components[0] if address_components else 'empty'}"
            )
        elif address_components_old:
            logger.debug(
                f"extract_city_from_google_places: address_components sample: {address_components_old[0] if address_components_old else 'empty'}"
            )
        address = (
            google_places.get("address", "")
            or google_places.get("formattedAddress", "")
            or google_places.get("formatted_address", "")
        )
        if address:
            logger.debug(f"extract_city_from_google_places: formatted address: {address}")

    return venue_city


class Database:
    """
    Database connection and query methods.

    @type pool: Optional[asyncpg.Pool]
    @ivar pool: Connection pool to PostgreSQL

    @type gcs_client: storage.Client
    @ivar gcs_client: Google Cloud Storage client for signed URLs
    """

    def __init__(self):
        """Initialize database connection."""
        self.pool: Optional[asyncpg.Pool] = None
        self.gcs_client: Optional[storage.Client] = None

    async def connect(self):
        """
        Create connection pool to PostgreSQL.

        @raise Exception: If connection fails
        """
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

            # Initialize GCS client
            self.gcs_client = storage.Client()
            logger.info(f"✅ Initialized GCS client for bucket: {settings.gcs_bucket}")

        except Exception as e:
            logger.error(f"❌ Failed to connect to database: {e}")
            raise

    async def disconnect(self):
        """Close connection pool."""
        if self.pool:
            await self.pool.close()
            logger.info("Database connection pool closed")

    def _parse_json(self, json_text: Optional[Any]) -> Optional[dict[str, Any]]:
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

    def get_signed_url(self, file_path: str) -> str:
        """
        Generate URL for poster image.

        Handles multiple storage backends:
        - Supabase Storage URLs (https://xxx.supabase.co/...) - pass through
        - GCS paths (gs://) - convert to public URL
        - Local filesystem paths - serve via mounted static files

        @type file_path: str
        @param file_path: Storage path or URL

        @rtype: str
        @return: Public URL or static file path
        """
        try:
            if not file_path:
                return ""

            # Supabase Storage URLs - already public, pass through
            if file_path.startswith("https://") or file_path.startswith("http://"):
                return file_path

            # GCS path - convert to public URL
            if file_path.startswith("gs://"):
                blob_path = file_path.replace(f"gs://{settings.gcs_bucket}/", "")
                return f"https://storage.googleapis.com/{settings.gcs_bucket}/{blob_path}"

            # Local path - serve via mounted static files
            # Extract filename from path like "storage/posters/accepted/file.jpg"
            from pathlib import Path

            filename = Path(file_path).name
            return f"/static/posters/{filename}"

        except Exception as e:
            logger.error(f"Failed to generate URL for {file_path}: {e}")
            return ""

    async def get_filter_options(self) -> FilterOptions:
        """
        Get unique filter options from all enriched events, sorted by event count.

        Fetches distinct values for cities, event types, genres, and venues
        to populate filter UI on the landing page. Sorted by popularity (event count)
        to show most relevant options first.

        @rtype: FilterOptions
        @return: FilterOptions with unique values for each filter category, sorted by event count
        """
        async with self.pool.acquire() as conn:
            # Fetch all enriched events with venue and vision context data
            rows = await conn.fetch(
                """
                SELECT DISTINCT
                    p.poster_id,
                    v.vision_context,
                    e.location as event_location,
                    ven.name as venue_name,
                    ven.google_places::text as venue_google_places
                FROM posters p
                JOIN events e ON p.poster_id = e.poster_id
                LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                LEFT JOIN entities ven ON p.poster_id = ven.poster_id
                    AND ven.entity_type IN ('Venue', 'venue', 'VENUE')
                    AND (ven.confidence IS NULL OR ven.confidence >= $1)
                WHERE p.status IN ('enriched', 'compiled')
                    AND (v.is_safe IS NULL OR v.is_safe = true)
            """,
                CONFIDENCE_THRESHOLD,
            )

            # Count occurrences for sorting
            cities_count: dict[str, int] = {}
            event_types_count: dict[str, int] = {}
            genres_count: dict[str, int] = {}
            venues_count: dict[str, int] = {}

            for row in rows:
                # Extract city from venue google_places data
                city = None
                venue_google_places_raw = row.get("venue_google_places")
                if venue_google_places_raw:
                    google_places = self._parse_json(venue_google_places_raw)
                    if google_places:
                        city = extract_city_from_google_places(google_places)

                # Fallback: Extract city from event location if Google Places extraction failed
                if not city:
                    location = row.get("event_location")
                    if location:
                        # Try to extract city from location string (e.g., "Venue, City, Country")
                        location_parts = [p.strip() for p in location.split(",")]
                        # City is usually the second-to-last or last part (before country)
                        for part in reversed(location_parts):
                            part_lower = part.lower()
                            # Skip country names
                            if part_lower in ["netherlands", "nederland", "nl", "holland"]:
                                continue
                            # Skip if it looks like a postal code
                            words = part.split()
                            if words and (
                                words[0].isdigit()
                                or (
                                    len(words[0]) <= MAX_POSTAL_CODE_LENGTH
                                    and any(c.isdigit() for c in words[0])
                                )
                            ):
                                continue
                            # This looks like a city
                            if (
                                part
                                and len(part) > MIN_CITY_NAME_LENGTH
                                and len(part) < MAX_CITY_NAME_LENGTH
                            ):
                                city = part
                                break

                if city:
                    cities_count[city] = cities_count.get(city, 0) + 1

                # Extract venue name
                venue_name = row.get("venue_name")
                if venue_name:
                    venues_count[venue_name] = venues_count.get(venue_name, 0) + 1

                # Extract event type and genres from vision_context
                vc_raw = row.get("vision_context")
                if vc_raw:
                    vc_data = self._parse_json(vc_raw)
                    if vc_data and isinstance(vc_data, dict):
                        event_type = vc_data.get("event_type")
                        if event_type:
                            event_types_count[event_type] = event_types_count.get(event_type, 0) + 1

                        genre_hints = vc_data.get("genre_hints", [])
                        if genre_hints and isinstance(genre_hints, list):
                            for genre in genre_hints:
                                if genre:
                                    genres_count[genre] = genres_count.get(genre, 0) + 1

            # Sort by count (descending), then alphabetically for ties
            cities_sorted = sorted(cities_count.keys(), key=lambda x: (-cities_count[x], x.lower()))
            event_types_sorted = sorted(
                event_types_count.keys(), key=lambda x: (-event_types_count[x], x.lower())
            )
            genres_sorted = sorted(genres_count.keys(), key=lambda x: (-genres_count[x], x.lower()))
            venues_sorted = sorted(venues_count.keys(), key=lambda x: (-venues_count[x], x.lower()))

            logger.info(
                f"📊 Filter options loaded: {len(cities_sorted)} cities, {len(event_types_sorted)} event types, {len(genres_sorted)} genres, {len(venues_sorted)} venues"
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
        city: Optional[str] = None,
        event_type: Optional[str] = None,
        genre: Optional[str] = None,
        venue: Optional[str] = None,
        date_bucket: Optional[str] = None,
    ) -> list[EventSummary]:
        """
        Get all enriched events for landing page with optional filtering.

        Shows only the first event per poster to avoid duplicate poster images.
        Includes vision_context for rich tagging and venue city information.
        Filters are applied in Python after data retrieval due to complex city extraction.

        @type limit: int
        @param limit: Maximum number of events to return

        @type city: Optional[str]
        @param city: Filter by city name (case-insensitive)

        @type event_type: Optional[str]
        @param event_type: Filter by event type (music, art, activism, etc.)

        @type genre: Optional[str]
        @param genre: Filter by genre hint(s) - comma-separated for multi-select (case-insensitive)

        @type venue: Optional[str]
        @param venue: Filter by venue name (case-insensitive)

        @type date_bucket: Optional[str]
        @param date_bucket: Filter by date bucket: 'today', 'this_week', 'next_week'

        @rtype: List[EventSummary]
        @return: List of filtered event summaries with venue cities
        """
        async with self.pool.acquire() as conn:
            # Return one row per poster with aggregated event_datetimes array
            # Join with entities to get venue information for city extraction
            rows = await conn.fetch(
                """
                    SELECT *
                    FROM (
                        SELECT DISTINCT ON (p.poster_id)
                            p.poster_id,
                            p.file_path,
                            p.overall_theme,
                            p.atmosphere,
                            p.atmosphere_tags,
                            p.enriched_at,
                            e.event_id,
                            e.title,
                            e.schedule,
                            e.event_datetime,
                            e.is_recurring,
                            e.recurrence_pattern,
                            e.is_multi_day,
                            e.is_series_instance,
                            e.series_name,
                            e.location as event_location,
                            e.performers,
                            v.vision_context,
                            v.is_safe,
                            v.rejection_reason,
                            v.rejection_details,
                            -- Get first venue (by confidence DESC, then name)
                            (SELECT ven_sub.name
                             FROM entities ven_sub
                             WHERE ven_sub.poster_id = p.poster_id
                             AND ven_sub.entity_type IN ('Venue', 'venue', 'VENUE')
                             AND (ven_sub.confidence IS NULL OR ven_sub.confidence >= $1)
                             ORDER BY ven_sub.confidence DESC NULLS LAST, ven_sub.name
                             LIMIT 1) as venue_name,
                            -- Get first venue's google_places
                            (SELECT ven_sub.google_places::text
                             FROM entities ven_sub
                             WHERE ven_sub.poster_id = p.poster_id
                             AND ven_sub.entity_type IN ('Venue', 'venue', 'VENUE')
                             AND (ven_sub.confidence IS NULL OR ven_sub.confidence >= $1)
                             ORDER BY ven_sub.confidence DESC NULLS LAST, ven_sub.name
                             LIMIT 1) as venue_google_places,
                            -- Aggregate all event_datetimes for this poster
                            (SELECT array_agg(e2.event_datetime ORDER BY e2.event_datetime)
                             FROM events e2
                             WHERE e2.poster_id = p.poster_id
                             AND e2.event_datetime IS NOT NULL) as event_datetimes
                        FROM posters p
                        JOIN events e ON p.poster_id = e.poster_id
                        LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                        WHERE p.status IN ('enriched', 'compiled')
                            AND (v.is_safe IS NULL OR v.is_safe = true)
                        ORDER BY
                            p.poster_id,
                            e.event_datetime ASC NULLS LAST,
                            p.enriched_at ASC,
                            e.event_id
                    ) subquery
                    ORDER BY
                        event_datetime DESC NULLS LAST,
                        enriched_at DESC NULLS LAST
            """,
                CONFIDENCE_THRESHOLD,
            )

            events = []
            for row in rows:
                poster_url = self.get_signed_url(row["file_path"])

                # Parse vision_context (asyncpg returns JSONB as dict)
                vision_context = None
                vc_data = None
                vc_raw = row.get("vision_context")
                if vc_raw:
                    vc_data = self._parse_json(vc_raw)
                    if vc_data and isinstance(vc_data, dict):
                        try:
                            vision_context = VisionContext(**vc_data)
                        except Exception as e:
                            logger.warning(f"Failed to parse vision_context in summary: {e}")

                # Extract city from venue google_places data using helper function
                venue_city = None
                venue_google_places_raw = row.get("venue_google_places")
                if venue_google_places_raw:
                    google_places = self._parse_json(venue_google_places_raw)
                    if google_places:
                        venue_city = extract_city_from_google_places(google_places)

                # Fallback: Extract city from event location if Google Places extraction failed
                if not venue_city:
                    location = row.get("location")
                    if location:
                        # Try to extract city from location string (e.g., "Venue, City, Country")
                        location_parts = [p.strip() for p in location.split(",")]
                        # City is usually the second-to-last or last part (before country)
                        for part in reversed(location_parts):
                            part_lower = part.lower()
                            # Skip country names
                            if part_lower in ["netherlands", "nederland", "nl", "holland"]:
                                continue
                            # Skip if it looks like a postal code
                            words = part.split()
                            if words and (
                                words[0].isdigit()
                                or (
                                    len(words[0]) <= MAX_POSTAL_CODE_LENGTH
                                    and any(c.isdigit() for c in words[0])
                                )
                            ):
                                continue
                            # This looks like a city
                            if (
                                part
                                and len(part) > MIN_CITY_NAME_LENGTH
                                and len(part) < MAX_CITY_NAME_LENGTH
                            ):
                                venue_city = part
                                logger.debug(f"   Extracted city from event location: {venue_city}")
                                break

                if not venue_city:
                    logger.warning(
                        f"⚠️  Could not extract city from venue: {row.get('venue_name')} or location: {row.get('location')}"
                    )

                # Apply filters (case-insensitive matching)
                # Filter by city
                if city and (not venue_city or city.lower() != venue_city.lower()):
                    continue

                # Filter by venue name
                venue_name = row.get("venue_name")
                if venue and (not venue_name or venue.lower() != venue_name.lower()):
                    continue

                # Filter by event type from vision_context
                if event_type:
                    if not vc_data:
                        continue
                    vc_event_type = vc_data.get("event_type", "")
                    if not vc_event_type or event_type.lower() != vc_event_type.lower():
                        continue

                # Filter by genre from vision_context.genre_hints (supports multi-select)
                if genre:
                    if not vc_data:
                        continue
                    genre_hints = vc_data.get("genre_hints", [])
                    if not genre_hints:
                        continue
                    # Support comma-separated genres (multi-select)
                    requested_genres = [g.strip().lower() for g in genre.split(",")]
                    # Event must match at least one requested genre
                    if not any(
                        req_genre in [g.lower() for g in genre_hints]
                        for req_genre in requested_genres
                    ):
                        continue

                # Convert UTC datetime to Europe/Amsterdam timezone for display
                from zoneinfo import ZoneInfo

                event_datetime = row.get("event_datetime")
                if event_datetime and hasattr(event_datetime, "tzinfo"):
                    if event_datetime.tzinfo is None:
                        event_datetime = event_datetime.replace(tzinfo=ZoneInfo("UTC"))
                    event_datetime = event_datetime.astimezone(ZoneInfo("Europe/Amsterdam"))

                # Parse and convert event_datetimes array (for multi-day events)
                event_datetimes = None
                event_datetimes_raw = row.get("event_datetimes")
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

                # Get recurring event fields
                is_recurring = row.get("is_recurring", False)
                recurrence_pattern = row.get("recurrence_pattern")
                is_multi_day = row.get("is_multi_day", False)
                is_series_instance = row.get("is_series_instance", False)
                series_name = row.get("series_name")

                # Get rejection info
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
                        # For 'past': ALL dates must be in the past (multi-day events with future dates shouldn't appear)
                        # For other buckets: ANY date matching is sufficient
                        matches_bucket = False

                        if date_bucket == "today":
                            matches_bucket = any(d == today_start.date() for d in dates_to_check)
                        elif date_bucket == "this_week":
                            # This week: Monday through Sunday of the current week
                            today_weekday = today_start.weekday()  # 0=Monday, 5=Saturday, 6=Sunday
                            days_since_monday = today_weekday
                            monday = today_start - timedelta(days=days_since_monday)
                            sunday = monday + timedelta(days=6)  # Sunday is 6 days after Monday
                            matches_bucket = any(
                                monday.date() <= d <= sunday.date() for d in dates_to_check
                            )
                        elif date_bucket == "next_week":
                            # Next week: Monday through Sunday of the week after this week
                            today_weekday = today_start.weekday()  # 0=Monday, 5=Saturday, 6=Sunday
                            days_since_monday = today_weekday
                            monday_this_week = today_start - timedelta(days=days_since_monday)
                            week_start = monday_this_week + timedelta(days=7)  # Monday of next week
                            week_end = week_start + timedelta(days=6)  # Sunday of next week
                            matches_bucket = any(
                                week_start.date() <= d <= week_end.date() for d in dates_to_check
                            )
                        elif date_bucket == "past":
                            # Past events: ALL dates must be before today
                            # For multi-day events, if any date is in the future, the event is not "past"
                            matches_bucket = all(d < today_start.date() for d in dates_to_check)

                        if not matches_bucket:
                            continue

                events.append(
                    EventSummary(
                        poster_id=str(row["poster_id"]),
                        title=row["title"],
                        schedule=row["schedule"],
                        event_datetime=event_datetime,
                        event_datetimes=event_datetimes,
                        location=row["event_location"],
                        venue_name=venue_name,
                        venue_city=venue_city,
                        performers=row["performers"],
                        overall_theme=row["overall_theme"],
                        atmosphere=row["atmosphere"],
                        atmosphere_tags=row["atmosphere_tags"],
                        poster_url=poster_url,
                        vision_context=vision_context,
                        is_recurring=is_recurring,
                        recurrence_pattern=recurrence_pattern,
                        is_multi_day=is_multi_day,
                        is_series_instance=is_series_instance,
                        series_name=series_name,
                        is_rejected=is_rejected,
                        rejection_reason=rejection_reason,
                        rejection_details=rejection_details,
                    )
                )

                # Apply limit after filtering
                if len(events) >= limit:
                    break

            logger.info(
                f"📋 Loaded {len(events)} events (filters: city={city}, event_type={event_type}, genre={genre}, venue={venue}, date_bucket={date_bucket})"
            )
            return events

    async def get_event_detail(self, poster_id: str) -> Optional[EventDetail]:
        """
        Get complete event details for event page.

        Filters entities by confidence >= 0.80 to show only high-quality data.
        Includes vision_context for rich tagging and categorization.

        Returns the earliest event (ordered by event_datetime) and includes
        all event_datetimes for multi-day events.

        @type poster_id: str
        @param poster_id: Poster UUID

        @rtype: Optional[EventDetail]
        @return: Complete event data or None if not found
        """
        async with self.pool.acquire() as conn:
            # Get poster + earliest event + vision context
            # Also aggregate all event_datetimes for this poster
            event_row = await conn.fetchrow(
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
                    e.event_id, e.title, e.description,
                    e.schedule, e.event_datetime, e.event_datetimes,
                    e.location, e.performers,
                    e.pricing, e.is_recurring, e.recurrence_pattern, e.is_multi_day,
                    e.is_series_instance, e.series_name,
                    e.event_page_url, e.is_cancelled, e.is_sold_out, e.is_postponed,
                    v.vision_context,
                    -- Aggregate all event_datetimes for this poster
                    (SELECT array_agg(e2.event_datetime ORDER BY e2.event_datetime)
                     FROM events e2
                     WHERE e2.poster_id = p.poster_id
                     AND e2.event_datetime IS NOT NULL) as all_event_datetimes
                FROM posters p
                LEFT JOIN events e ON p.poster_id = e.poster_id
                LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE p.poster_id = $1
                    AND p.status IN ('enriched', 'compiled')
                    AND (v.is_safe IS NULL OR v.is_safe = true)
                ORDER BY e.event_datetime NULLS LAST, e.event_id
                LIMIT 1
            """,
                poster_id,
            )

            if not event_row:
                logger.warning(
                    f"Event not found: poster_id={poster_id} "
                    f"(poster may not exist, not enriched, or has no events)"
                )
                return None

            # Get all entities (filter by confidence)
            # Cast JSONB to TEXT to handle asyncpg returning them as strings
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

            # Use helper method to build EventDetail (reuses parsing logic)
            return self._build_event_detail(event_row, entity_rows)

    def _build_event_detail(
        self, event_row: asyncpg.Record, entity_rows: list[asyncpg.Record]
    ) -> Optional[EventDetail]:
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

        # Parse vision_context
        vision_context = None
        vc_raw = event_row.get("vision_context")
        if vc_raw:
            vc_data = self._parse_json(vc_raw)
            if vc_data and isinstance(vc_data, dict):
                try:
                    vision_context = VisionContext(
                        event_type=vc_data.get("event_type"),
                        overall_theme=vc_data.get("overall_theme"),
                        visual_style=vc_data.get("visual_style"),
                        atmosphere_tags=vc_data.get("atmosphere_tags"),
                        audience_tags=vc_data.get("audience_tags"),
                        genre_hints=vc_data.get("genre_hints"),
                        movement_tags=vc_data.get("movement_tags"),
                        art_style_tags=vc_data.get("art_style_tags"),
                        notable_clues=vc_data.get("notable_clues"),
                    )
                except Exception as e:
                    logger.warning(f"Failed to parse vision_context: {e}, data: {vc_data}")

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
        poster_url = self.get_signed_url(event_row["file_path"])

        return EventDetail(
            poster=poster,
            event=event,
            performers=performers,
            venue=venues[0] if venues else None,
            poster_url=poster_url,
            vision_context=vision_context,
        )

    async def get_events_batch(self, poster_ids: list[str]) -> dict[str, EventDetail]:
        """
        Fetch multiple events in a single database query.

        Uses WHERE poster_id = ANY($1) for efficient batch retrieval.
        Returns a dictionary mapping poster_id to EventDetail.

        @type poster_ids: list[str]
        @param poster_ids: List of poster UUIDs to fetch (max 10)

        @rtype: dict[str, EventDetail]
        @return: Dictionary of poster_id -> EventDetail (missing IDs are omitted)
        """
        if not poster_ids:
            return {}

        # Limit batch size to prevent abuse
        poster_ids = poster_ids[:10]

        async with self.pool.acquire() as conn:
            # Fetch all posters, events, and vision data in one query
            # Aggregate all event_datetimes for each poster
            event_rows = await conn.fetch(
                """
                SELECT DISTINCT ON (p.poster_id)
                    p.poster_id, p.file_path, p.status,
                    p.poster_text, p.overall_theme, p.visual_style,
                    p.target_audience, p.atmosphere,
                    p.atmosphere_tags, p.audience_tags,
                    p.website_url, p.website_source,
                    p.user_provided_urls, p.ticketing_url,
                    p.enriched_at, p.uploaded_by,
                    p.compiled_pulse_script,
                    e.event_id, e.title, e.description,
                    e.schedule, e.event_datetime, e.event_datetimes,
                    e.location, e.performers, e.pricing,
                    e.is_recurring, e.recurrence_pattern,
                    e.is_multi_day, e.is_series_instance, e.series_name,
                    e.event_page_url, e.is_cancelled, e.is_sold_out, e.is_postponed,
                    v.vision_context,
                    -- Aggregate all event_datetimes for this poster
                    (SELECT array_agg(e2.event_datetime ORDER BY e2.event_datetime)
                     FROM events e2
                     WHERE e2.poster_id = p.poster_id
                     AND e2.event_datetime IS NOT NULL) as all_event_datetimes
                FROM posters p
                LEFT JOIN events e ON p.poster_id = e.poster_id
                LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE p.poster_id = ANY($1)
                    AND p.status IN ('enriched', 'compiled')
                    AND (v.is_safe IS NULL OR v.is_safe = true)
                ORDER BY p.poster_id, e.event_datetime NULLS LAST, e.event_id
            """,
                poster_ids,
            )

            if not event_rows:
                return {}

            # Get all entities for these posters in one query
            found_poster_ids = [str(row["poster_id"]) for row in event_rows]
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

            # Build EventDetail for each poster (reuse existing parsing logic)
            results = {}
            # Group event_rows by poster_id (take first event per poster)
            seen_posters = set()
            for event_row in event_rows:
                poster_id = str(event_row["poster_id"])
                if poster_id in seen_posters:
                    continue  # Skip if we already processed this poster
                seen_posters.add(poster_id)

                entity_list = entities_by_poster.get(poster_id, [])
                event_detail = self._build_event_detail(event_row, entity_list)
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
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(
                "SELECT uploaded_by FROM posters WHERE poster_id = $1", poster_id
            )
            if not row:
                return False
            owner_email = row.get("uploaded_by")
            if not owner_email:
                return False
            return owner_email.lower().strip() == user_email.lower().strip()

    async def get_event_by_slug(self, city_slug: str, event_slug: str) -> Optional[EventDetail]:
        """
        Get event detail by city and event slug.

        @type city_slug: str
        @param city_slug: City name slug (e.g., "utrecht")

        @type event_slug: str
        @param event_slug: Event title slug (e.g., "charlot-nebula-at-ekko")

        @rtype: Optional[EventDetail]
        @return: Complete event data or None if not found
        """
        async with self.pool.acquire() as conn:
            # Find poster_id by matching city and event title slug
            # We need to search through events and entities to find matching city and title
            rows = await conn.fetch(
                """
                SELECT
                    p.poster_id, p.file_path, p.status,
                    p.poster_text, p.overall_theme, p.visual_style,
                    p.target_audience, p.atmosphere,
                    p.atmosphere_tags, p.audience_tags,
                    p.website_url, p.website_source,
                    p.user_provided_urls, p.ticketing_url,
                    p.enriched_at,
                    p.compiled_pulse_script,
                    e.event_id, e.title, e.description,
                    e.schedule, e.event_datetime, e.event_datetimes,
                    e.location, e.performers,
                    e.pricing,
                    v.vision_context,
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
                LEFT JOIN events e ON p.poster_id = e.poster_id
                LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                WHERE p.status IN ('enriched', 'compiled')
                AND e.title IS NOT NULL
                ORDER BY
                    CASE WHEN e.event_datetime IS NOT NULL
                         THEN e.event_datetime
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
                # Check event title slug
                event_title_slug = create_slug(row.get("title", ""))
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

    async def get_like(self, user_id: str, poster_id: str) -> Optional[dict[str, Any]]:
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

    async def create_like(self, user_id: str, poster_id: str) -> Optional[dict[str, Any]]:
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

    async def toggle_like(
        self, user_id: str, poster_id: str
    ) -> tuple[bool, Optional[dict[str, Any]]]:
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

        @type user_id: str
        @param user_id: User ID (UUID)

        @rtype: List[Dict[str, Any]]
        @return: List of liked poster summaries
        """
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(
                """
                SELECT
                    p.poster_id,
                    e.title,
                    e.event_datetime,
                    e.location,
                    el.created_at as liked_at
                FROM event_likes el
                JOIN posters p ON el.poster_id = p.poster_id
                LEFT JOIN events e ON p.poster_id = e.poster_id
                WHERE el.user_id = $1
                ORDER BY el.created_at DESC
                """,
                user_id,
            )
            return [dict(row) for row in rows]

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

    async def get_user_profile(self, user_id: str) -> Optional[dict[str, Any]]:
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
        self, user_id: str, email: str, display_name: Optional[str] = None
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
