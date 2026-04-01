"""
Database access layer.

@summary: PostgreSQL queries for fetching event data from Cloud SQL.
"""

import logging
from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime, timedelta
from datetime import timezone as datetime_timezone
from typing import Any, TypedDict, cast

import asyncpg

from local_pulse.public_runtime.config import get_settings
from local_pulse.public_runtime.constants import (
    CONFIDENCE_THRESHOLD,
    EVENT_SLUG_LOOKUP_LIMIT,
    MAX_LIKE_STATUS_BATCH,
)
from local_pulse.public_runtime.models import EventDetail, EventSummary, PosterMedia
from local_pulse.public_runtime.repositories.event_query_repository import EventQueryRepository
from local_pulse.public_runtime.repositories.like_repository import LikeRepository
from local_pulse.public_runtime.repositories.poster_media_repository import PosterMediaRepository
from local_pulse.public_runtime.repositories.poster_repository import PosterRepository
from local_pulse.public_runtime.repositories.profile_repository import ProfileRepository
from local_pulse.public_runtime.serializers.event_detail import (
    build_event_detail_from_search_blob,
    build_mock_event_detail,
)
from local_pulse.public_runtime.serializers.event_summary import build_event_summary
from local_pulse.public_runtime.services.poster_urls import build_poster_url
from local_pulse.public_runtime.services.search_dictionary_service import SearchDictionaryService
from local_pulse.public_runtime.services.search_plan_service import SearchPlan, extract_search_plan
from local_pulse.public_runtime.services.slug_service import parse_event_slug
from local_pulse.public_runtime.utils.event_expiration import EXPIRED_EVENT_GRACE_DAYS
from local_pulse.public_runtime.utils.event_slug_matcher import (
    extract_city_from_row,
    row_matches_slug,
)
from local_pulse.public_runtime.utils.json_utils import parse_json_field
from local_pulse.public_runtime.utils.perf_logging import log_timing, log_timing_always, start_timer
from local_pulse.public_runtime.utils.pricing import build_pricing_summary
from local_pulse.public_runtime.utils.search_blob import (
    extract_search_blob_fields,
    parse_event_datetime,
    parse_event_datetimes,
)
from local_pulse.public_runtime.utils.time_window import (
    TimeIntent,
    compute_time_window,
    resolve_timezone_name,
)
from local_pulse.shared.database import (
    AsyncDatabaseFacade,
    DatabasePool,
    PoolConfig,
    ServiceRegistry,
)
from local_pulse.shared.status_constants import DRAFT_STATUS_READY

logger = logging.getLogger(__name__)
settings = get_settings()


def _group_entities_by_poster(
    entity_rows: list[asyncpg.Record],
) -> dict[str, list[asyncpg.Record]]:
    entities_by_poster: dict[str, list[asyncpg.Record]] = {}
    for row in entity_rows:
        pid = str(row["poster_id"])
        entities_by_poster.setdefault(pid, []).append(row)
    return entities_by_poster


def _build_poster_media(row: asyncpg.Record) -> PosterMedia:
    storage_path = row.get("storage_path")
    preview_path = row.get("preview_path")
    return PosterMedia(
        id=str(row.get("id")),
        poster_id=str(row.get("poster_id")),
        media_type=str(row.get("media_type")),
        storage_path=storage_path,
        preview_path=preview_path,
        sort_order=int(row.get("sort_order") or 0),
        is_primary=bool(row.get("is_primary")),
        width=row.get("width"),
        height=row.get("height"),
        duration_seconds=float(row.get("duration_seconds"))
        if row.get("duration_seconds") is not None
        else None,
        media_url=build_poster_url(storage_path) if storage_path else None,
        preview_url=build_poster_url(preview_path) if preview_path else None,
    )


def _group_media_by_poster(
    media_rows: list[asyncpg.Record],
) -> dict[str, list[PosterMedia]]:
    media_by_poster: dict[str, list[PosterMedia]] = {}
    for row in media_rows:
        poster_id = str(row.get("poster_id"))
        media_by_poster.setdefault(poster_id, []).append(_build_poster_media(row))
    return media_by_poster


@dataclass(frozen=True)
class EventQueryFilterSpec:
    city: str | None = None
    event_type: str | None = None
    venue: str | None = None
    genre_tags: list[str] | None = None
    window_start: datetime | None = None
    window_end: datetime | None = None
    weekend_only: bool = False
    weekend_timezone: str | None = None

    def has_structured_filters(self) -> bool:
        has_window = self.window_start is not None and self.window_end is not None
        return bool(
            self.city
            or self.event_type
            or self.venue
            or self.genre_tags
            or has_window
            or self.weekend_only
        )


def _normalize_filter_value(value: str | None) -> str | None:
    if not value:
        return None
    normalized = value.strip().lower()
    return normalized or None


def _normalize_filter_tags(values: str | tuple[str, ...] | None) -> list[str] | None:
    if values is None:
        return None

    source_values = values.split(",") if isinstance(values, str) else list(values)
    normalized = [value.strip().lower() for value in source_values if value and value.strip()]
    return normalized or None


def _derive_time_filters(
    *,
    time_intent: TimeIntent | None,
    timezone: str | None,
) -> tuple[datetime | None, datetime | None, bool, str | None]:
    if time_intent == "upcoming":
        return datetime.now(datetime_timezone.utc), None, False, None
    if time_intent == "weekend":
        return datetime.now(datetime_timezone.utc), None, True, resolve_timezone_name(timezone)
    if time_intent:
        window = compute_time_window(time_intent, timezone_name=timezone)
        return window.start_utc, window.end_utc, False, None
    return None, None, False, None


def _build_event_query_filter_spec(
    *,
    city: str | None = None,
    event_type: str | None = None,
    venue: str | None = None,
    genre: str | tuple[str, ...] | None = None,
    time_intent: TimeIntent | None = None,
    timezone: str | None = None,
    plan: SearchPlan | None = None,
) -> EventQueryFilterSpec:
    normalized_city = _normalize_filter_value(city)
    if normalized_city is None and plan and plan.filters.city:
        normalized_city = _normalize_filter_value(plan.filters.city)

    normalized_venue = _normalize_filter_value(venue)
    if normalized_venue is None and plan and plan.filters.venue:
        normalized_venue = _normalize_filter_value(plan.filters.venue)

    normalized_event_type = _normalize_filter_value(event_type)
    if normalized_event_type is None and plan and plan.filters.event_type:
        normalized_event_type = _normalize_filter_value(plan.filters.event_type)

    genre_tags = _normalize_filter_tags(genre)
    if genre_tags is None and plan and plan.filters.genre_tags:
        genre_tags = _normalize_filter_tags(plan.filters.genre_tags)

    window_start, window_end, weekend_only, weekend_timezone = _derive_time_filters(
        time_intent=time_intent,
        timezone=timezone,
    )
    return EventQueryFilterSpec(
        city=normalized_city,
        event_type=normalized_event_type,
        venue=normalized_venue,
        genre_tags=genre_tags,
        window_start=window_start,
        window_end=window_end,
        weekend_only=weekend_only,
        weekend_timezone=weekend_timezone,
    )


class _FrontendRepositories(TypedDict):
    event_queries: EventQueryRepository
    poster_repo: PosterRepository
    poster_media_repo: PosterMediaRepository
    like_repo: LikeRepository
    profile_repo: ProfileRepository


FRONTEND_REPOSITORY_REGISTRY: ServiceRegistry = {
    "event_queries": EventQueryRepository,
    "poster_repo": PosterRepository,
    "poster_media_repo": PosterMediaRepository,
    "like_repo": LikeRepository,
    "profile_repo": ProfileRepository,
}


class Database(AsyncDatabaseFacade):
    """
    Database connection and query methods.

    @type pool: Optional[asyncpg.Pool]
    @ivar pool: Connection pool to PostgreSQL
    """

    def __init__(self) -> None:
        """Initialize database connection."""
        super().__init__()
        self._visual_test_mode = settings.visual_test_mode
        self._event_queries: EventQueryRepository | None = None
        self._poster_repo: PosterRepository | None = None
        self._poster_media_repo: PosterMediaRepository | None = None
        self._like_repo: LikeRepository | None = None
        self._profile_repo: ProfileRepository | None = None
        self._search_dictionary_service: SearchDictionaryService | None = None

    def _initialize_repositories(self) -> None:
        if self.pool is None:
            return
        repositories = cast(
            _FrontendRepositories,
            self._build_services(FRONTEND_REPOSITORY_REGISTRY),
        )
        self._event_queries = repositories["event_queries"]
        self._poster_repo = repositories["poster_repo"]
        self._poster_media_repo = repositories["poster_media_repo"]
        self._like_repo = repositories["like_repo"]
        self._profile_repo = repositories["profile_repo"]
        self._search_dictionary_service = SearchDictionaryService(self._event_queries)

    def _ensure_repositories(self) -> None:
        if self.pool is None:
            raise RuntimeError("Database pool not initialized. Call connect() first.")
        if (
            self._event_queries is None
            or self._poster_repo is None
            or self._poster_media_repo is None
            or self._like_repo is None
            or self._profile_repo is None
        ):
            self._initialize_repositories()

    def _extract_city_from_row(
        self, row: Mapping[str, Any], search_blob: dict[str, Any] | None
    ) -> str | None:
        return extract_city_from_row(row, search_blob)

    def _row_matches_slug(
        self, row: Mapping[str, Any], city_slug: str, base_event_slug: str
    ) -> bool:
        return row_matches_slug(row, city_slug, base_event_slug)

    async def connect(self) -> None:
        """
        Create connection pool to PostgreSQL.

        In visual test mode, skips database connection and uses mock data.
        """
        if self._visual_test_mode:
            logger.info("🧪 VISUAL_TEST_MODE: Skipping database connection (using mock data)")
            return

        if not settings.database_url:
            raise ValueError("DATABASE_URL not configured")

        try:
            await self._connect_pool(
                config=PoolConfig(
                    database_url=settings.database_url,
                    min_size=2,
                    max_size=10,
                    command_timeout=60,
                    application_name="local_pulse_frontend",
                ),
                pool_factory=DatabasePool,
            )
            logger.info("✅ Connected to PostgreSQL database")
            self._initialize_repositories()
        except Exception as e:
            logger.error(f"❌ Failed to connect to database: {e}")
            raise

    async def disconnect(self) -> None:
        """Close connection pool."""
        await self._disconnect_pool()
        self._event_queries = None
        self._poster_repo = None
        self._poster_media_repo = None
        self._like_repo = None
        self._profile_repo = None
        self._search_dictionary_service = None
        logger.info("Database connection pool closed")

    def _get_mock_events(self) -> list[EventSummary]:
        """Return mock events for visual testing."""
        now = datetime.now(datetime_timezone.utc)
        tomorrow = now + timedelta(days=1)
        next_week = now + timedelta(days=7)
        return [
            EventSummary(
                poster_id="mock-today-001",
                title="Mock Event Happening Today",
                event_datetime=now,
                location="Test Venue, Amsterdam",
                venue_name="Paradiso",
                venue_city="Amsterdam",
                event_type="music",
                poster_url="/api/posters/mock-poster.jpg",
            ),
            EventSummary(
                poster_id="mock-tomorrow-002",
                title="Mock Event Tomorrow",
                event_datetime=tomorrow,
                location="Test Venue, Utrecht",
                venue_name="TivoliVredenburg",
                venue_city="Utrecht",
                event_type="music",
                poster_url="/api/posters/mock-poster.jpg",
            ),
            EventSummary(
                poster_id="mock-next-week-003",
                title="Mock Event Next Week",
                event_datetime=next_week,
                location="Test Venue, Amsterdam",
                venue_name="Melkweg",
                venue_city="Amsterdam",
                event_type="food_and_social_gathering",
                poster_url="/api/posters/mock-poster.jpg",
            ),
        ]

    def get_poster_url(self, file_path: str) -> str:
        """
        Generate URL for poster image.

        Handles storage backends:
        - Allowlisted R2/CDN public URLs - pass through
        - Local filesystem paths - serve via mounted static files
        """
        try:
            return build_poster_url(file_path)
        except Exception as e:
            # Safe fallback: poster URLs should never block rendering the page.
            logger.error(f"Failed to generate URL for {file_path}: {e}")
            return ""

    def _build_event_summary_from_row(
        self,
        row: asyncpg.Record,
        *,
        poster_media: list[PosterMedia] | None = None,
    ) -> EventSummary | None:
        search_blob = parse_json_field(row.get("search_blob"))
        if not isinstance(search_blob, dict):
            return None

        fields = extract_search_blob_fields(search_blob)
        if not fields.get("title"):
            return None

        poster_url = self.get_poster_url(row["file_path"])
        event_datetime = parse_event_datetime(search_blob)
        event_datetimes = parse_event_datetimes(search_blob)
        raw_pricing = search_blob.get("pricing")
        pricing_summary = build_pricing_summary(raw_pricing)

        is_safe = row.get("is_safe", True)
        is_rejected = not is_safe if is_safe is not None else False

        return build_event_summary(
            poster_id=str(row["poster_id"]),
            poster_url=poster_url,
            poster_media=poster_media or [],
            fields=fields,
            event_datetime=event_datetime,
            event_datetimes=event_datetimes,
            location=search_blob.get("venue_address"),
            genres=fields["genre_tags"] or None,
            pricing=pricing_summary,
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

        filters = _build_event_query_filter_spec(
            city=city,
            event_type=event_type,
            venue=venue,
            genre=genre,
        )

        events: list[EventSummary] = []

        rows_start = start_timer()
        rows = await self._event_queries.fetch_event_rows(  # type: ignore[union-attr]
            limit=limit,
            offset=offset,
            city=filters.city,
            event_type=filters.event_type,
            venue=filters.venue,
            genre_tags=filters.genre_tags,
        )
        log_timing(logger=logger, label="db.events.fetch_rows", start=rows_start)

        poster_ids = [str(row["poster_id"]) for row in rows]
        media_rows = await self._poster_media_repo.fetch_for_posters(  # type: ignore[union-attr]
            poster_ids,
            limit_per_poster=settings.max_poster_media_files,
        )
        media_map = _group_media_by_poster(media_rows)
        for row in rows:
            poster_id = str(row["poster_id"])
            event = self._build_event_summary_from_row(
                row,
                poster_media=media_map.get(poster_id, []),
            )
            if event:
                events.append(event)

        log_timing_always(logger=logger, label="db.events.total", start=total_start)
        return events

    async def search_events(
        self,
        query: str,
        limit: int,
        *,
        time_intent: TimeIntent | None = None,
        city: str | None = None,
        timezone: str | None = None,
    ) -> list[EventSummary]:
        """Search events by full-text search on search_blob."""
        if self._visual_test_mode:
            return []

        self._ensure_repositories()
        total_start = start_timer()

        raw_query = query.strip() if query else ""
        if not raw_query and not time_intent and not (city and city.strip()):
            return []

        # Lazy init for tests that bypass _initialize_repositories.
        if self._search_dictionary_service is None:
            event_queries = self._event_queries
            if event_queries is None:
                raise RuntimeError("EventQueryRepository not initialized")
            self._search_dictionary_service = SearchDictionaryService(event_queries)

        plan = None
        if raw_query:
            dictionary = await self._search_dictionary_service.get_dictionary()
            plan = extract_search_plan(raw_query, dictionary) if not dictionary.is_empty() else None

        filters = _build_event_query_filter_spec(
            city=city,
            time_intent=time_intent,
            timezone=timezone,
            plan=plan,
        )

        rows_start = start_timer()
        residual_query = plan.residual_query.strip() if plan else raw_query
        if residual_query:
            rows = await self._event_queries.fetch_search_rows(  # type: ignore[union-attr]
                residual_query,
                limit,
                city=filters.city,
                venue=filters.venue,
                event_type=filters.event_type,
                genre_tags=filters.genre_tags,
                window_start=filters.window_start,
                window_end=filters.window_end,
                weekend_only=filters.weekend_only,
                weekend_timezone=filters.weekend_timezone,
            )
        elif filters.has_structured_filters():
            rows = await self._event_queries.fetch_event_rows(  # type: ignore[union-attr]
                limit=limit,
                offset=0,
                city=filters.city,
                event_type=filters.event_type,
                venue=filters.venue,
                genre_tags=filters.genre_tags,
                window_start=filters.window_start,
                window_end=filters.window_end,
                weekend_only=filters.weekend_only,
                weekend_timezone=filters.weekend_timezone,
            )
        else:
            rows = await self._event_queries.fetch_search_rows(  # type: ignore[union-attr]
                raw_query,
                limit,
                window_start=filters.window_start,
                window_end=filters.window_end,
                weekend_only=filters.weekend_only,
                weekend_timezone=filters.weekend_timezone,
            )

        log_timing(logger=logger, label="db.events.search_rows", start=rows_start)

        poster_ids = [str(row["poster_id"]) for row in rows]
        media_rows = await self._poster_media_repo.fetch_for_posters(  # type: ignore[union-attr]
            poster_ids,
            limit_per_poster=settings.max_poster_media_files,
        )
        media_map = _group_media_by_poster(media_rows)

        events: list[EventSummary] = []
        for row in rows:
            poster_id = str(row["poster_id"])
            event = self._build_event_summary_from_row(
                row,
                poster_media=media_map.get(poster_id, []),
            )
            if event:
                events.append(event)

        logger.info("🔎 Search returned %s events for query '%s'", len(events), raw_query)
        log_timing_always(logger=logger, label="db.events.search.total", start=total_start)
        return events

    async def get_sitemap_events(
        self,
        *,
        limit: int = 50_000,
        offset: int = 0,
    ) -> list[dict[str, Any]]:
        """Fetch sitemap rows with canonical freshness timestamp."""
        if self._visual_test_mode:
            return []

        if self.pool is None:
            raise RuntimeError("Database pool not initialized. Call connect() first.")

        expiration_cutoff = datetime.now(datetime_timezone.utc) - timedelta(
            days=EXPIRED_EVENT_GRACE_DAYS
        )
        query = """
            SELECT
                p.poster_id,
                p.search_blob,
                (
                    SELECT ent.google_places::text
                    FROM entities ent
                    WHERE ent.poster_id = p.poster_id
                        AND ent.entity_type IN ('Venue', 'venue', 'VENUE')
                        AND (ent.confidence IS NULL OR ent.confidence >= $3)
                    ORDER BY ent.confidence DESC NULLS LAST
                    LIMIT 1
                ) AS venue_google_places_text,
                COALESCE(
                    p.updated_at,
                    p.compiled_at,
                    p.enriched_at,
                    p.created_at
                ) AS lastmod
            FROM posters p
            LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
            LEFT JOIN LATERAL (
                SELECT MAX(dt) AS latest_event_datetime
                FROM (
                    SELECT NULLIF(p.search_blob->>'event_datetime', '')::timestamptz AS dt
                    UNION ALL
                    SELECT NULLIF(value, '')::timestamptz
                    FROM jsonb_array_elements_text(
                        CASE
                            WHEN jsonb_typeof(p.search_blob->'event_datetimes') = 'array'
                            THEN p.search_blob->'event_datetimes'
                            ELSE '[]'::jsonb
                        END
                    ) AS value
                ) AS event_dates
            ) AS expiration_dates ON TRUE
            WHERE p.status = 'compiled'
                AND p.search_blob IS NOT NULL
                AND p.search_blob->>'title' IS NOT NULL
                AND p.published = TRUE
                AND (v.is_safe IS NULL OR v.is_safe = true)
                AND (
                    expiration_dates.latest_event_datetime IS NULL
                    OR expiration_dates.latest_event_datetime >= $4::timestamptz
                )
            ORDER BY
                COALESCE(
                    p.updated_at,
                    p.compiled_at,
                    p.enriched_at,
                    p.created_at
                ) DESC NULLS LAST,
                p.poster_id DESC
            LIMIT $1
            OFFSET $2
        """
        async with self.pool.acquire() as conn:
            rows = await conn.fetch(query, limit, offset, CONFIDENCE_THRESHOLD, expiration_cutoff)
        return [dict(row) for row in rows]

    async def get_first_poster_file_path(self) -> str | None:
        """Return the file_path of the first poster shown on the landing page."""
        if self._visual_test_mode or self.pool is None:
            return None
        query = """
            SELECT p.file_path
            FROM posters p
            LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
            WHERE p.status = 'compiled'
                AND p.search_blob IS NOT NULL
                AND (v.is_safe IS NULL OR v.is_safe = true)
                AND p.published = TRUE
                AND p.file_path IS NOT NULL
            ORDER BY p.enriched_at DESC NULLS LAST
            LIMIT 1
        """
        try:
            async with self.pool.acquire() as conn:
                row = await conn.fetchrow(query)
            return row["file_path"] if row else None
        except Exception:
            logger.debug("Failed to fetch first poster file_path", exc_info=True)
            return None

    async def get_event_detail(
        self, poster_id: str, owner_email: str | None = None
    ) -> EventDetail | None:
        """Get complete event details for event page."""
        if self._visual_test_mode:
            logger.info("🧪 VISUAL_TEST_MODE: Returning mock event detail for %s", poster_id)
            return build_mock_event_detail(poster_id)

        self._ensure_repositories()
        total_start = start_timer()
        poster_start = start_timer()
        poster_row = await self._event_queries.fetch_poster_row(poster_id)  # type: ignore[union-attr]
        if not poster_row and owner_email:
            poster_row = await self._event_queries.fetch_owner_poster_row(poster_id, owner_email)  # type: ignore[union-attr]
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
        media_rows = await self._poster_media_repo.fetch_for_poster(  # type: ignore[union-attr]
            poster_id,
            limit=settings.max_poster_media_files,
        )
        poster_media = _group_media_by_poster(media_rows).get(poster_id, [])
        poster_url = self.get_poster_url(poster_row["file_path"])
        event_detail = build_event_detail_from_search_blob(
            poster_row,
            entity_rows,
            poster_url=poster_url,
            poster_media=poster_media,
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
        entities_by_poster = _group_entities_by_poster(entity_rows)
        media_rows = await self._poster_media_repo.fetch_for_posters(  # type: ignore[union-attr]
            found_poster_ids,
            limit_per_poster=settings.max_poster_media_files,
        )
        media_map = _group_media_by_poster(media_rows)

        results: dict[str, EventDetail] = {}
        for poster_row in poster_rows:
            poster_id = str(poster_row["poster_id"])
            entity_list = entities_by_poster.get(poster_id, [])
            poster_media = media_map.get(poster_id, [])
            poster_url = self.get_poster_url(poster_row["file_path"])
            event_detail = build_event_detail_from_search_blob(
                poster_row,
                entity_list,
                poster_url=poster_url,
                poster_media=poster_media,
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
        if owner_email:
            return owner_email.lower().strip() == user_email.lower().strip()
        return await self._verify_draft_ownership(poster_id, user_email)

    async def _verify_draft_ownership(self, poster_id: str, user_email: str) -> bool:
        query = """
            SELECT 1
            FROM poster_drafts
            WHERE user_email = $1
                AND metadata->>'poster_id' = $2
                AND status = $3
            LIMIT 1
        """
        async with self.pool.acquire() as conn:
            row = await conn.fetchrow(query, user_email, poster_id, DRAFT_STATUS_READY)
        return row is not None

    async def get_poster_metadata(self, poster_id: str) -> dict[str, Any] | None:
        """Fetch poster metadata needed for ownership checks and deletion."""
        self._ensure_repositories()
        return await self._poster_repo.fetch_metadata(poster_id)  # type: ignore[union-attr]

    async def delete_poster(self, poster_id: str) -> bool:
        """Delete a poster and related event data."""
        self._ensure_repositories()
        return await self._poster_repo.delete_poster(poster_id)  # type: ignore[union-attr]

    async def get_event_by_slug(
        self,
        city_slug: str | None,
        event_slug: str,
        *,
        owner_email: str | None = None,
    ) -> EventDetail | None:
        """Get event detail by city and event slug.

        When *owner_email* is provided, owner-specific poster states
        (e.g. enriched but not yet compiled) can be resolved.
        """
        self._ensure_repositories()

        base_event_slug, poster_suffix = parse_event_slug(event_slug)
        normalized_city_slug = city_slug.strip().lower() if city_slug else ""

        if poster_suffix:
            row = await self._event_queries.fetch_by_poster_prefix(  # type: ignore[union-attr]
                poster_suffix
            )
            # Poster-id slugs are globally unique; city segment differences are handled
            # by canonical redirect at the route layer after detail resolution.
            if row and row_matches_slug(row, "", base_event_slug):
                return await self.get_event_detail(str(row["poster_id"]), owner_email=owner_email)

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
            if row_matches_slug(row, normalized_city_slug, base_event_slug):
                return await self.get_event_detail(str(row["poster_id"]), owner_email=owner_email)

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

    async def get_like_status_batch(
        self,
        poster_ids: list[str],
        *,
        user_id: str | None,
    ) -> dict[str, dict[str, Any]]:
        """Fetch like status + counts for a batch of posters."""
        if not poster_ids:
            return {}

        self._ensure_repositories()
        unique_ids = list(dict.fromkeys(poster_ids))[:MAX_LIKE_STATUS_BATCH]

        counts = await self._like_repo.fetch_like_counts(unique_ids)  # type: ignore[union-attr]
        liked_ids = (
            await self._like_repo.fetch_user_like_ids(user_id, unique_ids)  # type: ignore[union-attr]
            if user_id
            else set()
        )

        return {
            poster_id: {
                "liked": poster_id in liked_ids,
                "count": counts.get(poster_id, 0),
            }
            for poster_id in unique_ids
        }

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
        onboarding_prompted_at: datetime | None = None,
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
            onboarding_prompted_at: When onboarding modal was first shown (None keeps existing)
            clear_avatar: If True and avatar_url is None, explicitly clears the avatar
        """
        self._ensure_repositories()
        from local_pulse.public_runtime.repositories.profile_repository import _UNSET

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
            onboarding_prompted_at,
        )

    async def update_user_cities(self, user_id: str, cities: list[str]) -> None:
        """Update city preferences in the user_profiles table."""
        self._ensure_repositories()
        await self._profile_repo.update_cities(user_id, cities)  # type: ignore[union-attr]


# Global database instance

db = Database()
