/**
 * Event query SQL.
 *
 * CTE names, alias names, and column order are kept stable so query plans
 * remain consistent. Refactors are a non-goal.
 *
 * Postgres.js uses `sql.unsafe` for statements built with parameter
 * placeholders. We keep the placeholder set identical to the asyncpg
 * version ($1..$12) and pass bindings in the same order.
 */

import type { Sql } from "postgres";

import { TEXT_SEARCH_CONFIG, TRGM_SIMILARITY_LIMIT } from "./events-constants";

// Column lists shared across `fetch_event_rows`, `fetch_search_rows`,
// poster detail, and batch queries.
export const EVENT_RESULT_SELECT_COLUMNS = `
    p.poster_id,
    p.file_path,
    p.enriched_at,
    p.search_blob,
    TRUE AS is_safe,
    NULL::text AS rejection_reason,
    NULL::text AS rejection_details,
    event_dates.next_event_datetime,
    event_dates.last_event_datetime
`;

export const POSTER_DETAIL_SELECT_TEMPLATE = `
    p.poster_id,
    p.file_path,
    p.status,
    p.user_provided_urls,
    p.ticketing_url,
    p.enriched_at,
    p.uploaded_by,
    p.search_blob,
    ev.description AS event_description,
    ev.description_paragraphs,
    ev.tags,
    ev.lineup_text,
    ev.embed_urls AS event_embed_urls,
    ev.pricing AS event_pricing,
    ev.event_datetime_ranges
`;

// Candidate datetimes a poster exposes — `event_datetime`, the
// `event_datetimes` array, and the `start` field of each
// `event_datetime_ranges` entry. Shared between the list-query lateral
// join and the city-counts aggregate so a schema change to the jsonb
// shape only needs one edit.
const POSTER_EVENT_DATETIMES_UNION_SQL = `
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
UNION ALL
SELECT NULLIF((elem ->> 'start'), '')::timestamptz
FROM jsonb_array_elements(
    CASE
        WHEN jsonb_typeof(p.search_blob->'event_datetime_ranges') = 'array'
        THEN p.search_blob->'event_datetime_ranges'
        ELSE '[]'::jsonb
    END
) AS elem
`;

function buildEventDatesLateralSql(args: {
  windowStartParam: number;
  windowEndParam: number;
  weekendOnlyParam: number;
  weekendTimezoneParam: number;
}): string {
  const { windowStartParam, windowEndParam, weekendOnlyParam, weekendTimezoneParam } = args;
  return `
LEFT JOIN LATERAL (
    SELECT
        MIN(dt) FILTER (WHERE dt >= DATE_TRUNC('day', NOW() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC') AS next_event_datetime,
        MAX(dt) FILTER (WHERE dt < DATE_TRUNC('day', NOW() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC') AS last_event_datetime,
        BOOL_OR(
            ($${windowStartParam}::timestamptz IS NULL OR dt >= $${windowStartParam}::timestamptz)
            AND ($${windowEndParam}::timestamptz IS NULL OR dt < $${windowEndParam}::timestamptz)
            AND (
                NOT COALESCE($${weekendOnlyParam}::boolean, FALSE)
                OR EXTRACT(DOW FROM timezone(COALESCE($${weekendTimezoneParam}::text, 'UTC'), dt))
                    IN (0, 6)
            )
        ) AS in_window
    FROM (${POSTER_EVENT_DATETIMES_UNION_SQL}) AS dates
) AS event_dates ON TRUE
`;
}

function buildEventFiltersSql(args: {
  cityParam: number;
  venueParam: number;
  eventTypeParam: number;
  tagsParam: number;
  windowStartParam: number;
}): string {
  const { cityParam, venueParam, eventTypeParam, tagsParam, windowStartParam } =
    args;
  return `
AND p.status = 'compiled'
AND p.search_blob IS NOT NULL
AND p.published = TRUE
AND ($${cityParam}::text IS NULL OR LOWER(p.search_blob->>'venue_city') = $${cityParam})
AND ($${venueParam}::text IS NULL OR LOWER(p.search_blob->>'venue_name') = $${venueParam})
AND ($${eventTypeParam}::text IS NULL OR LOWER(p.search_blob->>'event_type') = $${eventTypeParam})
AND (
    $${tagsParam}::text[] IS NULL
    OR EXISTS (
        SELECT 1
        FROM jsonb_array_elements_text(
            CASE
                WHEN jsonb_typeof(p.search_blob->'tags') = 'array'
                THEN p.search_blob->'tags'
                ELSE '[]'::jsonb
            END
        ) AS tag
        WHERE LOWER(tag) = ANY($${tagsParam})
    )
)
AND ($${windowStartParam}::timestamptz IS NULL OR COALESCE(event_dates.in_window, FALSE))
`;
}

// Date-tense predicates. Both branches reference the same lateral
// `event_dates` columns so a future change to the datetime-union shape
// touches one place.
//
// "Non-past" keeps posters with at least one upcoming datetime AND
// posters that are genuinely undated (no past, no future) — matching
// the semantics already exposed by the city-counts query and
// frontend `isEventPast` which treats undated as not-past.
export const EVENT_NON_PAST_PREDICATE_SQL = `
    (event_dates.next_event_datetime IS NOT NULL
     OR event_dates.last_event_datetime IS NULL)
`;

// "Past-only" inverts: at least one past datetime AND no future ones.
// Drives /api/events/past.
export const EVENT_PAST_PREDICATE_SQL = `
    (event_dates.next_event_datetime IS NULL
     AND event_dates.last_event_datetime IS NOT NULL)
`;

export const FETCH_EVENT_ROWS_QUERY = `
SELECT
${EVENT_RESULT_SELECT_COLUMNS}
FROM posters p
${buildEventDatesLateralSql({
  windowStartParam: 5,
  windowEndParam: 6,
  weekendOnlyParam: 7,
  weekendTimezoneParam: 8,
})}
WHERE TRUE
${buildEventFiltersSql({
  cityParam: 1,
  venueParam: 2,
  eventTypeParam: 3,
  tagsParam: 4,
  windowStartParam: 5,
})}
AND ${EVENT_NON_PAST_PREDICATE_SQL}
ORDER BY
    event_dates.next_event_datetime ASC NULLS LAST,
    p.enriched_at DESC NULLS LAST
LIMIT $9
OFFSET $10
`;

// Past-events list. Same filters/lateral shape as the upcoming query
// but inverts the date predicate and orders most-recent-past first.
export const FETCH_PAST_EVENT_ROWS_QUERY = `
SELECT
${EVENT_RESULT_SELECT_COLUMNS}
FROM posters p
${buildEventDatesLateralSql({
  windowStartParam: 5,
  windowEndParam: 6,
  weekendOnlyParam: 7,
  weekendTimezoneParam: 8,
})}
WHERE TRUE
${buildEventFiltersSql({
  cityParam: 1,
  venueParam: 2,
  eventTypeParam: 3,
  tagsParam: 4,
  windowStartParam: 5,
})}
AND ${EVENT_PAST_PREDICATE_SQL}
ORDER BY
    event_dates.last_event_datetime DESC NULLS LAST,
    p.enriched_at DESC NULLS LAST
LIMIT $9
OFFSET $10
`;

// RRF hybrid-search SQL.
function buildSearchRowsQuery(): string {
  const lateral = buildEventDatesLateralSql({
    windowStartParam: 8,
    windowEndParam: 9,
    weekendOnlyParam: 10,
    weekendTimezoneParam: 11,
  });
  const filters = buildEventFiltersSql({
    cityParam: 4,
    venueParam: 5,
    eventTypeParam: 6,
    tagsParam: 7,
    windowStartParam: 8,
  });
  return `
WITH params AS (
    SELECT
        TRIM($2::text) AS q_raw,
        LOWER(TRIM($2::text)) AS q,
        public.immutable_unaccent(LOWER(TRIM($2::text))) AS q_unaccent,
        LENGTH(TRIM($2::text)) AS q_len,
        websearch_to_tsquery($1::regconfig, public.immutable_unaccent($2)) AS tsq
),
fts AS (
    SELECT p.poster_id,
        ROW_NUMBER() OVER (
            ORDER BY ts_rank_cd(p.search_tsv_simple_unaccent, params.tsq) DESC
        ) AS pos
    FROM posters p
    CROSS JOIN params
${lateral}
    WHERE TRUE
${filters}
        AND p.search_tsv_simple_unaccent @@ params.tsq
    ORDER BY pos
    LIMIT $3
),
trgm AS (
    SELECT p.poster_id,
        ROW_NUMBER() OVER (
            ORDER BY GREATEST(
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
            ) DESC
        ) AS pos
    FROM posters p
    CROSS JOIN params
${lateral}
    WHERE TRUE
${filters}
        AND params.q_len >= 3
        AND (
            public.immutable_unaccent(COALESCE(LOWER(p.search_blob->>'title'), ''))
                % params.q_unaccent
            OR public.immutable_unaccent(COALESCE(LOWER(p.search_blob->>'venue_city'), ''))
                % params.q_unaccent
            OR public.immutable_unaccent(COALESCE(LOWER(p.search_blob->>'venue_name'), ''))
                % params.q_unaccent
        )
    ORDER BY pos
    LIMIT $3
),
vec_context AS (
    SELECT p.poster_id,
        p.search_embedding <=> $12::vector AS dist
    FROM posters p
    CROSS JOIN params
${lateral}
    WHERE TRUE
${filters}
        AND p.search_embedding IS NOT NULL
        AND $12 IS NOT NULL
        AND 1.0 - (p.search_embedding <=> $12::vector) >= ${VEC_SIMILARITY_THRESHOLD_LITERAL}
    ORDER BY p.search_embedding <=> $12::vector
    LIMIT $3
),
vec_identity AS (
    SELECT p.poster_id,
        p.search_embedding_identity <=> $12::vector AS dist
    FROM posters p
    CROSS JOIN params
${lateral}
    WHERE TRUE
${filters}
        AND p.search_embedding_identity IS NOT NULL
        AND $12 IS NOT NULL
        AND 1.0 - (p.search_embedding_identity <=> $12::vector) >= ${VEC_SIMILARITY_THRESHOLD_LITERAL}
    ORDER BY p.search_embedding_identity <=> $12::vector
    LIMIT $3
),
vec AS (
    SELECT poster_id, ROW_NUMBER() OVER (ORDER BY dist) AS pos
    FROM (
        SELECT DISTINCT ON (poster_id) poster_id, dist
        FROM (
            SELECT poster_id, dist FROM vec_context
            UNION ALL
            SELECT poster_id, dist FROM vec_identity
        ) v_all
        ORDER BY poster_id, dist
    ) v_dedup
),
all_results AS (
    SELECT poster_id, pos AS fts_pos, NULL::bigint AS trgm_pos, NULL::bigint AS vec_pos FROM fts
    UNION ALL
    SELECT poster_id, NULL, pos, NULL FROM trgm
    UNION ALL
    SELECT poster_id, NULL, NULL, pos FROM vec
),
rrf AS (
    SELECT poster_id,
        COALESCE(1.0 / (${RRF_K_LITERAL} + MIN(fts_pos)), 0)
        + COALESCE(1.0 / (${RRF_K_LITERAL} + MIN(trgm_pos)), 0)
        + COALESCE(1.0 / (${RRF_K_LITERAL} + MIN(vec_pos)), 0) AS rrf_score
    FROM all_results
    GROUP BY poster_id
)
SELECT
${EVENT_RESULT_SELECT_COLUMNS}
FROM rrf
JOIN posters p ON p.poster_id = rrf.poster_id
${lateral}
ORDER BY
    rrf.rrf_score DESC,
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
LIMIT $3
`;
}

// Literal constants baked into SQL. Must stay in sync with `events-constants.ts`.
const VEC_SIMILARITY_THRESHOLD_LITERAL = "0.25";
const RRF_K_LITERAL = "60";

export const FETCH_SEARCH_ROWS_QUERY = buildSearchRowsQuery();

// --- Poster detail / batch / slug / entities --------------------------

export const FETCH_POSTER_ROW_QUERY = `
    SELECT
${POSTER_DETAIL_SELECT_TEMPLATE}
    FROM posters p
    LEFT JOIN LATERAL (
        SELECT * FROM events WHERE events.poster_id = p.poster_id LIMIT 1
    ) ev ON TRUE
    WHERE p.poster_id = $1
        AND p.status IN ('enriched', 'compiled')
        AND p.published = TRUE
    LIMIT 1
`;

export const FETCH_OWNER_POSTER_ROW_QUERY = `
    SELECT
${POSTER_DETAIL_SELECT_TEMPLATE}
    FROM posters p
    LEFT JOIN LATERAL (
        SELECT * FROM events WHERE events.poster_id = p.poster_id LIMIT 1
    ) ev ON TRUE
    WHERE p.poster_id = $1
        AND LOWER(TRIM(p.uploaded_by)) = LOWER(TRIM($2))
        AND p.status IN ('enriched', 'compiled')
    LIMIT 1
`;

export const FETCH_POSTER_ROWS_BATCH_QUERY = `
    SELECT
${POSTER_DETAIL_SELECT_TEMPLATE}
    FROM posters p
    LEFT JOIN LATERAL (
        SELECT * FROM events WHERE events.poster_id = p.poster_id LIMIT 1
    ) ev ON TRUE
    WHERE p.poster_id = ANY($1::uuid[])
        AND p.status IN ('enriched', 'compiled')
        AND p.published = TRUE
    LIMIT $2
`;

export const FETCH_SLUG_CANDIDATES_QUERY = `
    SELECT
        p.poster_id,
        p.file_path,
        p.status,
        p.search_blob,
        p.enriched_at
    FROM posters p
    WHERE p.status IN ('enriched', 'compiled')
        AND p.search_blob IS NOT NULL
        AND p.search_blob->>'title' IS NOT NULL
        AND ($1::text IS NULL OR p.search_blob->>'title' ILIKE $1)
        AND ($2::text IS NULL OR p.search_blob->>'venue_city' ILIKE $2)
    ORDER BY
        CASE WHEN p.search_blob->>'event_datetime' IS NOT NULL
             THEN (p.search_blob->>'event_datetime')::timestamptz
             ELSE p.enriched_at
        END DESC
    LIMIT $3
`;

export const FETCH_ENTITIES_FOR_POSTER_QUERY = `
    SELECT entity_id, name, entity_type, description, event_role,
           links, sort_order
    FROM entities
    WHERE poster_id = $1
    ORDER BY sort_order ASC, entity_id ASC
`;

export const FETCH_ENTITIES_FOR_POSTERS_QUERY = `
    SELECT poster_id, entity_id, name, entity_type, description, event_role,
           links, sort_order
    FROM entities
    WHERE poster_id = ANY($1::uuid[])
    ORDER BY sort_order ASC, entity_id ASC
`;

export const FETCH_BY_POSTER_PREFIX_QUERY = `
    SELECT
        p.poster_id,
        p.file_path,
        p.status,
        p.search_blob,
        p.enriched_at
    FROM posters p
    WHERE p.poster_id::text LIKE $1 || '%'
        AND p.status IN ('enriched', 'compiled')
    LIMIT 1
`;

// Per-city non-past-event totals. Groups on a lowercased+trimmed slug
// key so case/whitespace drift in `search_blob.venue_city` collapses
// into a single bucket; the display label picks the first non-empty
// form we see for that slug.
//
// Per-city upcoming totals. The date predicate is the same constant
// the events list query uses (`EVENT_NON_PAST_PREDICATE_SQL`) so chip
// counts and grid contents can never disagree about what counts as a
// current event.
export const FETCH_CITY_COUNTS_QUERY = `
SELECT
    LOWER(TRIM(p.search_blob->>'venue_city')) AS slug_key,
    MIN(TRIM(p.search_blob->>'venue_city'))   AS display_city,
    COUNT(*)::bigint                          AS count
FROM posters p
LEFT JOIN LATERAL (
    SELECT
        MIN(dt) FILTER (
            WHERE dt >= DATE_TRUNC('day', NOW() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'
        ) AS next_event_datetime,
        MAX(dt) FILTER (
            WHERE dt <  DATE_TRUNC('day', NOW() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'
        ) AS last_event_datetime
    FROM (${POSTER_EVENT_DATETIMES_UNION_SQL}) AS dates
) AS event_dates ON TRUE
WHERE p.status = 'compiled'
    AND p.published = TRUE
    AND p.search_blob IS NOT NULL
    AND p.search_blob->>'venue_city' IS NOT NULL
    AND LENGTH(TRIM(p.search_blob->>'venue_city')) > 0
    AND ${EVENT_NON_PAST_PREDICATE_SQL}
GROUP BY LOWER(TRIM(p.search_blob->>'venue_city'))
ORDER BY count DESC, display_city ASC
`;

// Poster-media rows — re-export the shared SELECT column list rather than
// duplicating the string.
export { POSTER_MEDIA_SELECT_COLUMNS } from "../../shared/poster-media-columns";

// --- Execution helpers ------------------------------------------------
//
// `postgres.js` exposes `sql.unsafe(text, params)` for dynamic SQL built
// with numeric placeholders. We wrap it so the repository layer stays a
// simple row-returning adapter and does not have to know about the
// driver's tagged-template convention.

export async function runUnsafe<TRow>(
  sql: Sql,
  text: string,
  params: readonly unknown[],
): Promise<TRow[]> {
  // postgres.js tolerates mixed-type params; cast the return through TRow.
  // The `ParameterOrJSON` export is not public, so we cast params through
  // `any[]` at this single boundary.
  const rows = await sql.unsafe(text, params as unknown as never[]);
  return rows as unknown as TRow[];
}

export { TEXT_SEARCH_CONFIG, TRGM_SIMILARITY_LIMIT };
