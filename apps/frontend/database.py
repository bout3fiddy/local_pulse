"""
Database access layer.

@summary: PostgreSQL queries for fetching event data from Cloud SQL.
"""

import logging
from collections.abc import Mapping
from datetime import datetime
from typing import Any

import asyncpg

from apps.frontend.config import get_settings
from apps.frontend.constants import EVENT_SLUG_LOOKUP_LIMIT, MAX_LIKE_STATUS_BATCH
from apps.frontend.models import (
    ArtistCredit,
    CuratorProfile,
    EventDetail,
    EventSummary,
    PosterMedia,
)
from apps.frontend.repositories.consent_repository import ConsentRepository
from apps.frontend.repositories.event_query_repository import EventQueryRepository
from apps.frontend.repositories.like_repository import LikeRepository
from apps.frontend.repositories.poster_media_repository import PosterMediaRepository
from apps.frontend.repositories.poster_repository import PosterRepository
from apps.frontend.repositories.profile_repository import ProfileRepository
from apps.frontend.repositories.search_telemetry_repository import SearchTelemetryRepository
from apps.frontend.serializers.event_detail import (
    build_event_detail_from_search_blob,
    build_mock_event_detail,
)
from apps.frontend.serializers.event_summary import build_event_summary
from apps.frontend.services.poster_urls import build_poster_url
from apps.frontend.services.slug_service import parse_event_slug
from apps.frontend.utils.event_slug_matcher import extract_city_from_row, row_matches_slug
from apps.frontend.utils.json_utils import parse_json_field
from apps.frontend.utils.perf_logging import log_timing, log_timing_always, start_timer
from apps.frontend.utils.pricing import build_pricing_summary
from apps.frontend.utils.search_blob import (
    extract_search_blob_fields,
    parse_event_datetime,
    parse_event_datetimes,
)
from apps.shared.constants import (
    DRAFT_STATUS_READY,
    MAX_ARTIST_CREDITS_PER_POSTER,
    MAX_CURATORS_PER_POSTER,
)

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


def _group_curators_by_poster(
    curator_rows: list[asyncpg.Record],
) -> dict[str, list[CuratorProfile]]:
    curators_by_poster: dict[str, list[CuratorProfile]] = {}
    for row in curator_rows:
        poster_id = str(row["poster_id"])
        curator_id = row.get("curator_id")
        curators_by_poster.setdefault(poster_id, []).append(
            CuratorProfile(
                curator_id=str(curator_id) if curator_id else None,
                display_name=row.get("display_name"),
                avatar_url=row.get("avatar_url"),
            )
        )
    return curators_by_poster


def _group_artist_credits_by_poster(
    credit_rows: list[asyncpg.Record],
) -> dict[str, list[ArtistCredit]]:
    credits_by_poster: dict[str, list[ArtistCredit]] = {}
    for row in credit_rows:
        poster_id = str(row["poster_id"])
        credits_by_poster.setdefault(poster_id, []).append(
            ArtistCredit(
                name=str(row["artist_name"]),
                slug=str(row["artist_slug"]),
                role=row.get("role"),
            )
        )
    return credits_by_poster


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
        self._poster_media_repo: PosterMediaRepository | None = None
        self._like_repo: LikeRepository | None = None
        self._profile_repo: ProfileRepository | None = None
        self._consent_repo: ConsentRepository | None = None
        self._search_telemetry_repo: SearchTelemetryRepository | None = None

    def _initialize_repositories(self) -> None:
        if self.pool is None:
            return
        self._event_queries = EventQueryRepository(self.pool)
        self._poster_repo = PosterRepository(self.pool)
        self._poster_media_repo = PosterMediaRepository(self.pool)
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
            or self._poster_media_repo is None
            or self._like_repo is None
            or self._profile_repo is None
            or self._consent_repo is None
            or self._search_telemetry_repo is None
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
            self._poster_media_repo = None
            self._like_repo = None
            self._profile_repo = None
            self._consent_repo = None
            self._search_telemetry_repo = None
            logger.info("Database connection pool closed")

    def _get_mock_events(self) -> list[EventSummary]:
        """
        Return mock events for visual testing.

        Returns an empty list to avoid mock data in visual tests.
        """
        return []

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
        raw_pricing = search_blob.get("pricing", search_blob.get("price"))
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

    async def search_events(self, query: str, limit: int) -> list[EventSummary]:
        """Search events by full-text search on search_blob."""
        if self._visual_test_mode:
            return []

        self._ensure_repositories()
        total_start = start_timer()
        rows_start = start_timer()
        rows = await self._event_queries.fetch_search_rows(query, limit)  # type: ignore[union-attr]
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

        logger.info("🔎 Search returned %s events for query '%s'", len(events), query)
        log_timing_always(logger=logger, label="db.events.search.total", start=total_start)
        return events

    async def get_curator_events(
        self,
        curator_id: str,
        *,
        limit: int,
        offset: int,
    ) -> list[EventSummary]:
        if self._visual_test_mode:
            return []

        self._ensure_repositories()
        total_start = start_timer()
        rows = await self._event_queries.fetch_curator_event_rows(  # type: ignore[union-attr]
            curator_id,
            limit=limit,
            offset=offset,
        )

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

        log_timing_always(logger=logger, label="db.events.curator.total", start=total_start)
        return events

    async def get_artist_events(
        self,
        artist_slug: str,
        *,
        limit: int,
        offset: int,
    ) -> list[EventSummary]:
        if self._visual_test_mode:
            return []

        self._ensure_repositories()
        total_start = start_timer()
        rows = await self._event_queries.fetch_artist_event_rows(  # type: ignore[union-attr]
            artist_slug,
            limit=limit,
            offset=offset,
        )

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

        log_timing_always(logger=logger, label="db.events.artist.total", start=total_start)
        return events

    async def get_artist_profile(self, artist_slug: str) -> dict[str, Any] | None:
        """Fetch artist profile data from poster artist credits."""
        if self._visual_test_mode:
            return None

        self._ensure_repositories()
        profile_start = start_timer()
        row = await self._event_queries.fetch_artist_profile(  # type: ignore[union-attr]
            artist_slug
        )
        log_timing(logger=logger, label="db.artists.profile", start=profile_start)
        if not row:
            return None

        return {
            "name": row.get("artist_name"),
            "slug": row.get("artist_slug"),
        }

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
        curator_rows = await self._event_queries.fetch_curators_for_poster(  # type: ignore[union-attr]
            poster_id,
            limit=MAX_CURATORS_PER_POSTER,
        )
        artist_credit_rows = await self._event_queries.fetch_artist_credits_for_poster(  # type: ignore[union-attr]
            poster_id,
            limit=MAX_ARTIST_CREDITS_PER_POSTER,
        )
        media_rows = await self._poster_media_repo.fetch_for_poster(  # type: ignore[union-attr]
            poster_id,
            limit=settings.max_poster_media_files,
        )
        curators = _group_curators_by_poster(curator_rows).get(poster_id, [])
        artist_credits = _group_artist_credits_by_poster(artist_credit_rows).get(poster_id, [])
        poster_media = _group_media_by_poster(media_rows).get(poster_id, [])
        poster_url = self.get_poster_url(poster_row["file_path"])
        event_detail = build_event_detail_from_search_blob(
            poster_row,
            entity_rows,
            poster_url=poster_url,
            curators=curators,
            artist_credits=artist_credits,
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
        curator_rows = await self._event_queries.fetch_curators_for_posters(  # type: ignore[union-attr]
            found_poster_ids,
            limit_per_poster=MAX_CURATORS_PER_POSTER,
        )
        curator_map = _group_curators_by_poster(curator_rows)
        artist_credit_rows = await self._event_queries.fetch_artist_credits_for_posters(  # type: ignore[union-attr]
            found_poster_ids,
            limit_per_poster=MAX_ARTIST_CREDITS_PER_POSTER,
        )
        artist_credit_map = _group_artist_credits_by_poster(artist_credit_rows)
        media_rows = await self._poster_media_repo.fetch_for_posters(  # type: ignore[union-attr]
            found_poster_ids,
            limit_per_poster=settings.max_poster_media_files,
        )
        media_map = _group_media_by_poster(media_rows)

        results: dict[str, EventDetail] = {}
        for poster_row in poster_rows:
            poster_id = str(poster_row["poster_id"])
            entity_list = entities_by_poster.get(poster_id, [])
            curators = curator_map.get(poster_id, [])
            artist_credits = artist_credit_map.get(poster_id, [])
            poster_media = media_map.get(poster_id, [])
            poster_url = self.get_poster_url(poster_row["file_path"])
            event_detail = build_event_detail_from_search_blob(
                poster_row,
                entity_list,
                poster_url=poster_url,
                curators=curators,
                artist_credits=artist_credits,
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

    async def get_event_by_slug(self, city_slug: str, event_slug: str) -> EventDetail | None:
        """Get event detail by city and event slug."""
        self._ensure_repositories()

        base_event_slug, poster_suffix = parse_event_slug(event_slug)
        normalized_city_slug = city_slug.strip().lower() if city_slug else ""

        if poster_suffix:
            row = await self._event_queries.fetch_by_poster_prefix(  # type: ignore[union-attr]
                poster_suffix
            )
            if row and row_matches_slug(row, normalized_city_slug, base_event_slug):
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
            if row_matches_slug(row, normalized_city_slug, base_event_slug):
                return await self.get_event_detail(str(row["poster_id"]))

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
            onboarding_prompted_at,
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
