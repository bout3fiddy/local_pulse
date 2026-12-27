/**
 * Event & catalog read SQL (read-only, no search/embeddings).
 */

import { RUN_HORIZON_DAYS, RUN_TIMEZONE } from "@localpulse/api-contracts";
import type { Sql } from "postgres";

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

/**
 * The days a run takes place, from yesterday on. Mirrors `runOccurrences` in
 * `@localpulse/api-contracts`: ranges without `weekdays` yield nothing here.
 */
export const POSTER_RUN_DATETIMES_SQL = `
SELECT (day::date + (run.first_at)::time) AT TIME ZONE '${RUN_TIMEZONE}'
FROM (
    SELECT
        elem -> 'weekdays' AS weekdays,
        elem -> 'except' AS except_days,
        NULLIF(elem ->> 'start', '')::timestamptz AT TIME ZONE '${RUN_TIMEZONE}' AS first_at,
        NULLIF(elem ->> 'stop', '')::timestamptz AT TIME ZONE '${RUN_TIMEZONE}' AS last_at
    FROM jsonb_array_elements(
        CASE
            WHEN jsonb_typeof(p.search_blob->'event_datetime_ranges') = 'array'
            THEN p.search_blob->'event_datetime_ranges'
            ELSE '[]'::jsonb
        END
    ) AS elem
    WHERE jsonb_typeof(elem -> 'weekdays') = 'array'
) AS run
CROSS JOIN LATERAL generate_series(
    GREATEST(run.first_at::date, (NOW() AT TIME ZONE '${RUN_TIMEZONE}')::date - 1)::timestamp,
    LEAST(run.last_at::date, (NOW() AT TIME ZONE '${RUN_TIMEZONE}')::date + ${RUN_HORIZON_DAYS})::timestamp,
    INTERVAL '1 day'
) AS day
WHERE run.weekdays @> to_jsonb(EXTRACT(ISODOW FROM day)::int)
    AND NOT (
        jsonb_typeof(run.except_days) IS NOT DISTINCT FROM 'array'
        AND run.except_days ? to_char(day, 'YYYY-MM-DD')
    )
`;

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
UNION ALL
${POSTER_RUN_DATETIMES_SQL}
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
  windowEndParam: number;
  freeOnlyParam: number;
}): string {
  const {
    cityParam,
    venueParam,
    eventTypeParam,
    tagsParam,
    windowStartParam,
    windowEndParam,
    freeOnlyParam,
  } = args;
  return `
AND p.status = 'compiled'
AND p.search_blob IS NOT NULL
AND p.published = TRUE
AND (
    $${cityParam}::text IS NULL
    OR LOWER(TRIM(p.search_blob->>'venue_city')) = $${cityParam}
    OR TRIM(BOTH '-' FROM REGEXP_REPLACE(LOWER(COALESCE(p.search_blob->>'venue_city', '')), '[^a-z0-9]+', '-', 'g')) = $${cityParam}
)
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
AND (
    ($${windowStartParam}::timestamptz IS NULL AND $${windowEndParam}::timestamptz IS NULL)
    OR COALESCE(event_dates.in_window, FALSE)
)
AND (
    NOT COALESCE($${freeOnlyParam}::boolean, FALSE)
    OR (p.search_blob->'pricing'->>'free')::boolean = TRUE
    OR (
        (p.search_blob->'pricing'->>'amount') ~ '^[0-9]+(\\.[0-9]+)?$'
        AND (p.search_blob->'pricing'->>'amount')::numeric = 0
    )
)
`;
}

export const EVENT_NON_PAST_PREDICATE_SQL = `
    (event_dates.next_event_datetime IS NOT NULL
     OR event_dates.last_event_datetime IS NULL)
`;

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
  windowEndParam: 6,
  freeOnlyParam: 9,
})}
AND ${EVENT_NON_PAST_PREDICATE_SQL}
ORDER BY
    event_dates.next_event_datetime ASC NULLS LAST,
    p.enriched_at DESC NULLS LAST
LIMIT $10
OFFSET $11
`;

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
  windowEndParam: 6,
  freeOnlyParam: 9,
})}
AND ${EVENT_PAST_PREDICATE_SQL}
ORDER BY
    event_dates.last_event_datetime DESC NULLS LAST,
    p.enriched_at DESC NULLS LAST
LIMIT $10
OFFSET $11
`;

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
        AND p.published = TRUE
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
        AND p.published = TRUE
    LIMIT 1
`;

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

/**
 * Single-query city catalog rollup computed in Europe/Amsterdam timezone.
 * Powers `GET /catalog.json`, `GET /:city.{json,ics}`, and MCP `localpulse.cities.list`.
 */
export const FETCH_CATALOG_CITIES_QUERY = `
SELECT
    LOWER(TRIM(p.search_blob->>'venue_city'))                                           AS slug_key,
    MIN(TRIM(p.search_blob->>'venue_city'))                                             AS display_city,
    MODE() WITHIN GROUP (ORDER BY NULLIF(p.search_blob->>'venue_country', ''))          AS country_code,
    COUNT(DISTINCT LOWER(TRIM(NULLIF(p.search_blob->>'venue_name', ''))))::bigint       AS venue_count,
    COUNT(*) FILTER (WHERE COALESCE(event_dates.has_today, FALSE))::bigint              AS today_count,
    COUNT(*) FILTER (WHERE COALESCE(event_dates.has_tomorrow, FALSE))::bigint           AS tomorrow_count,
    COUNT(*) FILTER (WHERE COALESCE(event_dates.has_next_week, FALSE))::bigint          AS next_week_count,
    COUNT(*)::bigint                                                                    AS upcoming_count
FROM posters p
LEFT JOIN LATERAL (
    SELECT
        MIN(dt) FILTER (
            WHERE dt >= DATE_TRUNC('day', NOW() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'
        ) AS next_event_datetime,
        MAX(dt) FILTER (
            WHERE dt <  DATE_TRUNC('day', NOW() AT TIME ZONE 'UTC') AT TIME ZONE 'UTC'
        ) AS last_event_datetime,
        BOOL_OR(
            (dt AT TIME ZONE 'Europe/Amsterdam')::date = (NOW() AT TIME ZONE 'Europe/Amsterdam')::date
        ) AS has_today,
        BOOL_OR(
            (dt AT TIME ZONE 'Europe/Amsterdam')::date = (NOW() AT TIME ZONE 'Europe/Amsterdam')::date + 1
        ) AS has_tomorrow,
        BOOL_OR(
            (dt AT TIME ZONE 'Europe/Amsterdam')::date >= (NOW() AT TIME ZONE 'Europe/Amsterdam')::date
            AND (dt AT TIME ZONE 'Europe/Amsterdam')::date < (NOW() AT TIME ZONE 'Europe/Amsterdam')::date + 7
        ) AS has_next_week
    FROM (${POSTER_EVENT_DATETIMES_UNION_SQL}) AS dates
) AS event_dates ON TRUE
WHERE p.status = 'compiled'
    AND p.published = TRUE
    AND p.search_blob IS NOT NULL
    AND p.search_blob->>'venue_city' IS NOT NULL
    AND LENGTH(TRIM(p.search_blob->>'venue_city')) > 0
    AND ${EVENT_NON_PAST_PREDICATE_SQL}
GROUP BY LOWER(TRIM(p.search_blob->>'venue_city'))
ORDER BY upcoming_count DESC, display_city ASC
`;

/**
 * Fetch ALL upcoming events for a city (no row cap) — powers `GET /:city.json` and `GET /:city.ics`.
 * Matches any of the lowercased city strings belonging to the resolved city slug.
 */
export const FETCH_CITY_FEED_EVENTS_QUERY = `
SELECT
${EVENT_RESULT_SELECT_COLUMNS}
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
    AND LOWER(TRIM(p.search_blob->>'venue_city')) = ANY($1::text[])
    AND ${EVENT_NON_PAST_PREDICATE_SQL}
ORDER BY
    event_dates.next_event_datetime ASC NULLS LAST,
    p.enriched_at DESC NULLS LAST
`;

export { POSTER_MEDIA_SELECT_COLUMNS } from "../../shared/poster-media-columns";

export async function runUnsafe<TRow>(
  sql: Sql,
  text: string,
  params: readonly unknown[],
): Promise<TRow[]> {
  const rows = await sql.unsafe(text, params as unknown as never[]);
  return rows as unknown as TRow[];
}
