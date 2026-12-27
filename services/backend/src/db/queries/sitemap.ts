/**
 * Sitemap row fetcher.
 *
 * Returns compiled + published poster rows filtered by the 7-day expiration
 * grace window (`SITEMAP_EXPIRED_EVENT_GRACE_DAYS`).
 */

import type { Sql } from "postgres";

import { POSTER_RUN_DATETIMES_SQL } from "./events";

export const SITEMAP_EXPIRED_EVENT_GRACE_DAYS = 7;
export const SITEMAP_MAX_URLS = 50_000;

export const SITEMAP_EVENTS_QUERY = `
  SELECT
    p.poster_id,
    p.search_blob,
    COALESCE(
      p.updated_at,
      p.compiled_at,
      p.enriched_at,
      p.created_at
    ) AS lastmod
  FROM posters p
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
    ) AS event_dates
  ) AS expiration_dates ON TRUE
  WHERE p.status = 'compiled'
    AND p.search_blob IS NOT NULL
    AND p.search_blob->>'title' IS NOT NULL
    AND p.published = TRUE
    AND (
      expiration_dates.latest_event_datetime IS NULL
      OR expiration_dates.latest_event_datetime >= $3::timestamptz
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
`;

export interface SitemapEventRow {
  poster_id: string;
  search_blob: unknown;
  lastmod: Date | null;
}

export async function fetchSitemapEvents(
  sql: Sql,
  options: { limit?: number; offset?: number; now?: Date } = {},
): Promise<SitemapEventRow[]> {
  const limit = options.limit ?? SITEMAP_MAX_URLS;
  const offset = options.offset ?? 0;
  const now = options.now ?? new Date();
  const cutoff = new Date(
    now.getTime() - SITEMAP_EXPIRED_EVENT_GRACE_DAYS * 24 * 60 * 60 * 1000,
  );
  const rows = await sql.unsafe<
    Array<{ poster_id: string; search_blob: unknown; lastmod: Date | string | null }>
  >(SITEMAP_EVENTS_QUERY, [limit, offset, cutoff.toISOString()]);
  return rows.map((r) => ({
    poster_id: String(r.poster_id),
    search_blob: r.search_blob,
    lastmod:
      r.lastmod === null
        ? null
        : r.lastmod instanceof Date
          ? r.lastmod
          : new Date(r.lastmod),
  }));
}

export async function fetchFirstPosterUrl(sql: Sql): Promise<string | null> {
  // Fetches the first published poster URL — wraps `listEvents(limit:1)`.
  // Lazy-import the read-service to avoid a cycle at module eval time.
  try {
    const { listEvents } = await import("../../services/events/read-service");
    const events = await listEvents({ sql, limit: 1 });
    if (events.length === 0) return null;
    const first = events[0] as { poster_url?: string | null };
    return first.poster_url ?? null;
  } catch {
    return null;
  }
}
