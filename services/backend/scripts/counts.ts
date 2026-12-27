#!/usr/bin/env bun
/**
 * Print the anonymous daily totals per city and source.
 *
 * Usage: `bun run counts --days 28 [--city utrecht]` (reads DATABASE_URL).
 * "acted" is ticket clicks plus calendar saves: the number that shows value.
 */

import { parseArgs } from "node:util";

import { closePool, getPool } from "../src/db/pool";

export const REPORT_QUERY = `
  SELECT
    coalesce(nullif(city, ''), '(none)') AS city,
    source,
    coalesce(sum(total) FILTER (WHERE action = 'visit'), 0)::int AS visits,
    coalesce(sum(total) FILTER (WHERE action = 'event_view'), 0)::int AS event_views,
    coalesce(sum(total) FILTER (WHERE action = 'ticket_click'), 0)::int AS ticket_clicks,
    coalesce(sum(total) FILTER (WHERE action = 'calendar_save'), 0)::int AS calendar_saves,
    coalesce(sum(total) FILTER (WHERE action IN ('ticket_click', 'calendar_save')), 0)::int AS acted,
    coalesce(sum(total) FILTER (WHERE action = 'feed_fetch'), 0)::int AS feed_fetches
  FROM daily_counts
  WHERE day > (now() AT TIME ZONE 'Europe/Amsterdam')::date - $1::int
    AND ($2::text IS NULL OR city = $2::text)
  GROUP BY 1, 2
  ORDER BY acted DESC, event_views DESC, visits DESC, 1, 2
`;

async function main(): Promise<void> {
  const { values } = parseArgs({
    options: { days: { type: "string", default: "28" }, city: { type: "string" } },
  });
  const days = Number(values.days);
  if (!Number.isInteger(days) || days < 1) {
    throw new Error(`--days must be a whole number of 1 or more, got "${values.days}"`);
  }
  try {
    const rows = await getPool().unsafe(REPORT_QUERY, [days, values.city ?? null]);
    console.log(`Last ${days} day(s):`);
    if (rows.length === 0) console.log("Nothing counted yet.");
    else console.table([...rows]);
  } finally {
    await closePool();
  }
}

if (import.meta.main) {
  main().catch((err: unknown) => {
    console.error("Counts report stopped:", err);
    process.exit(1);
  });
}
