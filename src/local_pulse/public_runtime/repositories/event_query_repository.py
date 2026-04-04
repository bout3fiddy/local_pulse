"""Event query repository for read-only database operations."""

from datetime import datetime

import asyncpg

from local_pulse.public_runtime.constants import (
    CONFIDENCE_THRESHOLD,
    MAX_ENTITIES_PER_EVENT,
    MAX_FILTER_POSTERS,
    TEXT_SEARCH_CONFIG,
    TRGM_SIMILARITY_LIMIT,
    VEC_SIMILARITY_THRESHOLD,
)

EVENT_RESULT_SELECT_COLUMNS = """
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
"""

POSTER_DETAIL_SELECT_TEMPLATE = """
    p.poster_id,
    p.file_path,
    p.status,
    p.poster_text,
    p.overall_theme,
    p.visual_style,
    p.target_audience,
    p.atmosphere,
{atmosphere_tags}    p.audience_tags,
    p.website_url,
    p.website_source,
    p.user_provided_urls,
    p.ticketing_url,
    p.enriched_at,
    p.uploaded_by,
    p.search_blob,
    ev.description AS event_description,
    ev.description_paragraphs,
    ev.genre_tags,
    ev.vibe_tags,
    ev.type_tags,
    ev.lineup_text,
    ev.embed_urls AS event_embed_urls
"""

ENTITY_SELECT_COLUMNS = """
    entity_id,
    name,
    entity_type,
    confidence,
    is_musical,
    description,
    event_role,
    social_media::text AS social_media_text,
    google_places::text AS google_places_text,
    spotify::text AS spotify_text,
    soundcloud::text AS soundcloud_text,
    google_kg::text AS google_kg_text,
    enriched_at,
    urls
"""

SEARCH_RESULT_FINAL_COLUMNS = """
    poster_id,
    file_path,
    overall_theme,
    atmosphere,
    enriched_at,
    search_blob,
    is_safe,
    rejection_reason,
    rejection_details
"""


def _build_event_dates_lateral_sql(
    *,
    window_start_param: int,
    window_end_param: int,
    weekend_only_param: int,
    weekend_timezone_param: int,
) -> str:
    return f"""
LEFT JOIN LATERAL (
    SELECT
        MIN(dt) FILTER (WHERE dt >= DATE_TRUNC('day', NOW() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC') AS next_event_datetime,
        MAX(dt) FILTER (WHERE dt < DATE_TRUNC('day', NOW() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC') AS last_event_datetime,
        BOOL_OR(
            (${window_start_param}::timestamptz IS NULL OR dt >= ${window_start_param}::timestamptz)
            AND (${window_end_param}::timestamptz IS NULL OR dt < ${window_end_param}::timestamptz)
            AND (
                NOT COALESCE(${weekend_only_param}::boolean, FALSE)
                OR EXTRACT(DOW FROM timezone(COALESCE(${weekend_timezone_param}::text, 'UTC'), dt))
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
"""


def _build_event_filters_sql(
    *,
    city_param: int,
    venue_param: int,
    event_type_param: int,
    genre_tags_param: int,
    window_start_param: int,
    require_full_text: bool = False,
) -> str:
    full_text_filter = "AND p.search_blob->>'full_text' IS NOT NULL\n" if require_full_text else ""
    return f"""
AND p.status = 'compiled'
AND p.search_blob IS NOT NULL
{full_text_filter}AND (v.is_safe IS NULL OR v.is_safe = true)
AND p.published = TRUE
AND (${city_param}::text IS NULL OR LOWER(p.search_blob->>'venue_city') = ${city_param})
AND (${venue_param}::text IS NULL OR LOWER(p.search_blob->>'venue_name') = ${venue_param})
AND (${event_type_param}::text IS NULL OR LOWER(p.search_blob->>'event_type') = ${event_type_param})
AND (
    ${genre_tags_param}::text[] IS NULL
    OR EXISTS (
        SELECT 1
        FROM jsonb_array_elements_text(
            CASE
                WHEN jsonb_typeof(p.search_blob->'genre_tags') = 'array'
                THEN p.search_blob->'genre_tags'
                ELSE '[]'::jsonb
            END
        ) AS tag
        WHERE LOWER(tag) = ANY(${genre_tags_param})
    )
)
AND (${window_start_param}::timestamptz IS NULL OR COALESCE(event_dates.in_window, FALSE))
"""


def _build_poster_detail_select_sql(*, include_atmosphere_tags: bool) -> str:
    atmosphere_tags = "    p.atmosphere_tags,\n" if include_atmosphere_tags else ""
    return POSTER_DETAIL_SELECT_TEMPLATE.format(atmosphere_tags=atmosphere_tags)


FETCH_EVENT_ROWS_QUERY = f"""
SELECT
{EVENT_RESULT_SELECT_COLUMNS}
FROM posters p
LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
{
    _build_event_dates_lateral_sql(
        window_start_param=5,
        window_end_param=6,
        weekend_only_param=7,
        weekend_timezone_param=8,
    )
}
WHERE TRUE
{
    _build_event_filters_sql(
        city_param=1,
        venue_param=2,
        event_type_param=3,
        genre_tags_param=4,
        window_start_param=5,
    )
}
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
        query_embedding: list[float] | None = None,
    ) -> list[asyncpg.Record]:
        query = f"""
WITH params AS (
    SELECT
        TRIM($2::text) AS q_raw,
        LOWER(TRIM($2::text)) AS q,
        public.immutable_unaccent(LOWER(TRIM($2::text))) AS q_unaccent,
        LENGTH(TRIM($2::text)) AS q_len,
        websearch_to_tsquery($1::regconfig, public.immutable_unaccent($2)) AS tsq
),
fts AS (
    SELECT
{EVENT_RESULT_SELECT_COLUMNS},
        ts_rank_cd(p.search_tsv_simple_unaccent, params.tsq) AS fts_rank,
        0.0::real AS trgm_rank,
        0.0::real AS vec_score,
        TRUE AS is_fts
    FROM posters p
    CROSS JOIN params
    LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
{
            _build_event_dates_lateral_sql(
                window_start_param=8,
                window_end_param=9,
                weekend_only_param=10,
                weekend_timezone_param=11,
            )
        }
    WHERE TRUE
{
            _build_event_filters_sql(
                city_param=4,
                venue_param=5,
                event_type_param=6,
                genre_tags_param=7,
                window_start_param=8,
                require_full_text=True,
            )
        }
        AND p.search_tsv_simple_unaccent @@ params.tsq
    ORDER BY fts_rank DESC
    LIMIT $3
),
trgm AS (
    SELECT
{EVENT_RESULT_SELECT_COLUMNS},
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
        0.0::real AS vec_score,
        FALSE AS is_fts
    FROM posters p
    CROSS JOIN params
    LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
{
            _build_event_dates_lateral_sql(
                window_start_param=8,
                window_end_param=9,
                weekend_only_param=10,
                weekend_timezone_param=11,
            )
        }
    WHERE TRUE
{
            _build_event_filters_sql(
                city_param=4,
                venue_param=5,
                event_type_param=6,
                genre_tags_param=7,
                window_start_param=8,
            )
        }
        AND params.q_len >= 3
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
vec AS (
    SELECT
{EVENT_RESULT_SELECT_COLUMNS},
        0.0::real AS fts_rank,
        0.0::real AS trgm_rank,
        CASE WHEN p.search_embedding IS NOT NULL AND $12::text IS NOT NULL
            THEN 1.0 - (p.search_embedding <=> $12::vector)
            ELSE 0.0
        END::real AS vec_score,
        FALSE AS is_fts
    FROM posters p
    CROSS JOIN params
    LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
{
            _build_event_dates_lateral_sql(
                window_start_param=8,
                window_end_param=9,
                weekend_only_param=10,
                weekend_timezone_param=11,
            )
        }
    WHERE TRUE
{
            _build_event_filters_sql(
                city_param=4,
                venue_param=5,
                event_type_param=6,
                genre_tags_param=7,
                window_start_param=8,
            )
        }
        AND p.search_embedding IS NOT NULL
        AND $12::text IS NOT NULL
        AND 1.0 - (p.search_embedding <=> $12::vector) >= {VEC_SIMILARITY_THRESHOLD}
    ORDER BY p.search_embedding <=> $12::vector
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
    UNION ALL
    SELECT v.*
    FROM vec v
    WHERE NOT EXISTS (
        SELECT 1 FROM fts f WHERE f.poster_id = v.poster_id
    )
    AND NOT EXISTS (
        SELECT 1 FROM trgm t WHERE t.poster_id = v.poster_id
    )
)
SELECT
{SEARCH_RESULT_FINAL_COLUMNS}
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
    vec_score DESC,
    enriched_at DESC NULLS LAST
LIMIT $3
"""
        # Default pg_trgm similarity threshold is 0.3, which misses some common
        # "missing vowel" typos (e.g., "amstrdm" vs "amsterdam" ~= 0.286).
        #
        # Important: pg_trgm thresholds are session-level, and asyncpg pools reuse
        # connections. Scope the lowered threshold to this query so it doesn't leak
        # across requests sharing the same pooled connection.
        if query_embedding:
            from local_pulse.shared.embedding_service import format_pgvector_literal

            vec_literal = format_pgvector_literal(query_embedding)
        else:
            vec_literal = None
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
                vec_literal,
            )

    async def fetch_poster_row(self, poster_id: str) -> asyncpg.Record | None:
        query = f"""
            SELECT
{_build_poster_detail_select_sql(include_atmosphere_tags=False)}
            FROM posters p
            LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
            LEFT JOIN LATERAL (
                SELECT * FROM events WHERE events.poster_id = p.poster_id LIMIT 1
            ) ev ON TRUE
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
        query = f"""
            SELECT
{_build_poster_detail_select_sql(include_atmosphere_tags=False)}
            FROM posters p
            LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
            LEFT JOIN LATERAL (
                SELECT * FROM events WHERE events.poster_id = p.poster_id LIMIT 1
            ) ev ON TRUE
            WHERE p.poster_id = $1
                AND p.uploaded_by = $2
                AND p.status IN ('enriched', 'compiled')
                AND (v.is_safe IS NULL OR v.is_safe = true)
            LIMIT 1
        """
        async with self._pool.acquire() as conn:
            return await conn.fetchrow(query, poster_id, owner_email)

    async def fetch_entity_rows(self, poster_id: str) -> list[asyncpg.Record]:
        query = f"""
            SELECT
{ENTITY_SELECT_COLUMNS}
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
        query = f"""
            SELECT
{_build_poster_detail_select_sql(include_atmosphere_tags=True)}
            FROM posters p
            LEFT JOIN vision_analysis v ON p.poster_id = v.poster_id
            LEFT JOIN LATERAL (
                SELECT * FROM events WHERE events.poster_id = p.poster_id LIMIT 1
            ) ev ON TRUE
            WHERE p.poster_id = ANY($1)
                AND p.status IN ('enriched', 'compiled')
                AND p.published = TRUE
                AND (v.is_safe IS NULL OR v.is_safe = true)
            LIMIT $2
        """
        async with self._pool.acquire() as conn:
            return await conn.fetch(query, poster_ids, len(poster_ids))

    async def fetch_entity_rows_batch(self, poster_ids: list[str]) -> list[asyncpg.Record]:
        query = f"""
            SELECT
                poster_id,
{ENTITY_SELECT_COLUMNS}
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
