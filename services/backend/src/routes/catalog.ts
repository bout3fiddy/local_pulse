/**
 * Public read-only catalog feed routes:
 *   - GET /catalog.json  — city directory + Europe/Amsterdam time-bucket counts
 *   - GET /:city.json    — full upcoming event list for a city (no row cap)
 *                          `?view=list` keeps only the fields the city page shows
 *   - GET /:city.ics     — RFC 5545 iCalendar feed for a city's upcoming events
 *
 * Mounted before the SPA catch-all so non-feed top-level paths (`/about`,
 * `/dev`, `/amsterdam`) fall through cleanly via `next()`.
 */

import type { Hono } from "hono";

import {
  CatalogListEventSchema,
  isBot,
  runOccurrences,
  runToIcal,
  runDayKey,
  type CatalogListEvent,
  type CityCatalogFeed,
  type CityCatalogList,
  type EventSummary,
} from "@localpulse/api-contracts";

import type { AppEnv } from "../app/createApp";
import { getSettings } from "../config/env";
import { getPool } from "../db/pool";
import {
  EVENTS_CACHE_MAX_AGE_SECONDS,
  EVENTS_CACHE_SWR_SECONDS,
} from "../db/queries/events-constants";
import { getCatalog, getCityCatalogFeed } from "../services/events/read-service";
import { recordAgentSurface, recordCount } from "../services/counts/record";
import { buildEventPathFromSearchBlob, toAbsoluteUrl } from "../services/seo/url";
import { codedError } from "../shared/error-responses";
import { parseIsoToDate } from "../shared/time-utils";

const CATALOG_CACHE_CONTROL = `public, max-age=${EVENTS_CACHE_MAX_AGE_SECONDS}, stale-while-revalidate=${EVENTS_CACHE_SWR_SECONDS}`;
const DEFAULT_EVENT_DURATION_MS = 2 * 60 * 60 * 1000;

const LIST_EVENT_FIELDS = Object.keys(
  CatalogListEventSchema.shape,
) as (keyof CatalogListEvent)[];

function toCityList(feed: CityCatalogFeed): CityCatalogList {
  return {
    ...feed,
    events: feed.events.map(
      (event) =>
        Object.fromEntries(
          LIST_EVENT_FIELDS.map((field) => [field, event[field]]),
        ) as CatalogListEvent,
    ),
  };
}

function formatIcsUtc(date: Date): string {
  const pad = (n: number) => String(n).padStart(2, "0");
  return (
    `${date.getUTCFullYear()}` +
    `${pad(date.getUTCMonth() + 1)}` +
    `${pad(date.getUTCDate())}T` +
    `${pad(date.getUTCHours())}` +
    `${pad(date.getUTCMinutes())}` +
    `${pad(date.getUTCSeconds())}Z`
  );
}

function escapeIcsText(value: string): string {
  return value
    .replace(/\\/g, "\\\\")
    .replace(/\r\n|\r|\n/g, "\\n")
    .replace(/;/g, "\\;")
    .replace(/,/g, "\\,");
}

function buildEventUrl(event: EventSummary, siteUrl: string): string {
  const path = buildEventPathFromSearchBlob({
    posterId: event.poster_id,
    searchBlob: {
      title: event.title,
      venue_city: event.venue_city,
      venue_address: event.venue_name,
      venue_name: event.venue_name,
    },
  });
  return toAbsoluteUrl(path, siteUrl);
}

/**
 * Start times to export: every distinct date from today on, or the main date when none is left.
 * The main date keeps the bare poster UID so calendars already subscribed do not duplicate it.
 */
function icsOccurrences(
  event: EventSummary,
  now: Date,
): { uid: string; start: Date; recurrence?: string[] }[] {
  // A run is one repeating entry. Its other dates follow below.
  const runs = event.runs ?? [];
  const runEntries = runs.flatMap((run, index) => {
    const first = runOccurrences(run, runDayKey(now))[0];
    const start = parseIsoToDate(first?.start);
    const ical = first ? runToIcal(run, first) : null;
    if (!start || !ical) return [];
    const type = event.start_time_unknown ? ";VALUE=DATE" : "";
    return [
      {
        uid: `${event.poster_id}${index === 0 ? "" : `-run-${index + 1}`}@localpulse.nl`,
        start,
        recurrence: [
          `RRULE:${ical.rrule}`,
          ...ical.exdates.map((exdate) => `EXDATE${type}:${exdate}`),
        ],
      },
    ];
  });
  const runDays = new Set(
    runs.flatMap((run) => runOccurrences(run).map(({ start }) => parseIsoToDate(start)?.getTime())),
  );
  const main = parseIsoToDate(event.event_datetime ?? event.event_datetimes?.[0]);
  const byTime = new Map<number, Date>();
  for (const raw of [event.event_datetime, ...(event.event_datetimes ?? [])]) {
    const start = parseIsoToDate(raw);
    if (start && !runDays.has(start.getTime())) byTime.set(start.getTime(), start);
  }
  const startOfToday = Date.UTC(
    now.getUTCFullYear(),
    now.getUTCMonth(),
    now.getUTCDate(),
  );
  const upcoming = [...byTime.values()]
    .filter((start) => start.getTime() >= startOfToday)
    .sort((a, b) => a.getTime() - b.getTime());
  const starts = upcoming.length > 0 ? upcoming : main && runs.length === 0 ? [main] : [];
  const dateEntries = starts.map((start) => ({
    uid:
      start.getTime() === main?.getTime() && runEntries.length === 0
        ? `${event.poster_id}@localpulse.nl`
        : `${event.poster_id}-${formatIcsUtc(start)}@localpulse.nl`,
    start,
  }));
  return [...runEntries, ...dateEntries];
}

/** Render an RFC 5545 iCalendar feed for a city's upcoming events. */
export function buildCityIcsFeed(
  feed: CityCatalogFeed,
  siteUrl: string,
  now: Date = new Date(),
): string {
  const dtstamp = formatIcsUtc(now);
  const lines: string[] = [
    "BEGIN:VCALENDAR",
    "VERSION:2.0",
    "PRODID:-//Local Pulse//Catalog//EN",
    "CALSCALE:GREGORIAN",
    "METHOD:PUBLISH",
    `X-WR-CALNAME:${escapeIcsText(`Local Pulse — ${feed.city}`)}`,
    "X-WR-TIMEZONE:Europe/Amsterdam",
  ];

  for (const event of feed.events) {
    const location = [event.venue_name, event.venue_city]
      .filter((part): part is string => Boolean(part && part.trim()))
      .join(", ");
    const url = buildEventUrl(event, siteUrl);

    for (const { uid, start, recurrence = [] } of icsOccurrences(event, now)) {
      const end = new Date(start.getTime() + DEFAULT_EVENT_DURATION_MS);
      lines.push("BEGIN:VEVENT");
      lines.push(`UID:${uid}`);
      lines.push(`DTSTAMP:${dtstamp}`);
      if (event.start_time_unknown) {
        const nextDay = new Date(start.getTime() + 24 * 60 * 60 * 1000);
        lines.push(`DTSTART;VALUE=DATE:${formatIcsUtc(start).slice(0, 8)}`);
        lines.push(`DTEND;VALUE=DATE:${formatIcsUtc(nextDay).slice(0, 8)}`);
      } else {
        lines.push(`DTSTART:${formatIcsUtc(start)}`);
        lines.push(`DTEND:${formatIcsUtc(end)}`);
      }
      lines.push(...recurrence);
      lines.push(`SUMMARY:${escapeIcsText(event.title)}`);
      if (location) {
        lines.push(`LOCATION:${escapeIcsText(location)}`);
      }
      lines.push(`URL:${url}`);
      lines.push("END:VEVENT");
    }
  }

  lines.push("END:VCALENDAR");
  return `${lines.join("\r\n")}\r\n`;
}

export function registerCatalogRoutes(app: Hono<AppEnv>): void {
  app.get("/catalog.json", async () => {
    const sql = getPool();
    const siteUrl = getSettings().services.siteUrl;
    const catalog = await getCatalog({ sql, siteUrl });
    recordAgentSurface("catalog_json");
    return new Response(JSON.stringify(catalog), {
      status: 200,
      headers: {
        "Content-Type": "application/json; charset=utf-8",
        "Cache-Control": CATALOG_CACHE_CONTROL,
      },
    });
  });

  app.get("/:city_feed", async (c, next) => {
    const raw = c.req.param("city_feed");
    const isJson = raw.endsWith(".json");
    const isIcs = raw.endsWith(".ics");
    if (!isJson && !isIcs) {
      return next();
    }

    const citySlug = raw.slice(0, isJson ? -5 : -4);
    if (!citySlug || citySlug.includes(".")) {
      return next();
    }

    const sql = getPool();
    const isList = isJson && c.req.query("view") === "list";
    const feed = await getCityCatalogFeed({
      sql,
      citySlug,
      withMedia: isJson && !isList,
    });
    if (!feed) {
      return c.json(
        codedError(
          `City "${citySlug}" has no upcoming events in the catalog.`,
          "city_not_found",
        ),
        404,
      );
    }

    if (isJson) {
      recordAgentSurface("city_json", citySlug);
      return new Response(JSON.stringify(isList ? toCityList(feed) : feed), {
        status: 200,
        headers: {
          "Content-Type": "application/json; charset=utf-8",
          "Cache-Control": CATALOG_CACHE_CONTROL,
        },
      });
    }

    const siteUrl = getSettings().services.siteUrl;
    const ics = buildCityIcsFeed(feed, siteUrl);
    if (!isBot(c.req.header("user-agent"))) {
      void recordCount(sql, {
        action: "feed_fetch",
        city: citySlug,
        source: "calendar-feed",
      });
    }
    return new Response(ics, {
      status: 200,
      headers: {
        "Content-Type": "text/calendar; charset=utf-8",
        "Cache-Control": CATALOG_CACHE_CONTROL,
      },
    });
  });
}
