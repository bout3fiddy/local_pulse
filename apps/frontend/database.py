"""
Database access layer.

@summary: PostgreSQL queries for fetching event data from Cloud SQL.
"""

import logging
from typing import Any

import asyncpg

from apps.frontend.config import get_settings
from apps.frontend.constants import (
    EVENT_SLUG_LOOKUP_LIMIT,
)
from apps.frontend.models import EventDetail, EventSummary, FilterOptions
from apps.frontend.repositories.consent_repository import ConsentRepository
from apps.frontend.repositories.event_query_repository import EventQueryRepository
from apps.frontend.repositories.like_repository import LikeRepository
from apps.frontend.repositories.poster_repository import PosterRepository
from apps.frontend.repositories.profile_repository import ProfileRepository
from apps.frontend.repositories.search_telemetry_repository import SearchTelemetryRepository
from apps.frontend.serializers.event_detail import (
    build_event_detail_from_search_blob,
    build_mock_event_detail,
)
from apps.frontend.serializers.event_summary import build_event_summary
from apps.frontend.services.poster_urls import build_poster_url
from apps.frontend.services.slug_service import create_slug, parse_event_slug
from apps.frontend.utils.json_utils import parse_json_field
from apps.frontend.utils.perf_logging import log_timing, log_timing_always, start_timer
from apps.frontend.utils.search_blob import (
    extract_search_blob_fields,
    parse_event_datetime,
    parse_event_datetimes,
)
from apps.shared.constants import MIN_CITY_NAME_LENGTH as CONST_MIN_CITY_NAME_LENGTH

logger = logging.getLogger(__name__)
settings = get_settings()


class Database:
    """
    Database connection and query methods.

    @type pool: Optional[asyncpg.Pool]
    @ivar pool: Connection pool to PostgreSQL
    """

    def __init__(self) -> None:
        """Initialize database connection."""
        self.pool: asyncpg.Pool | None = None
        self._visual_test_mode = settings.visual_test_mode
        self._event_queries: EventQueryRepository | None = None
        self._poster_repo: PosterRepository | None = None
        self._like_repo: LikeRepository | None = None
        self._profile_repo: ProfileRepository | None = None
        self._consent_repo: ConsentRepository | None = None
        self._search_telemetry_repo: SearchTelemetryRepository | None = None

    def _initialize_repositories(self) -> None:
        if self.pool is None:
            return
        self._event_queries = EventQueryRepository(self.pool)
        self._poster_repo = PosterRepository(self.pool)
        self._like_repo = LikeRepository(self.pool)
        self._profile_repo = ProfileRepository(self.pool)
        self._consent_repo = ConsentRepository(self.pool)
        self._search_telemetry_repo = SearchTelemetryRepository(self.pool)

    def _ensure_repositories(self) -> None:
        if self.pool is None:
            raise RuntimeError("Database pool not initialized. Call connect() first.")
        if (
            self._event_queries is None
            or self._poster_repo is None
            or self._like_repo is None
            or self._profile_repo is None
            or self._consent_repo is None
            or self._search_telemetry_repo is None
        ):
            self._initialize_repositories()

    async def connect(self) -> None:
        """
        Create connection pool to PostgreSQL.

        In visual test mode, skips database connection and uses mock data.
        """
        if self._visual_test_mode:
            logger.info("🧪 VISUAL_TEST_MODE: Skipping database connection (using mock data)")
            return

        if not settings.database_url:
            raise ValueError("SUPABASE_DATABASE_URL not configured")

        try:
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
                pool_kwargs["statement_cache_size"] = 0
                logger.info("🔌 Supabase detected: disabled statement caching for pgbouncer")

            self.pool = await asyncpg.create_pool(settings.database_url, **pool_kwargs)
            logger.info("✅ Connected to PostgreSQL database")
            self._initialize_repositories()

        except Exception as e:
            logger.error(f"❌ Failed to connect to database: {e}")
            raise

    async def disconnect(self) -> None:
        """Close connection pool."""
        if self.pool:
            await self.pool.close()
            self.pool = None
            self._event_queries = None
            self._poster_repo = None
            self._like_repo = None
            self._profile_repo = None
            self._consent_repo = None
            self._search_telemetry_repo = None
            logger.info("Database connection pool closed")

    def _get_mock_events(self) -> list[EventSummary]:
        """
        Return mock events for visual testing.

        Provides minimal data needed to render the poster grid in visual tests.
        Uses diverse international cities and venues for realistic testing.
        """
        from datetime import datetime, timedelta, timezone

        now = datetime.now(timezone.utc)
        mock_events: list[EventSummary] = []

        # International mock data for varied testing
        mock_data = [
            ("Tokyo Jazz Night", "Blue Note Tokyo", "Tokyo", ["Hiromi Uehara"], "jazz"),
            ("Berlin Techno Rave", "Berghain", "Berlin", ["Ellen Allien"], "electronic"),
            ("São Paulo Samba", "Casa de Francisca", "São Paulo", ["Elza Soares"], "samba"),
            ("London Indie Fest", "The Roundhouse", "London", ["Arctic Monkeys"], "rock"),
            ("NYC Hip Hop", "Apollo Theater", "New York", ["Kendrick Lamar"], "hip-hop"),
            ("Seoul K-Pop Live", "Olympic Gymnastics Arena", "Seoul", ["BTS"], "k-pop"),
        ]

        for i, (title, venue, city, artists, event_type) in enumerate(mock_data):
            mock_events.append(
                EventSummary(
                    poster_id=f"mock-poster-{i}",
                    title=title,
                    schedule=None,
                    event_datetime=now + timedelta(days=i),
                    event_datetimes=None,
                    location=f"{venue}, {city}",
                    venue_name=venue,
                    venue_city=city,
                    performers=artists,
                    overall_theme="Music",
                    atmosphere="Energetic",
                    atmosphere_tags=["live", "concert"],
                    event_type=event_type,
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
        """Return mock filter options for visual testing with international cities."""
        return FilterOptions(
            cities=["Tokyo", "Berlin", "São Paulo", "London", "New York", "Seoul"],
            event_types=["music", "art", "workshop", "festival", "performance"],
            genres=["electronic", "jazz", "rock", "hip-hop", "samba", "k-pop"],
            venues=["Blue Note Tokyo", "Berghain", "The Roundhouse", "Apollo Theater"],
        )

    def get_poster_url(self, file_path: str) -> str:
        """
        Generate URL for poster image.

        Handles storage backends:
        - Supabase Storage URLs (https://xxx.supabase.co/...) - pass through
        - Local filesystem paths - serve via mounted static files
        """
        try:
            return build_poster_url(file_path)
        except Exception as e:
            # Safe fallback: poster URLs should never block rendering the page.
            logger.error(f"Failed to generate URL for {file_path}: {e}")
            return ""

    async def get_filter_options(self) -> FilterOptions:
        """
        Get unique filter options from all compiled posters, sorted by event count.
        """
        if self._visual_test_mode:
            return self._get_mock_filter_options()

        self._ensure_repositories()
        total_start = start_timer()
        rows_start = start_timer()
        rows = await self._event_queries.fetch_filter_rows()  # type: ignore[union-attr]
        log_timing(logger=logger, label="db.filters.fetch_rows", start=rows_start)

        cities_count: dict[str, int] = {}
        event_types_count: dict[str, int] = {}
        genres_count: dict[str, int] = {}
        venues_count: dict[str, int] = {}

        for row in rows:
            search_blob = parse_json_field(row.get("search_blob"))
            if not isinstance(search_blob, dict):
                continue

            fields = extract_search_blob_fields(search_blob)
            city = fields["venue_city"]
            if city:
                cities_count[city] = cities_count.get(city, 0) + 1

            venue_name = fields["venue_name"]
            if venue_name:
                venues_count[venue_name] = venues_count.get(venue_name, 0) + 1

            for tag in fields["genre_tags"]:
                genres_count[tag] = genres_count.get(tag, 0) + 1

            event_type_value = fields["event_type"]
            if event_type_value:
                event_types_count[event_type_value] = event_types_count.get(event_type_value, 0) + 1

        cities_sorted = sorted(cities_count.keys(), key=lambda x: (-cities_count[x], x.lower()))
        event_types_sorted = sorted(
            event_types_count.keys(), key=lambda x: (-event_types_count[x], x.lower())
        )
        genres_sorted = sorted(genres_count.keys(), key=lambda x: (-genres_count[x], x.lower()))
        venues_sorted = sorted(venues_count.keys(), key=lambda x: (-venues_count[x], x.lower()))

        logger.info(
            "📊 Filter options loaded from search_blob: %s cities, %s event types, %s genres, %s venues",
            len(cities_sorted),
            len(event_types_sorted),
            len(genres_sorted),
            len(venues_sorted),
        )
        log_timing_always(logger=logger, label="db.filters.total", start=total_start)

        return FilterOptions(
            cities=cities_sorted,
            event_types=event_types_sorted,
            genres=genres_sorted,
            venues=venues_sorted,
        )

    def _build_event_summary_from_row(self, row: asyncpg.Record) -> EventSummary | None:
        search_blob = parse_json_field(row.get("search_blob"))
        if not isinstance(search_blob, dict):
            return None

        fields = extract_search_blob_fields(search_blob)
        if not fields.get("title"):
            return None

        poster_url = self.get_poster_url(row["file_path"])
        event_datetime = parse_event_datetime(search_blob)
        event_datetimes = parse_event_datetimes(search_blob)

        is_safe = row.get("is_safe", True)
        is_rejected = not is_safe if is_safe is not None else False

        return build_event_summary(
            poster_id=str(row["poster_id"]),
            poster_url=poster_url,
            fields=fields,
            event_datetime=event_datetime,
            event_datetimes=event_datetimes,
            location=search_blob.get("venue_address"),
            overall_theme=row.get("overall_theme"),
            atmosphere=row.get("atmosphere"),
            is_rejected=is_rejected,
            rejection_reason=row.get("rejection_reason"),
            rejection_details=row.get("rejection_details"),
        )

    async def get_all_events(
        self,
        *,
        limit: int = 50,
        city: str | None = None,
        event_type: str | None = None,
        genre: str | None = None,
        venue: str | None = None,
        offset: int = 0,
    ) -> list[EventSummary]:
        """
        Get enriched events for landing page with optional filtering and pagination.
        """
        if self._visual_test_mode:
            mock_events = self._get_mock_events()
            logger.info("🧪 VISUAL_TEST_MODE: Returning %s mock events", len(mock_events))
            return mock_events[:limit]

        self._ensure_repositories()
        total_start = start_timer()

        normalized_city = city.strip().lower() if city else None
        normalized_venue = venue.strip().lower() if venue else None
        normalized_event_type = event_type.strip().lower() if event_type else None
        genre_tags = None
        if genre:
            genre_tags = [g.strip().lower() for g in genre.split(",") if g.strip()]
            if not genre_tags:
                genre_tags = None

        events: list[EventSummary] = []

        rows_start = start_timer()
        rows = await self._event_queries.fetch_event_rows(  # type: ignore[union-attr]
            limit=limit,
            offset=offset,
            city=normalized_city,
            event_type=normalized_event_type,
            venue=normalized_venue,
            genre_tags=genre_tags,
        )
        log_timing(logger=logger, label="db.events.fetch_rows", start=rows_start)
        for row in rows:
            event = self._build_event_summary_from_row(row)
            if event:
                events.append(event)

        log_timing_always(logger=logger, label="db.events.total", start=total_start)
        return events

    async def search_events(self, query: str, limit: int) -> list[EventSummary]:
        """Search events by full-text search on search_blob."""
        if self._visual_test_mode:
            return []

        self._ensure_repositories()
        total_start = start_timer()
        rows_start = start_timer()
        rows = await self._event_queries.fetch_search_rows(query, limit)  # type: ignore[union-attr]
        log_timing(logger=logger, label="db.events.search_rows", start=rows_start)

        events: list[EventSummary] = []
        for row in rows:
            event = self._build_event_summary_from_row(row)
            if event:
                events.append(event)

        logger.info("🔎 Search returned %s events for query '%s'", len(events), query)
        log_timing_always(logger=logger, label="db.events.search.total", start=total_start)
        return events

    async def get_event_detail(self, poster_id: str) -> EventDetail | None:
        """Get complete event details for event page."""
        if self._visual_test_mode:
            logger.info("🧪 VISUAL_TEST_MODE: Returning mock event detail for %s", poster_id)
            return build_mock_event_detail(poster_id)

        self._ensure_repositories()
        total_start = start_timer()
        poster_start = start_timer()
        poster_row = await self._event_queries.fetch_poster_row(poster_id)  # type: ignore[union-attr]
        log_timing(logger=logger, label="db.events.detail.poster_row", start=poster_start)
        if not poster_row:
            logger.warning(
                "Event not found: poster_id=%s (poster may not exist or not enriched)",
                poster_id,
            )
            log_timing_always(logger=logger, label="db.events.detail.total", start=total_start)
            return None

        entity_start = start_timer()
        entity_rows = await self._event_queries.fetch_entity_rows(poster_id)  # type: ignore[union-attr]
        log_timing(logger=logger, label="db.events.detail.entity_rows", start=entity_start)
        poster_url = self.get_poster_url(poster_row["file_path"])
        event_detail = build_event_detail_from_search_blob(
            poster_row,
            entity_rows,
            poster_url=poster_url,
        )
        log_timing_always(logger=logger, label="db.events.detail.total", start=total_start)
        return event_detail

    async def get_events_batch(self, poster_ids: list[str]) -> dict[str, EventDetail]:
        """Fetch multiple events in a single database query."""
        if not poster_ids:
            return {}

        poster_ids = poster_ids[:10]

        if self._visual_test_mode:
            logger.info(
                "🧪 VISUAL_TEST_MODE: Returning mock events batch for %s posters",
                len(poster_ids),
            )
            return {pid: build_mock_event_detail(pid) for pid in poster_ids}

        self._ensure_repositories()
        total_start = start_timer()
        poster_rows_start = start_timer()
        poster_rows = await self._event_queries.fetch_poster_rows_batch(poster_ids)  # type: ignore[union-attr]
        log_timing(logger=logger, label="db.events.batch.poster_rows", start=poster_rows_start)
        if not poster_rows:
            log_timing_always(logger=logger, label="db.events.batch.total", start=total_start)
            return {}

        found_poster_ids = [str(row["poster_id"]) for row in poster_rows]
        entity_rows_start = start_timer()
        entity_rows = await self._event_queries.fetch_entity_rows_batch(  # type: ignore[union-attr]
            found_poster_ids
        )
        log_timing(logger=logger, label="db.events.batch.entity_rows", start=entity_rows_start)

        entities_by_poster: dict[str, list[asyncpg.Record]] = {}
        for row in entity_rows:
            pid = str(row["poster_id"])
            entities_by_poster.setdefault(pid, []).append(row)

        results: dict[str, EventDetail] = {}
        for poster_row in poster_rows:
            poster_id = str(poster_row["poster_id"])
            entity_list = entities_by_poster.get(poster_id, [])
            poster_url = self.get_poster_url(poster_row["file_path"])
            event_detail = build_event_detail_from_search_blob(
                poster_row,
                entity_list,
                poster_url=poster_url,
            )
            if event_detail:
                results[poster_id] = event_detail

        logger.info("📦 Batch fetched %s events from %s requested", len(results), len(poster_ids))
        log_timing_always(logger=logger, label="db.events.batch.total", start=total_start)
        return results

    async def verify_poster_ownership(self, poster_id: str, user_email: str) -> bool:
        """Verify if the given user owns the poster."""
        self._ensure_repositories()
        poster = await self._poster_repo.fetch_metadata(poster_id)  # type: ignore[union-attr]
        if not poster:
            return False
        owner_email = poster.get("uploaded_by")
        if not owner_email:
            return False
        return owner_email.lower().strip() == user_email.lower().strip()

    async def get_poster_metadata(self, poster_id: str) -> dict[str, Any] | None:
        """Fetch poster metadata needed for ownership checks and deletion."""
        self._ensure_repositories()
        return await self._poster_repo.fetch_metadata(poster_id)  # type: ignore[union-attr]

    async def delete_poster(self, poster_id: str) -> bool:
        """Delete a poster and related event data."""
        self._ensure_repositories()
        return await self._poster_repo.delete_poster(poster_id)  # type: ignore[union-attr]

    async def get_event_by_slug(self, city_slug: str, event_slug: str) -> EventDetail | None:
        """Get event detail by city and event slug."""
        self._ensure_repositories()

        base_event_slug, poster_suffix = parse_event_slug(event_slug)
        normalized_city_slug = city_slug.strip().lower() if city_slug else ""

        if poster_suffix:
            row = await self._event_queries.fetch_by_poster_prefix(  # type: ignore[union-attr]
                poster_suffix
            )
            if row and self._row_matches_slug(row, normalized_city_slug, base_event_slug):
                return await self.get_event_detail(str(row["poster_id"]))

        title_hint = None
        if base_event_slug:
            title_hint = f"%{base_event_slug.replace('-', ' ')}%"
        city_hint = None
        if normalized_city_slug:
            city_hint = f"%{normalized_city_slug.replace('-', ' ')}%"

        candidates = await self._event_queries.fetch_slug_candidates(  # type: ignore[union-attr]
            title_hint=title_hint,
            city_hint=city_hint,
            limit=EVENT_SLUG_LOOKUP_LIMIT,
        )

        for row in candidates:
            if self._row_matches_slug(row, normalized_city_slug, base_event_slug):
                return await self.get_event_detail(str(row["poster_id"]))

        return None

    def _row_matches_slug(
        self,
        row: asyncpg.Record,
        city_slug: str,
        base_event_slug: str,
    ) -> bool:
        search_blob = parse_json_field(row.get("search_blob"))
        title = search_blob.get("title") if isinstance(search_blob, dict) else ""
        if not title:
            return False

        event_title_slug = create_slug(title)
        if event_title_slug != base_event_slug:
            return False

        if not city_slug:
            return True

        venue_city = self._extract_city_from_row(row, search_blob)
        if not venue_city:
            return False

        city_slug_check = create_slug(venue_city)
        return city_slug_check == city_slug

    def _extract_city_from_row(
        self,
        row: asyncpg.Record,
        search_blob: dict[str, Any] | None,
    ) -> str | None:
        if isinstance(search_blob, dict):
            venue_city = search_blob.get("venue_city")
            if (
                isinstance(venue_city, str)
                and len(venue_city.strip()) >= CONST_MIN_CITY_NAME_LENGTH
            ):
                return venue_city.strip()

        venue_google_places_raw = row.get("venue_google_places_text")
        google_places = parse_json_field(venue_google_places_raw)
        if not isinstance(google_places, dict):
            return None

        address_components = google_places.get("addressComponents", [])
        if isinstance(address_components, list):
            for component in address_components:
                types = component.get("types", [])
                if "locality" in types:
                    return (
                        component.get("longText")
                        or component.get("longName")
                        or component.get("long_name")
                    )

        address_components_old = google_places.get("address_components", [])
        if isinstance(address_components_old, list):
            for component in address_components_old:
                types = component.get("types", [])
                if "locality" in types:
                    return component.get("longText") or component.get("long_name")

        address = google_places.get("address", "") or google_places.get("formattedAddress", "")
        if isinstance(address, str) and address:
            parts = [part.strip() for part in address.split(",") if part.strip()]
            for part in parts[1:]:
                words = part.split()
                if words and any(char.isdigit() for char in words[0]):
                    city_words = []
                    for word in words:
                        if any(char.isdigit() for char in word):
                            continue
                        if len(word) <= CONST_MIN_CITY_NAME_LENGTH and word.isupper():
                            continue
                        city_words.append(word)
                    # Check if extracted words aren't just country names
                    from apps.shared.locale_data import is_country_name

                    if city_words and not is_country_name(city_words[0]):
                        return " ".join(city_words)

        return None

    async def get_like(self, user_id: str, poster_id: str) -> dict[str, Any] | None:
        """Check if user has liked a poster."""
        self._ensure_repositories()
        return await self._like_repo.fetch_like(user_id, poster_id)  # type: ignore[union-attr]

    async def create_like(self, user_id: str, poster_id: str) -> dict[str, Any] | None:
        """Create a like for a poster."""
        self._ensure_repositories()
        like = await self._like_repo.create_like(user_id, poster_id)  # type: ignore[union-attr]
        if like:
            logger.info("❤️  User %s... liked poster %s...", user_id[:8], poster_id[:8])
        return like

    async def toggle_like(self, user_id: str, poster_id: str) -> tuple[bool, dict[str, Any] | None]:
        """Atomically toggle like status."""
        self._ensure_repositories()
        liked, record = await self._like_repo.toggle_like(  # type: ignore[union-attr]
            user_id,
            poster_id,
        )
        if liked:
            logger.info("❤️  User %s... liked poster %s...", user_id[:8], poster_id[:8])
        else:
            logger.info("💔 User %s... unliked poster %s...", user_id[:8], poster_id[:8])
        return liked, record

    async def delete_like(self, user_id: str, poster_id: str) -> bool:
        """Delete a like for a poster."""
        self._ensure_repositories()
        deleted = await self._like_repo.delete_like(user_id, poster_id)  # type: ignore[union-attr]
        if deleted:
            logger.info("💔 User %s... unliked poster %s...", user_id[:8], poster_id[:8])
        return deleted

    async def get_user_likes(self, user_id: str) -> list[dict[str, Any]]:
        """Get all posters liked by a user."""
        self._ensure_repositories()
        rows_start = start_timer()
        rows = await self._like_repo.fetch_user_likes(user_id)  # type: ignore[union-attr]
        log_timing(logger=logger, label="db.users.likes.rows", start=rows_start)

        results: list[dict[str, Any]] = []
        for row in rows:
            search_blob = parse_json_field(row.get("search_blob"))
            title = search_blob.get("title") if isinstance(search_blob, dict) else None
            event_datetime = (
                search_blob.get("event_datetime") if isinstance(search_blob, dict) else None
            )
            location = search_blob.get("venue_address") if isinstance(search_blob, dict) else None

            results.append(
                {
                    "poster_id": row["poster_id"],
                    "title": title,
                    "event_datetime": event_datetime,
                    "location": location,
                    "liked_at": row["liked_at"],
                }
            )

        return results

    async def get_poster_like_count(self, poster_id: str) -> int:
        """Get total number of likes for a poster."""
        self._ensure_repositories()
        return await self._like_repo.fetch_like_count(poster_id)  # type: ignore[union-attr]

    async def get_user_profile(self, user_id: str) -> dict[str, Any] | None:
        """Get user profile from database."""
        self._ensure_repositories()
        profile_start = start_timer()
        profile = await self._profile_repo.fetch_profile(user_id)  # type: ignore[union-attr]
        log_timing(logger=logger, label="db.users.profile", start=profile_start)
        return profile

    async def create_or_update_profile(
        self,
        user_id: str,
        email: str,
        display_name: str | None = None,
        avatar_url: str | None = None,
        *,
        clear_avatar: bool = False,
    ) -> dict[str, Any]:
        """
        Create or update user profile (upsert).

        Args:
            user_id: User's unique identifier
            email: User's email address
            display_name: Display name (None keeps existing)
            avatar_url: New avatar URL path (None with clear_avatar=False keeps existing)
            clear_avatar: If True and avatar_url is None, explicitly clears the avatar
        """
        self._ensure_repositories()
        from apps.frontend.repositories.profile_repository import _UNSET

        # Determine what to pass to the repository
        if avatar_url is not None:
            # Setting a new avatar
            avatar_param = avatar_url
        elif clear_avatar:
            # Explicitly clearing the avatar
            avatar_param = None
        else:
            # Keep existing avatar (don't update)
            avatar_param = _UNSET

        return await self._profile_repo.upsert_profile(  # type: ignore[union-attr]
            user_id,
            email,
            display_name,
            avatar_param,
        )

    async def record_consent(self, payload: dict[str, Any]) -> dict[str, Any]:
        """Persist a consent record for audit purposes."""
        self._ensure_repositories()
        record_start = start_timer()
        record = await self._consent_repo.insert_consent_record(  # type: ignore[union-attr]
            payload
        )
        log_timing(logger=logger, label="db.consent.insert", start=record_start)
        return record

    async def fetch_consent_by_token_hash(self, token_hash: str) -> dict[str, Any] | None:
        """Fetch the latest consent record for a token hash."""
        self._ensure_repositories()
        fetch_start = start_timer()
        record = await self._consent_repo.fetch_by_token_hash(  # type: ignore[union-attr]
            token_hash
        )
        log_timing(logger=logger, label="db.consent.fetch", start=fetch_start)
        return record

    async def record_product_telemetry(self, payload: dict[str, Any]) -> None:
        """Persist anonymized product telemetry payload."""
        self._ensure_repositories()
        await self._search_telemetry_repo.insert_telemetry(payload)  # type: ignore[union-attr]

    async def delete_telemetry_by_anon_id(self, anon_id: str) -> None:
        """Delete telemetry rows for a given anonymous id."""
        self._ensure_repositories()
        await self._search_telemetry_repo.delete_by_anon_id(anon_id)  # type: ignore[union-attr]


# Global database instance

db = Database()
