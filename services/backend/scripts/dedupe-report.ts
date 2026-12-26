#!/usr/bin/env bun
/**
 * Read-only: list likely duplicates among upcoming events, judged by the
 * same rules as publish. Reads saved copies of the public city feeds; deletes nothing.
 *
 *   bun run scripts/dedupe-report.ts <city-feed.json>...   (JSON on stdout)
 */

import { readFile } from "node:fs/promises";

import { compareSameStart } from "../src/services/publish/same-start";

interface FeedEvent {
  poster_id: string;
  title: string;
  event_datetime: string | null;
  venue_name: string | null;
  venue_city: string | null;
  ticketing_url: string | null;
}

const events: FeedEvent[] = [];
const files = process.argv.slice(2);
if (files.length === 0) {
  console.error("Usage: dedupe-report.ts <city-feed.json>... (from https://localpulse.nl/<city>.json)");
  process.exit(2);
}
for (const file of files) {
  events.push(...(JSON.parse(await readFile(file, "utf8")) as { events: FeedEvent[] }).events);
}

const byStart = new Map<string, FeedEvent[]>();
for (const event of events) {
  if (!event.event_datetime) continue;
  const key = new Date(event.event_datetime).toISOString();
  byStart.set(key, [...(byStart.get(key) ?? []), event]);
}

const pairs: { verdict: string; start: string; a: FeedEvent; b: FeedEvent }[] = [];
for (const [start, group] of [...byStart].sort(([x], [y]) => x.localeCompare(y))) {
  group.forEach((a, i) => {
    for (const b of group.slice(i + 1)) {
      const verdict = compareSameStart(a, b);
      if (verdict !== "distinct") pairs.push({ verdict, start, a, b });
    }
  });
}
const slim = ({ poster_id, title, venue_name, venue_city, ticketing_url }: FeedEvent) => ({
  poster_id, title, venue_name, venue_city, ticketing_url,
});
console.log(JSON.stringify(pairs.map((p) => ({ ...p, a: slim(p.a), b: slim(p.b) })), null, 1));
