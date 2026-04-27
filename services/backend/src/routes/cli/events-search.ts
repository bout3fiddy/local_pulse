/**
 * `/api/cli/events/search` query parsing, compact-card projection, and
 * cursor pagination. Extracted from `events.ts` to keep per-module LOC
 * under the repo's 500-line guardrail.
 *
 * The compact card mirrors `CliSearchCardSchema` in `@localpulse/api-contracts`.
 * `genres` maps from `tags` (the closest compatible source on `EventSummary`).
 * `EventSummary` has no raw venue address, so there is no `location` field —
 * callers that want venue text use `venue_name` / `venue_city` directly.
 *
 * `CLI_TIME_INTENTS` / `CliTimeIntent` are re-exports from the contracts
 * `TIME_INTENTS` registry; do not re-declare them here.
 */

import {
  CLI_TIME_INTENTS,
  type CliTimeIntent,
  type EventSummary,
} from "@localpulse/api-contracts";

import { getSettings } from "../../config/env";
import { getPool } from "../../db/pool";
import { raiseHttpError, simpleError } from "../../shared/error-responses";
import {
  searchEvents,
} from "../../services/events/read-service";
import {
  buildEventPathFromSearchBlob,
  toAbsoluteUrl,
} from "../../services/seo/url";
import {
  resolveTimezoneName,
  type TimeIntent,
} from "../../services/events/time-window";

// ---------------------------------------------------------------------------
// Constants (ported 1:1 from cli_read_routes.py)
// ---------------------------------------------------------------------------

export const CLI_SEARCH_LIMIT_DEFAULT = 10;
export const CLI_SEARCH_LIMIT_MAX = 25;
export const CLI_SEARCH_WINDOW_MAX = 200;
const CLI_QUERY_MIN_LENGTH = 1;
const CLI_QUERY_MAX_LENGTH = 200;
const CLI_CITY_MAX_LENGTH = 120;
const CLI_TIMEZONE_MAX_LENGTH = 64;

export { CLI_TIME_INTENTS };
export type { CliTimeIntent };

// ---------------------------------------------------------------------------
// Query-string parsing
// ---------------------------------------------------------------------------

export interface ParsedSearchQuery {
  query: string;
  timeIntent: CliTimeIntent | null;
  city: string | null;
  timezone: string | null;
  limit: number;
  cursor: number;
}

// Strict integer form: optional sign, then one or more digits, and nothing
// else. `Number.parseInt` silently truncates values like "10abc" to 10 or
// "1e3" to 1, which yields confusing pagination windows instead of the 422
// the FastAPI predecessor returned.
const STRICT_INT_RE = /^-?\d+$/;

function parseIntegerQuery(
  raw: string | null,
  fallback: number,
  min: number,
  max: number,
  field: string,
): number {
  if (raw === null || raw === "") return fallback;
  if (!STRICT_INT_RE.test(raw)) {
    raiseHttpError(
      422,
      simpleError(
        `\`${field}\` must be an integer in [${min}, ${max}] (got "${raw}" — non-integer characters not allowed).`,
      ),
    );
  }
  const parsed = Number.parseInt(raw, 10);
  if (!Number.isFinite(parsed) || parsed < min || parsed > max) {
    raiseHttpError(
      422,
      simpleError(
        `\`${field}\` must be an integer in [${min}, ${max}] (got ${parsed}).`,
      ),
    );
  }
  return parsed;
}

export function parseSearchQuery(url: URL): ParsedSearchQuery {
  const params = url.searchParams;
  const queryRaw = (params.get("query") ?? "").trim();
  if (
    queryRaw.length < CLI_QUERY_MIN_LENGTH ||
    queryRaw.length > CLI_QUERY_MAX_LENGTH
  ) {
    raiseHttpError(
      422,
      simpleError(
        `\`query\` must be between ${CLI_QUERY_MIN_LENGTH} and ${CLI_QUERY_MAX_LENGTH} characters (got ${queryRaw.length}). Pass a non-empty search term, e.g. \`?query=jazz\`.`,
      ),
    );
  }

  const timeIntentRaw = params.get("time_intent");
  let timeIntent: CliTimeIntent | null = null;
  if (timeIntentRaw) {
    if (!CLI_TIME_INTENTS.includes(timeIntentRaw as CliTimeIntent)) {
      raiseHttpError(
        422,
        simpleError(
          `\`time_intent\` must be one of: ${CLI_TIME_INTENTS.join(", ")} (got "${timeIntentRaw}"). Omit the param to search across all upcoming events.`,
        ),
      );
    }
    timeIntent = timeIntentRaw as CliTimeIntent;
  }

  const cityRaw = params.get("city");
  const city = cityRaw === null ? null : cityRaw.trim();
  if (city !== null && (city.length < 1 || city.length > CLI_CITY_MAX_LENGTH)) {
    raiseHttpError(
      422,
      simpleError(
        `\`city\` must be between 1 and ${CLI_CITY_MAX_LENGTH} characters (got ${city.length}). Use a city name like \`amsterdam\`, or omit the param.`,
      ),
    );
  }

  const timezoneRaw = params.get("timezone");
  const timezone = timezoneRaw === null ? null : timezoneRaw.trim();
  if (timezone !== null && timezone.length > CLI_TIMEZONE_MAX_LENGTH) {
    raiseHttpError(
      422,
      simpleError(
        `\`timezone\` must be at most ${CLI_TIMEZONE_MAX_LENGTH} characters (got ${timezone.length}). Use an IANA tz name like \`Europe/Amsterdam\`.`,
      ),
    );
  }
  if (timezone && !timeIntent) {
    raiseHttpError(
      422,
      simpleError(
        "`timezone` is only supported when `time_intent` is also provided. Either drop `timezone` or add `time_intent=upcoming|today|weekend`.",
      ),
    );
  }
  if (timezone) {
    try {
      resolveTimezoneName(timezone);
    } catch (err) {
      raiseHttpError(
        422,
        simpleError(
          err instanceof Error
            ? `\`timezone\` is not a valid IANA tz: ${err.message}. Use a name like \`Europe/Amsterdam\` or \`UTC\`.`
            : `\`timezone\` is not a valid IANA tz. Use a name like \`Europe/Amsterdam\` or \`UTC\`.`,
        ),
      );
    }
  }

  const limit = parseIntegerQuery(
    params.get("limit"),
    CLI_SEARCH_LIMIT_DEFAULT,
    1,
    CLI_SEARCH_LIMIT_MAX,
    "limit",
  );
  const cursor = parseIntegerQuery(
    params.get("cursor"),
    0,
    0,
    Number.MAX_SAFE_INTEGER,
    "cursor",
  );

  return { query: queryRaw, timeIntent, city, timezone, limit, cursor };
}

// ---------------------------------------------------------------------------
// Compact-card projection + runner
// ---------------------------------------------------------------------------

export interface CompactEventCard {
  poster_id: string;
  title: string | null;
  event_datetime: string | null;
  venue_name: string | null;
  venue_city: string | null;
  genres: string[] | null;
  frontend_url: string;
}

function frontendUrlFromSummary(
  summary: EventSummary,
  siteUrl: string,
): string {
  const path = buildEventPathFromSearchBlob({
    posterId: summary.poster_id,
    searchBlob: {
      title: summary.title,
      venue_city: summary.venue_city,
      venue_name: summary.venue_name,
    },
  });
  return toAbsoluteUrl(path, siteUrl);
}

export function compactEventCard(
  summary: EventSummary,
  siteUrl: string,
): CompactEventCard {
  return {
    poster_id: summary.poster_id,
    title: summary.title ?? null,
    event_datetime: summary.event_datetime ?? null,
    venue_name: summary.venue_name ?? null,
    venue_city: summary.venue_city ?? null,
    genres: summary.tags ?? null,
    frontend_url: frontendUrlFromSummary(summary, siteUrl),
  };
}

export interface CliSearchResult {
  results: CompactEventCard[];
  cursor: number;
  next_cursor: number | null;
}

export async function runCliSearch(
  parsed: ParsedSearchQuery,
): Promise<CliSearchResult> {
  if (parsed.cursor >= CLI_SEARCH_WINDOW_MAX) {
    return { results: [], cursor: parsed.cursor, next_cursor: null };
  }

  const fetchLimit = Math.min(
    parsed.cursor + parsed.limit + 1,
    CLI_SEARCH_WINDOW_MAX,
  );

  const sql = getPool();
  const events = await searchEvents({
    sql,
    query: parsed.query,
    limit: fetchLimit,
    time_intent: (parsed.timeIntent ?? null) as TimeIntent | null,
    city: parsed.city,
    timezone: parsed.timezone,
  });

  const page = events.slice(parsed.cursor, parsed.cursor + parsed.limit);
  const hasMore = events.length > parsed.cursor + parsed.limit;
  const siteUrl = getSettings().services.siteUrl;
  return {
    results: page.map((e) => compactEventCard(e, siteUrl)),
    cursor: parsed.cursor,
    next_cursor: hasMore ? parsed.cursor + parsed.limit : null,
  };
}
