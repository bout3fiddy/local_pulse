"""Event query repository for read-only database operations."""

from __future__ import annotations

import asyncpg

from apps.frontend.constants import (
    CONFIDENCE_THRESHOLD,
    MAX_ENTITIES_PER_EVENT,
    MAX_FILTER_POSTERS,
    TEXT_SEARCH_CONFIG,
)
from apps.shared.constants import MAX_ARTIST_CREDITS_PER_POSTER, MAX_CURATORS_PER_POSTER

FETCH_EVENT_ROWS_QUERY = """
    SELECT
        p.poster_id,
        p.file_path,
        p.overall_theme,
        p.atmosphere,
        p.enriched_at,
        p.search_blob,
        v.is_safe,
        v.rejection_reason,
        v.rejection_details,
        event_dates.next_event_datetime,
        event_dates.last_event_datetime
    FROM posters p
    LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
    LEFT JOIN LATERAL (
        SELECT
            MIN(dt) FILTER (WHERE dt >= NOW()) AS next_event_datetime,
            MAX(dt) FILTER (WHERE dt < NOW()) AS last_event_datetime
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
        ) AS dates
    ) AS event_dates ON TRUE
    WHERE p.status = 'compiled'
        AND p.search_blob IS NOT NULL
        AND (v.is_safe IS NULL OR v.is_safe = true)
        AND p.published = TRUE
        AND ($1::text IS NULL OR LOWER(p.search_blob->>'venue_city') = $1)
        AND ($2::text IS NULL OR LOWER(p.search_blob->>'venue_name') = $2)
        AND ($3::text IS NULL OR LOWER(p.search_blob->>'event_type') = $3)
        AND (
            $4::text[] IS NULL
            OR EXISTS (
                SELECT 1
                FROM jsonb_array_elements_text(p.search_blob->'genre_tags') AS tag
                WHERE LOWER(tag) = ANY($4)
            )
        )
    ORDER BY
        CASE
            WHEN event_dates.next_event_datetime IS NULL
                AND event_dates.last_event_datetime IS NULL THEN 0
            WHEN event_dates.next_event_datetime IS NOT NULL THEN 0
            ELSE 1
        END,
        CASE
            WHEN event_dates.next_event_datetime IS NOT NULL
                THEN event_dates.next_event_datetime
        END ASC NULLS LAST,
        CASE
            WHEN event_dates.next_event_datetime IS NULL
                THEN event_dates.last_event_datetime
        END DESC NULLS LAST,
        p.enriched_at DESC NULLS LAST
    LIMIT $5
    OFFSET $6
"""


class EventQueryRepository:
    """Read-only repository for event data queries."""

    def __init__(self, pool: asyncpg.Pool) -> None:
        self._pool = pool

    async def fetch_filter_rows(self) -> list[asyncpg.Record]:
        query = """
            SELECT
                p.poster_id,
                p.search_blob
            FROM posters p
            LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
            WHERE p.status = 'compiled'
                AND p.search_blob IS NOT NULL
                AND (v.is_safe IS NULL OR v.is_safe = true)
                AND p.published = TRUE
            ORDER BY p.enriched_at DESC NULLS LAST
            LIMIT $1
        """
        async with self._pool.acquire() as conn:
            return await conn.fetch(query, MAX_FILTER_POSTERS)

    async def fetch_event_rows(
        self,
        *,
        limit: int,
        offset: int,
        city: str | None,
        event_type: str | None,
        venue: str | None,
        genre_tags: list[str] | None,
    ) -> list[asyncpg.Record]:
        async with self._pool.acquire() as conn:
            return await conn.fetch(
                FETCH_EVENT_ROWS_QUERY,
                city,
                venue,
                event_type,
                genre_tags,
                limit,
                offset,
            )

    async def fetch_search_rows(self, query_text: str, limit: int) -> list[asyncpg.Record]:
        query = """
            SELECT
                p.poster_id,
                p.file_path,
                p.overall_theme,
                p.atmosphere,
                p.enriched_at,
                p.search_blob,
                v.is_safe,
                v.rejection_reason,
                v.rejection_details,
                ts_rank_cd(
                    p.search_tsv,
                    websearch_to_tsquery($1::regconfig, $2)
                ) AS rank
            FROM posters p
            LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
            WHERE p.status = 'compiled'
                AND p.search_blob IS NOT NULL
                AND p.search_blob->>'full_text' IS NOT NULL
                AND (v.is_safe IS NULL OR v.is_safe = true)
                AND p.published = TRUE
                AND p.search_tsv @@ websearch_to_tsquery($1::regconfig, $2)
            ORDER BY rank DESC, p.enriched_at DESC NULLS LAST
            LIMIT $3
        """
        async with self._pool.acquire() as conn:
            return await conn.fetch(query, TEXT_SEARCH_CONFIG, query_text, limit)

    async def fetch_poster_row(self, poster_id: str) -> asyncpg.Record | None:
        query = """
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
                AND p.published = TRUE
                AND (v.is_safe IS NULL OR v.is_safe = true)
            LIMIT 1
        """
        async with self._pool.acquire() as conn:
            return await conn.fetchrow(query, poster_id)

    async def fetch_owner_poster_row(
        self, poster_id: str, owner_email: str
    ) -> asyncpg.Record | None:
        """
        Fetch poster detail for the owner, including unpublished records.
        """
        query = """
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
                AND p.uploaded_by = $2
                AND p.status IN ('enriched', 'compiled')
                AND (v.is_safe IS NULL OR v.is_safe = true)
            LIMIT 1
        """
        async with self._pool.acquire() as conn:
            return await conn.fetchrow(query, poster_id, owner_email)

    async def fetch_curators_for_poster(
        self,
        poster_id: str,
        *,
        limit: int = MAX_CURATORS_PER_POSTER,
    ) -> list[asyncpg.Record]:
        query = """
            SELECT
                pc.poster_id,
                pc.curator_email,
                up.id AS curator_id,
                up.display_name,
                up.avatar_url,
                pc.created_at
            FROM poster_curators pc
            LEFT JOIN user_profiles up ON up.email = pc.curator_email
            WHERE pc.poster_id = $1
            ORDER BY pc.created_at ASC
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            return await conn.fetch(query, poster_id, limit)

    async def fetch_curators_for_posters(
        self,
        poster_ids: list[str],
        *,
        limit_per_poster: int = MAX_CURATORS_PER_POSTER,
    ) -> list[asyncpg.Record]:
        if not poster_ids:
            return []

        max_rows = limit_per_poster * len(poster_ids)
        query = """
            SELECT
                poster_id,
                curator_email,
                curator_id,
                display_name,
                avatar_url,
                created_at
            FROM (
                SELECT
                    pc.poster_id,
                    pc.curator_email,
                    up.id AS curator_id,
                    up.display_name,
                    up.avatar_url,
                    pc.created_at,
                    ROW_NUMBER() OVER (PARTITION BY pc.poster_id ORDER BY pc.created_at ASC) AS row_num
                FROM poster_curators pc
                LEFT JOIN user_profiles up ON up.email = pc.curator_email
                WHERE pc.poster_id = ANY($1::uuid[])
            ) ranked
            WHERE row_num <= $2
            ORDER BY poster_id, row_num
            LIMIT $3
        """
        async with self._pool.acquire() as conn:
            return await conn.fetch(query, poster_ids, limit_per_poster, max_rows)

    async def fetch_artist_credits_for_poster(
        self,
        poster_id: str,
        *,
        limit: int = MAX_ARTIST_CREDITS_PER_POSTER,
    ) -> list[asyncpg.Record]:
        query = """
            SELECT
                poster_id,
                artist_name,
                artist_slug,
                role,
                created_at
            FROM poster_artist_credits
            WHERE poster_id = $1
            ORDER BY created_at ASC
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            return await conn.fetch(query, poster_id, limit)

    async def fetch_artist_credits_for_posters(
        self,
        poster_ids: list[str],
        *,
        limit_per_poster: int = MAX_ARTIST_CREDITS_PER_POSTER,
    ) -> list[asyncpg.Record]:
        if not poster_ids:
            return []

        max_rows = limit_per_poster * len(poster_ids)
        query = """
            SELECT
                poster_id,
                artist_name,
                artist_slug,
                role,
                created_at
            FROM (
                SELECT
                    pac.poster_id,
                    pac.artist_name,
                    pac.artist_slug,
                    pac.role,
                    pac.created_at,
                    ROW_NUMBER() OVER (PARTITION BY pac.poster_id ORDER BY pac.created_at ASC) AS row_num
                FROM poster_artist_credits pac
                WHERE pac.poster_id = ANY($1::uuid[])
            ) ranked
            WHERE row_num <= $2
            ORDER BY poster_id, row_num
            LIMIT $3
        """
        async with self._pool.acquire() as conn:
            return await conn.fetch(query, poster_ids, limit_per_poster, max_rows)

    async def fetch_curator_event_rows(
        self,
        curator_id: str,
        *,
        limit: int,
        offset: int,
    ) -> list[asyncpg.Record]:
        query = """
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
            JOIN poster_curators pc ON pc.poster_id = p.poster_id
            JOIN user_profiles up ON up.email = pc.curator_email
            LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
            WHERE up.id = $1
                AND p.status = 'compiled'
                AND p.search_blob IS NOT NULL
                AND (v.is_safe IS NULL OR v.is_safe = true)
                AND p.published = TRUE
            ORDER BY p.enriched_at DESC NULLS LAST
            LIMIT $2
            OFFSET $3
        """
        async with self._pool.acquire() as conn:
            return await conn.fetch(query, curator_id, limit, offset)

    async def fetch_artist_event_rows(
        self,
        artist_slug: str,
        *,
        limit: int,
        offset: int,
    ) -> list[asyncpg.Record]:
        query = """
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
            JOIN poster_artist_credits pac ON pac.poster_id = p.poster_id
            LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
            WHERE pac.artist_slug = $1
                AND p.status = 'compiled'
                AND p.search_blob IS NOT NULL
                AND (v.is_safe IS NULL OR v.is_safe = true)
                AND p.published = TRUE
            ORDER BY p.enriched_at DESC NULLS LAST
            LIMIT $2
            OFFSET $3
        """
        async with self._pool.acquire() as conn:
            return await conn.fetch(query, artist_slug, limit, offset)

    async def fetch_artist_profile(self, artist_slug: str) -> asyncpg.Record | None:
        query = """
            SELECT artist_name, artist_slug
            FROM poster_artist_credits
            WHERE artist_slug = $1
            ORDER BY created_at ASC
            LIMIT 1
        """
        async with self._pool.acquire() as conn:
            return await conn.fetchrow(query, artist_slug)

    async def fetch_entity_rows(self, poster_id: str) -> list[asyncpg.Record]:
        query = """
            SELECT
                entity_id, name, entity_type, confidence,
                is_musical, description, event_role, search_query,
                social_media::text as social_media_text,
                google_places::text as google_places_text,
                spotify::text as spotify_text,
                soundcloud::text as soundcloud_text,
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
            LIMIT $3
        """
        async with self._pool.acquire() as conn:
            return await conn.fetch(query, poster_id, CONFIDENCE_THRESHOLD, MAX_ENTITIES_PER_EVENT)

    async def fetch_poster_rows_batch(self, poster_ids: list[str]) -> list[asyncpg.Record]:
        query = """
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
                AND p.published = TRUE
                AND (v.is_safe IS NULL OR v.is_safe = true)
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            return await conn.fetch(query, poster_ids, len(poster_ids))

    async def fetch_entity_rows_batch(self, poster_ids: list[str]) -> list[asyncpg.Record]:
        query = """
            SELECT
                poster_id,
                entity_id, name, entity_type, confidence,
                is_musical, description, event_role, search_query,
                social_media::text as social_media_text,
                google_places::text as google_places_text,
                spotify::text as spotify_text,
                soundcloud::text as soundcloud_text,
                google_kg::text as google_kg_text,
                enriched_at
            FROM entities
            WHERE poster_id = ANY($1)
                AND (confidence IS NULL OR confidence >= $2)
            ORDER BY poster_id, confidence DESC NULLS LAST
            LIMIT $3
        """
        limit = max(len(poster_ids) * MAX_ENTITIES_PER_EVENT, MAX_ENTITIES_PER_EVENT)
        async with self._pool.acquire() as conn:
            return await conn.fetch(query, poster_ids, CONFIDENCE_THRESHOLD, limit)

    async def fetch_slug_candidates(
        self,
        *,
        title_hint: str | None,
        city_hint: str | None,
        limit: int,
    ) -> list[asyncpg.Record]:
        query = """
            SELECT
                p.poster_id,
                p.file_path,
                p.status,
                p.search_blob,
                p.enriched_at,
                (
                    SELECT ent.google_places::text
                    FROM entities ent
                    WHERE ent.poster_id = p.poster_id
                        AND ent.entity_type IN ('Venue', 'venue', 'VENUE')
                        AND (ent.confidence IS NULL OR ent.confidence >= $3)
                    ORDER BY ent.confidence DESC NULLS LAST
                    LIMIT 1
                ) AS venue_google_places_text
            FROM posters p
            LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
            WHERE p.status IN ('enriched', 'compiled')
                AND p.search_blob IS NOT NULL
                AND p.search_blob->>'title' IS NOT NULL
                AND (v.is_safe IS NULL OR v.is_safe = true)
                AND ($1::text IS NULL OR p.search_blob->>'title' ILIKE $1)
                AND ($2::text IS NULL OR p.search_blob->>'venue_city' ILIKE $2)
            ORDER BY
                CASE WHEN p.search_blob->>'event_datetime' IS NOT NULL
                     THEN (p.search_blob->>'event_datetime')::timestamptz
                     ELSE p.enriched_at
                END DESC
            LIMIT $4
        """

        async with self._pool.acquire() as conn:
            return await conn.fetch(query, title_hint, city_hint, CONFIDENCE_THRESHOLD, limit)

    async def fetch_by_poster_prefix(self, poster_prefix: str) -> asyncpg.Record | None:
        query = """
            SELECT
                p.poster_id,
                p.file_path,
                p.status,
                p.search_blob,
                p.enriched_at,
                (
                    SELECT ent.google_places::text
                    FROM entities ent
                    WHERE ent.poster_id = p.poster_id
                        AND ent.entity_type IN ('Venue', 'venue', 'VENUE')
                        AND (ent.confidence IS NULL OR ent.confidence >= $2)
                    ORDER BY ent.confidence DESC NULLS LAST
                    LIMIT 1
                ) AS venue_google_places_text
            FROM posters p
            LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
            WHERE p.poster_id::text LIKE $1 || '%'
                AND p.status IN ('enriched', 'compiled')
                AND (v.is_safe IS NULL OR v.is_safe = true)
            LIMIT 1
        """
        async with self._pool.acquire() as conn:
            return await conn.fetchrow(query, poster_prefix, CONFIDENCE_THRESHOLD)
