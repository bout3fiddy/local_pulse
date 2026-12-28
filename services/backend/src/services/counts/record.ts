/**
 * Anonymous daily totals. Adds one to a row per day, action, city and source;
 * stores nothing about the visitor.
 */

import type { CountAction } from "@localpulse/api-contracts";

import { getSettings } from "../../config/env";
import { getPool, type PostgresClient } from "../../db/pool";

/**
 * Anyone can post, so a day holds a limited number of rows. Past the limit,
 * known rows still count and new combinations are dropped.
 */
export const MAX_ROWS_PER_DAY = 5_000;

export const RECORD_COUNT_QUERY = `
  WITH today AS (
    SELECT (now() AT TIME ZONE 'Europe/Amsterdam')::date AS day
  )
  INSERT INTO daily_counts AS d (day, action, city, source, total)
  SELECT today.day, $1::text, $2::text, $3::text, 1
  FROM today
  WHERE (SELECT count(*) FROM daily_counts c WHERE c.day = today.day) < $4::int
     OR EXISTS (
       SELECT 1 FROM daily_counts c
       WHERE c.day = today.day AND c.action = $1::text
         AND c.city = $2::text AND c.source = $3::text
     )
  ON CONFLICT (day, action, city, source) DO UPDATE SET total = d.total + 1
`;

const BOT_RE = /bot|crawl|spider|slurp|headless|lighthouse|preview|facebookexternalhit/i;

/** Read once to skip crawlers; never stored. */
export function isBot(userAgent: string | null | undefined): boolean {
  return !userAgent || BOT_RE.test(userAgent);
}

/** Never throws: a lost count must not break the page or feed that caused it. */
export async function recordCount(
  sql: PostgresClient,
  entry: { action: CountAction; city: string | null; source: string },
): Promise<void> {
  try {
    await sql.unsafe(RECORD_COUNT_QUERY, [
      entry.action,
      entry.city ?? "",
      entry.source,
      MAX_ROWS_PER_DAY,
    ]);
  } catch (err) {
    console.error(`[counts] Lost one ${entry.action}:`, err);
  }
}

/**
 * Count a hit on a machine-readable / agent discovery surface.
 * No-ops silently when no database URL is configured (e.g. unit tests).
 */
export function recordAgentSurface(source: string, city?: string | null): void {
  const settings = getSettings();
  if (settings.runtime.isTestEnv || !settings.db.url) return;
  try {
    void recordCount(getPool(), {
      action: "agent_surface",
      city: city ?? null,
      source,
    });
  } catch {
    // Pool unavailable — never break a discovery endpoint.
  }
}
