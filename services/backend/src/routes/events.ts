/**
 * Hono router for the public events read surface.
 *
 * Endpoints:
 *   GET  /api/events                — cursor-paginated list.
 *   POST /api/events/search         — RRF hybrid search.
 *   POST /api/events/batch          — multi-detail lookup (≤10 ids).
 *   GET  /api/events/{poster_id}    — detail by poster_id.
 *   GET  /api/events/by-slug/{slug} — detail by slug (optional city).
 *
 * All endpoints are `authOptional` — the detail routes surface owner-
 * only fields when a valid user is attached, otherwise fall back to
 * published-only rows.
 */

import type { Hono } from "hono";
import { z } from "zod";

import { CursorSchema, TIME_INTENT_VALUES } from "@localpulse/api-contracts";

import type { AppEnv } from "../app/createApp";
import {
  EVENTS_CACHE_MAX_AGE_SECONDS,
  EVENTS_CACHE_SWR_SECONDS,
  PRIVATE_EVENT_DETAIL_CACHE_CONTROL,
  SEARCH_CACHE_CONTROL,
  SEARCH_LIMIT_DEFAULT,
  SEARCH_LIMIT_MAX,
  SEARCH_QUERY_MAX_LENGTH,
  SEARCH_QUERY_MIN_LENGTH,
} from "../db/queries/events-constants";
import { getPool } from "../db/pool";
import { authOptional } from "../middleware/auth";
import { validateBody, validateQuery } from "../middleware/validate";
import { simpleError } from "../shared/error-responses";
import {
  getEventBySlug,
  getEventDetail,
  getEventsBatch,
  searchEvents,
} from "../services/events/read-service";
import { resolveTimezoneName, type TimeIntent } from "../services/events/time-window";

const eventsCacheControl = (): string =>
  `public, max-age=${EVENTS_CACHE_MAX_AGE_SECONDS}, stale-while-revalidate=${EVENTS_CACHE_SWR_SECONDS}`;

function detailCacheControl(hasUser: boolean): string {
  return hasUser ? PRIVATE_EVENT_DETAIL_CACHE_CONTROL : eventsCacheControl();
}

// ----- POST /api/events/search body ---------------------------------------

const SearchBodySchema = z
  .object({
    query: z.string().trim().max(SEARCH_QUERY_MAX_LENGTH).optional().default(""),
    time_intent: z.enum(TIME_INTENT_VALUES).nullish(),
    city: z.string().trim().min(1).max(120).nullish(),
    timezone: z.string().trim().max(64).nullish(),
    limit: z.number().int().min(1).max(SEARCH_LIMIT_MAX).optional().default(SEARCH_LIMIT_DEFAULT),
  })
  .superRefine((val, ctx) => {
    const rawQuery = val.query?.trim() ?? "";
    const query = rawQuery.length < SEARCH_QUERY_MIN_LENGTH ? "" : rawQuery;
    const hasQuery = query.length >= SEARCH_QUERY_MIN_LENGTH;
    const hasFilters = Boolean(val.time_intent || (val.city && val.city.trim()));

    if (val.timezone && !val.time_intent) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["timezone"],
        message: "timezone is only supported when time_intent is provided",
      });
      return;
    }
    if (val.timezone) {
      try {
        resolveTimezoneName(val.timezone);
      } catch (err) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ["timezone"],
          message: err instanceof Error ? err.message : "Invalid timezone",
        });
        return;
      }
    }
    if (!hasQuery && !hasFilters) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["query"],
        message: `query must be at least ${SEARCH_QUERY_MIN_LENGTH} characters unless filters are provided`,
      });
    }
  });

type SearchBody = z.infer<typeof SearchBodySchema>;

// ----- POST /api/events/batch body ----------------------------------------

// `BatchEventsRequest.poster_ids` is `list[str]` with no UUID format
// validation — non-UUIDs fall out of the response as missing ids
// rather than raising a 4xx error.
const BatchBodySchema = z.object({
  poster_ids: z.array(z.string()).min(1).max(10),
});

// ----- Helpers ------------------------------------------------------------

// Strict integer form: `parseInt` silently truncates "10abc" or "1e3" to
// 10 / 1, which produces confusing pagination windows. Require the full
// token to be digits (with optional sign for offsets) before converting.
const STRICT_UINT_RE = /^\d+$/;

// ----- GET /api/events query ----------------------------------------------
//
// Unknown keys must 422 rather than silently drop, so cheap LLM callers
// that hallucinate params like `?from=…`/`?location=…` see a corrective
// error instead of a confidently-wrong unfiltered 200. The allow-list
// mirrors `EventsQuerySchema` in `@localpulse/api-contracts` (the
// contract advertised on the `/.well-known/localpulse/index.json`
// manifest), plus `offset` which the frontend still sends while
// DRIFT #1 (cursor migration, WP-05) is open.

const EventsListQueryObject = z
  .object({
    city: z.string().trim().min(1).max(120).optional(),
    event_type: z.string().trim().min(1).max(64).optional(),
    genre: z.string().trim().min(1).max(64).optional(),
    venue: z.string().trim().min(1).max(200).optional(),
    query: z.string().trim().max(SEARCH_QUERY_MAX_LENGTH).optional(),
    time_intent: z.enum(TIME_INTENT_VALUES).optional(),
    timezone: z.string().trim().min(1).max(64).optional(),
    limit: z.string().regex(STRICT_UINT_RE).optional(),
    offset: z.string().regex(STRICT_UINT_RE).optional(),
    cursor: CursorSchema.optional(),
    window_start: z.string().min(1).optional(),
  })
  .strict();

// Wrap with a superRefine for cross-field / external validation.
// Validate tz names at the 422 layer; without this an invalid timezone
// would throw inside `searchEvents` → 500 rather than a structured 422.
// Mirrors the POST /api/events/search body guard.
const EventsListQuerySchema = EventsListQueryObject.superRefine((val, ctx) => {
  if (val.timezone) {
    try {
      resolveTimezoneName(val.timezone);
    } catch (err) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["timezone"],
        message: err instanceof Error ? err.message : "Invalid timezone",
      });
    }
  }
});

type EventsListQuery = z.infer<typeof EventsListQuerySchema>;

// Derive the supported-keys list from the schema so the hint can't drift
// when fields are added or renamed.
const EVENTS_LIST_HINT =
  `Supported keys: ${Object.keys(EventsListQueryObject.shape).join(", ")}. ` +
  "For natural-language time queries use the MCP tool `localpulse.search.events`.";

function clampListLimit(raw: string | undefined): number {
  const fallback = 50;
  if (!raw) return fallback;
  if (!STRICT_UINT_RE.test(raw)) return fallback;
  const n = Number.parseInt(raw, 10);
  if (!Number.isFinite(n)) return fallback;
  return Math.max(1, Math.min(100, n));
}

function clampOffset(raw: string | undefined): number {
  if (!raw) return 0;
  if (!STRICT_UINT_RE.test(raw)) return 0;
  const n = Number.parseInt(raw, 10);
  if (!Number.isFinite(n) || n < 0) return 0;
  return n;
}

// Require an ISO-8601-shaped date so lenient JS coercion can't silently
// shift the filter boundary. Capture every component separately so we
// can round-trip the value and reject impossible dates (`2026-02-30`)
// AND time overflows (`2026-02-28T24:00:00Z` → March 1).
const ISO_WINDOW_START_RE =
  /^(\d{4})-(\d{2})-(\d{2})(?:[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?(Z|[+-]\d{2}:?\d{2})?)?$/;

function parseWindowStart(raw: string | undefined): Date | null {
  if (!raw) return null;
  const match = ISO_WINDOW_START_RE.exec(raw);
  if (!match) return null;
  const [, yStr, moStr, dStr, hStr, miStr, sStr, tz] = match;
  const y = Number.parseInt(yStr, 10);
  const mo = Number.parseInt(moStr, 10);
  const d = Number.parseInt(dStr, 10);
  const h = hStr === undefined ? 0 : Number.parseInt(hStr, 10);
  const mi = miStr === undefined ? 0 : Number.parseInt(miStr, 10);
  const s = sStr === undefined ? 0 : Number.parseInt(sStr, 10);
  // Bounds check every component. Catches time overflow (24:00, :60)
  // and the out-of-range end of calendar dates. The round-trip below
  // catches month/day combinations that are individually in-range but
  // don't actually exist (`02-30`, `04-31`).
  if (mo < 1 || mo > 12) return null;
  if (d < 1 || d > 31) return null;
  if (h > 23 || mi > 59 || s > 59) return null;
  // The calendar (Y/M/D) is timezone-independent: `2026-02-30` is
  // impossible regardless of whether the timestamp is `Z` or `+02:00`.
  // Round-trip the calendar fields through UTC unconditionally so that
  // `new Date` can't normalize an impossible date into a shifted but
  // valid-looking instant (e.g. `2026-02-30T12:00:00+02:00` → March 2).
  const calendarCheck = new Date(Date.UTC(y, mo - 1, d));
  if (
    calendarCheck.getUTCFullYear() !== y ||
    calendarCheck.getUTCMonth() + 1 !== mo ||
    calendarCheck.getUTCDate() !== d
  ) {
    return null;
  }
  // Naive inputs (no TZ suffix) must be treated as UTC, NOT the
  // server's local timezone. `new Date("2026-05-01T12:00:00")` honors
  // the deployment timezone, which silently shifts the filter window
  // depending on where the process runs. Build the instant explicitly
  // from UTC components instead.
  if (tz === undefined) {
    return new Date(Date.UTC(y, mo - 1, d, h, mi, s));
  }
  const parsed = new Date(raw);
  if (Number.isNaN(parsed.getTime())) return null;
  return parsed;
}

function jsonWithCache(
  body: unknown,
  cacheControl: string,
  status: number = 200,
): Response {
  return new Response(JSON.stringify(body), {
    status,
    headers: {
      "Content-Type": "application/json; charset=utf-8",
      "Cache-Control": cacheControl,
    },
  });
}

// ----- Register routes ----------------------------------------------------

export function registerEventRoutes(app: Hono<AppEnv>): void {
  // GET /api/events — paginated landing feed.
  //
  // `cursor` is accepted (the manifest advertises cursor pagination and
  // the contract schema includes it) but the handler still paginates by
  // `offset`. Wiring cursor encode/decode is DRIFT #1 (WP-05); accepting
  // the key here just prevents a 422 for documented callers until that
  // lands.
  app.get(
    "/api/events",
    authOptional(),
    validateQuery(EventsListQuerySchema, { hint: EVENTS_LIST_HINT }),
    async (c) => {
      const q = c.get("validatedQuery") as EventsListQuery;
      const limit = clampListLimit(q.limit);
      const offset = clampOffset(q.offset);
      const windowStart = parseWindowStart(q.window_start);
      // Drop sub-min-length queries before hitting the hybrid search
      // path — matches the POST /api/events/search body normalization
      // so `?query=a` lists events instead of running embedding work.
      const rawQuery = q.query?.trim() ?? "";
      const query =
        rawQuery.length >= SEARCH_QUERY_MIN_LENGTH ? rawQuery : undefined;

      const sql = getPool();
      // Fetch limit + 1 to detect pagination.
      const events = await searchEvents({
        sql,
        limit: limit + 1,
        offset,
        query,
        time_intent: q.time_intent ?? null,
        city: q.city ?? null,
        event_type: q.event_type ?? null,
        genre: q.genre ?? null,
        venue: q.venue ?? null,
        timezone: q.timezone ?? null,
        ...(windowStart ? { window_start: windowStart } : {}),
      });
      const hasMore = events.length > limit;
      const page = hasMore ? events.slice(0, limit) : events;

      return jsonWithCache(
        {
          events: page,
          count: page.length,
          has_more: hasMore,
        },
        eventsCacheControl(),
      );
    },
  );

  // POST /api/events/search — hybrid RRF search.
  app.post(
    "/api/events/search",
    authOptional(),
    validateBody(SearchBodySchema),
    async (c) => {
      const body = c.get("validatedBody") as SearchBody;
      const sql = getPool();
      const fetchLimit = Math.min(body.limit + 1, SEARCH_LIMIT_MAX + 1);

      const events = await searchEvents({
        sql,
        limit: fetchLimit,
        query: body.query,
        time_intent: (body.time_intent ?? null) as TimeIntent | null,
        city: body.city ?? null,
        timezone: body.timezone ?? null,
      });

      const hasMore = events.length > body.limit;
      const page = events.slice(0, body.limit);
      return jsonWithCache(
        {
          events: page,
          count: page.length,
          has_more: hasMore,
        },
        SEARCH_CACHE_CONTROL,
      );
    },
  );

  // POST /api/events/batch — multi-detail lookup.
  app.post(
    "/api/events/batch",
    authOptional(),
    validateBody(BatchBodySchema),
    async (c) => {
      const body = c.get("validatedBody") as { poster_ids: string[] };
      const sql = getPool();
      const batch = await getEventsBatch({
        sql,
        poster_ids: body.poster_ids,
      });
      return jsonWithCache(batch, eventsCacheControl());
    },
  );

  // GET /api/events/by-slug/{event_slug} — slug lookup.
  // Mount *before* the generic `/:poster_id` route so the static prefix
  // wins the Hono router's match.
  app.get("/api/events/by-slug/:event_slug", authOptional(), async (c) => {
    const slug = c.req.param("event_slug");
    const citySlug = new URL(c.req.url).searchParams.get("city_slug");
    const user = c.get("user");

    const sql = getPool();
    const detail = await getEventBySlug({
      sql,
      city_slug: citySlug,
      event_slug: slug,
      owner_email: user?.email ?? null,
    });
    if (!detail) {
      return c.json(simpleError("Event not found"), 404);
    }
    return jsonWithCache(detail, detailCacheControl(Boolean(user)));
  });

  // GET /api/events/{poster_id} — detail by id. Non-UUID input short-
  // circuits to a null detail (404) inside the read service.
  app.get("/api/events/:poster_id", authOptional(), async (c) => {
    const posterId = c.req.param("poster_id");
    const user = c.get("user");

    const sql = getPool();
    const detail = await getEventDetail({
      sql,
      poster_id: posterId,
      owner_email: user?.email ?? null,
      include_private: Boolean(user),
    });
    if (!detail) {
      return c.json(simpleError("Event not found"), 404);
    }
    return jsonWithCache(detail, detailCacheControl(Boolean(user)));
  });
}
