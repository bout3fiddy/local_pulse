"""Event query repository for read-only database operations."""

from __future__ import annotations

from datetime import datetime

import asyncpg

from apps.frontend.constants import (
    CONFIDENCE_THRESHOLD,
    MAX_ENTITIES_PER_EVENT,
    MAX_FILTER_POSTERS,
    TEXT_SEARCH_CONFIG,
    TRGM_SIMILARITY_LIMIT,
)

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
            MAX(dt) FILTER (WHERE dt < NOW()) AS last_event_datetime,
            BOOL_OR(
                ($5::timestamptz IS NULL OR dt >= $5::timestamptz)
                AND ($6::timestamptz IS NULL OR dt < $6::timestamptz)
                AND (
                    NOT COALESCE($7::boolean, FALSE)
                    OR EXTRACT(DOW FROM timezone(COALESCE($8::text, 'UTC'), dt)) IN (0, 6)
                )
            ) AS in_window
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
        AND ($5::timestamptz IS NULL OR COALESCE(event_dates.in_window, FALSE))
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
    LIMIT $9
    OFFSET $10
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
        window_start: datetime | None = None,
        window_end: datetime | None = None,
        weekend_only: bool = False,
        weekend_timezone: str | None = None,
    ) -> list[asyncpg.Record]:
        async with self._pool.acquire() as conn:
            return await conn.fetch(
                FETCH_EVENT_ROWS_QUERY,
                city,
                venue,
                event_type,
                genre_tags,
                window_start,
                window_end,
                weekend_only,
                weekend_timezone,
                limit,
                offset,
            )

    async def fetch_search_rows(
        self,
        query_text: str,
        limit: int,
        *,
        city: str | None = None,
        venue: str | None = None,
        event_type: str | None = None,
        genre_tags: list[str] | None = None,
        window_start: datetime | None = None,
        window_end: datetime | None = None,
        weekend_only: bool = False,
        weekend_timezone: str | None = None,
    ) -> list[asyncpg.Record]:
        query = """
            WITH params AS (
                SELECT
                    TRIM($2::text) AS q_raw,
                    LOWER(TRIM($2::text)) AS q,
                    public.immutable_unaccent(LOWER(TRIM($2::text))) AS q_unaccent,
                    LENGTH(TRIM($2::text)) AS q_len,
                    array_length(regexp_split_to_array(TRIM($2::text), E'\\\\s+'), 1) AS q_words,
                    websearch_to_tsquery($1::regconfig, public.immutable_unaccent($2)) AS tsq
            ),
            fts AS (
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
                    event_dates.last_event_datetime,
                    ts_rank_cd(p.search_tsv_simple_unaccent, params.tsq) AS fts_rank,
                    0.0::real AS trgm_rank,
                    TRUE AS is_fts
                FROM posters p
                CROSS JOIN params
                LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                LEFT JOIN LATERAL (
                    SELECT
                        MIN(dt) FILTER (WHERE dt >= NOW()) AS next_event_datetime,
                        MAX(dt) FILTER (WHERE dt < NOW()) AS last_event_datetime,
                        BOOL_OR(
                            ($8::timestamptz IS NULL OR dt >= $8::timestamptz)
                            AND ($9::timestamptz IS NULL OR dt < $9::timestamptz)
                            AND (
                                NOT COALESCE($10::boolean, FALSE)
                                OR EXTRACT(DOW FROM timezone(COALESCE($11::text, 'UTC'), dt))
                                    IN (0, 6)
                            )
                        ) AS in_window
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
                    AND p.search_blob->>'full_text' IS NOT NULL
                    AND (v.is_safe IS NULL OR v.is_safe = true)
                    AND p.published = TRUE
                    AND ($4::text IS NULL OR LOWER(p.search_blob->>'venue_city') = $4)
                    AND ($5::text IS NULL OR LOWER(p.search_blob->>'venue_name') = $5)
                    AND ($6::text IS NULL OR LOWER(p.search_blob->>'event_type') = $6)
                    AND (
                        $7::text[] IS NULL
                        OR EXISTS (
                            SELECT 1
                            FROM jsonb_array_elements_text(
                                CASE
                                    WHEN jsonb_typeof(p.search_blob->'genre_tags') = 'array'
                                    THEN p.search_blob->'genre_tags'
                                    ELSE '[]'::jsonb
                                END
                            ) AS tag
                            WHERE LOWER(tag) = ANY($7)
                        )
                    )
                    AND ($8::timestamptz IS NULL OR COALESCE(event_dates.in_window, FALSE))
                    AND p.search_tsv_simple_unaccent @@ params.tsq
                ORDER BY fts_rank DESC
                LIMIT $3
            ),
            trgm AS (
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
                    event_dates.last_event_datetime,
                    0.0::real AS fts_rank,
                    GREATEST(
                        similarity(
                            public.immutable_unaccent(COALESCE(LOWER(p.search_blob->>'title'), '')),
                            params.q_unaccent
                        ),
                        similarity(
                            public.immutable_unaccent(COALESCE(LOWER(p.search_blob->>'venue_city'), '')),
                            params.q_unaccent
                        ),
                        similarity(
                            public.immutable_unaccent(COALESCE(LOWER(p.search_blob->>'venue_name'), '')),
                            params.q_unaccent
                        )
                    ) AS trgm_rank,
                    FALSE AS is_fts
                FROM posters p
                CROSS JOIN params
                LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
                LEFT JOIN LATERAL (
                    SELECT
                        MIN(dt) FILTER (WHERE dt >= NOW()) AS next_event_datetime,
                        MAX(dt) FILTER (WHERE dt < NOW()) AS last_event_datetime,
                        BOOL_OR(
                            ($8::timestamptz IS NULL OR dt >= $8::timestamptz)
                            AND ($9::timestamptz IS NULL OR dt < $9::timestamptz)
                            AND (
                                NOT COALESCE($10::boolean, FALSE)
                                OR EXTRACT(DOW FROM timezone(COALESCE($11::text, 'UTC'), dt))
                                    IN (0, 6)
                            )
                        ) AS in_window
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
                    AND ($4::text IS NULL OR LOWER(p.search_blob->>'venue_city') = $4)
                    AND ($5::text IS NULL OR LOWER(p.search_blob->>'venue_name') = $5)
                    AND ($6::text IS NULL OR LOWER(p.search_blob->>'event_type') = $6)
                    AND (
                        $7::text[] IS NULL
                        OR EXISTS (
                            SELECT 1
                            FROM jsonb_array_elements_text(
                                CASE
                                    WHEN jsonb_typeof(p.search_blob->'genre_tags') = 'array'
                                    THEN p.search_blob->'genre_tags'
                                    ELSE '[]'::jsonb
                                END
                            ) AS tag
                            WHERE LOWER(tag) = ANY($7)
                        )
                    )
                    AND ($8::timestamptz IS NULL OR COALESCE(event_dates.in_window, FALSE))
                    AND params.q_len >= 3
                    AND params.q_words = 1
                    AND (
                        public.immutable_unaccent(COALESCE(LOWER(p.search_blob->>'title'), ''))
                            % params.q_unaccent
                        OR public.immutable_unaccent(COALESCE(LOWER(p.search_blob->>'venue_city'), ''))
                            % params.q_unaccent
                        OR public.immutable_unaccent(COALESCE(LOWER(p.search_blob->>'venue_name'), ''))
                            % params.q_unaccent
                    )
                ORDER BY trgm_rank DESC
                LIMIT $3
            ),
            merged AS (
                SELECT * FROM fts
                UNION ALL
                SELECT t.*
                FROM trgm t
                WHERE NOT EXISTS (
                    SELECT 1 FROM fts f WHERE f.poster_id = t.poster_id
                )
            )
            SELECT
                poster_id,
                file_path,
                overall_theme,
                atmosphere,
                enriched_at,
                search_blob,
                is_safe,
                rejection_reason,
                rejection_details
            FROM merged
            ORDER BY
                is_fts DESC,
                CASE
                    WHEN next_event_datetime IS NULL
                        AND last_event_datetime IS NULL THEN 0
                    WHEN next_event_datetime IS NOT NULL THEN 0
                    ELSE 1
                END,
                CASE
                    WHEN next_event_datetime IS NOT NULL
                        THEN next_event_datetime
                END ASC NULLS LAST,
                CASE
                    WHEN next_event_datetime IS NULL
                        THEN last_event_datetime
                END DESC NULLS LAST,
                fts_rank DESC,
                trgm_rank DESC,
                enriched_at DESC NULLS LAST
            LIMIT $3
        """
        # Default pg_trgm similarity threshold is 0.3, which misses some common
        # "missing vowel" typos (e.g., "amstrdm" vs "amsterdam" ~= 0.286).
        #
        # Important: pg_trgm thresholds are session-level, and asyncpg pools reuse
        # connections. Scope the lowered threshold to this query so it doesn't leak
        # across requests sharing the same pooled connection.
        async with self._pool.acquire() as conn, conn.transaction():
            await conn.execute(
                "SELECT set_config('pg_trgm.similarity_threshold', $1, TRUE)",
                str(TRGM_SIMILARITY_LIMIT),
            )
            return await conn.fetch(
                query,
                TEXT_SEARCH_CONFIG,
                query_text,
                limit,
                city,
                venue,
                event_type,
                genre_tags,
                window_start,
                window_end,
                weekend_only,
                weekend_timezone,
            )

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
