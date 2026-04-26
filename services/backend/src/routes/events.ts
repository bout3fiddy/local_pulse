/**
 * Hono router for the public events read surface.
 *
 * Endpoints:
 *   GET  /api/events                — cursor-paginated list.
 *   POST /api/events/search         — RRF hybrid search.
 *   POST /api/events/batch          — multi-detail lookup (≤100 ids).
 *   GET  /api/events/{poster_id}    — detail by poster_id.
 *   GET  /api/events/by-slug/{slug} — detail by slug (optional city).
 *
 * All endpoints are `authOptional` — the detail routes surface owner-
 * only fields when a valid user is attached, otherwise fall back to
 * published-only rows.
 */

import type { Hono } from "hono";
import { z } from "zod";

import {
  BatchEventDetailRequestSchema,
  CursorSchema,
  PublicTimeIntentSchema,
} from "@localpulse/api-contracts";

import type { AppEnv } from "../app/createApp";
import {
  EVENTS_CACHE_MAX_AGE_SECONDS,
  EVENTS_CACHE_SWR_SECONDS,
  LIST_LIMIT_MAX,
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
import {
  codedError,
  simpleError,
  validationError,
} from "../shared/error-responses";
import {
  getCityCounts,
  getEventBySlug,
  getEventDetail,
  getEventsBatch,
  searchEvents,
  searchPastEvents,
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
    time_intent: PublicTimeIntentSchema.nullish(),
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
//
// Cap is sourced from `BatchEventDetailRequestSchema` in the contracts
// package (`BATCH_MAX_POSTER_IDS = 100`) as of WP-06. Prior to that the
// route narrowed the contract to 10 silently.
const BatchBodySchema = BatchEventDetailRequestSchema;

// ----- Helpers ------------------------------------------------------------

// Strict integer form: `parseInt` silently truncates "10abc" or "1e3" to
// 10 / 1, which produces confusing pagination windows. Require the full
// token to be digits before converting.
const STRICT_UINT_RE = /^\d+$/;

// Opaque cursor codec for `GET /api/events`. The wire shape is base64url
// (enforced by `CursorSchema`); the decoded payload is a non-negative
// integer offset. A depth ceiling keeps a pathological caller from
// making the CLI-style "fetch wide, slice local" pagination fetch
// unbounded result sets.
const CURSOR_MAX_OFFSET = 500;

function encodeCursor(offset: number): string {
  return Buffer.from(String(offset), "utf-8").toString("base64url");
}

function decodeCursor(raw: string | undefined): number | null {
  if (raw === undefined) return 0;
  try {
    const decoded = Buffer.from(raw, "base64url").toString("utf-8");
    if (!STRICT_UINT_RE.test(decoded)) return null;
    const n = Number.parseInt(decoded, 10);
    if (!Number.isFinite(n) || n < 0 || n > CURSOR_MAX_OFFSET) return null;
    return n;
  } catch {
    return null;
  }
}

// ----- GET /api/events query ----------------------------------------------
//
// Unknown keys must 422 rather than silently drop, so cheap LLM callers
// that hallucinate params like `?from=…`/`?location=…` see a corrective
// error instead of a confidently-wrong unfiltered 200. The allow-list
// mirrors `EventsQuerySchema` in `@localpulse/api-contracts`. DRIFT #1
// (WP-06) removed `offset` entirely — the contract and handler are
// cursor-only.

const EventsListQueryObject = z
  .object({
    city: z.string().trim().min(1).max(120).optional(),
    event_type: z.string().trim().min(1).max(64).optional(),
    genre: z.string().trim().min(1).max(64).optional(),
    venue: z.string().trim().min(1).max(200).optional(),
    query: z.string().trim().max(SEARCH_QUERY_MAX_LENGTH).optional(),
    time_intent: PublicTimeIntentSchema.optional(),
    timezone: z.string().trim().min(1).max(64).optional(),
    limit: z.string().regex(STRICT_UINT_RE).optional(),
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

// Hard ceiling for the no-limit (landing-feed) path that bounds
// memory + bandwidth on a public endpoint. Sized well above any
// realistic city-counts total so the chip = grid invariant holds in
// practice; the cap exists to short-circuit a public caller asking
// for an unbounded fetch.
const LIST_LIMIT_HARD_MAX = 5000;

// `?limit=` is opt-in. Without it the route returns every matching
// row up to `LIST_LIMIT_HARD_MAX` in one response — chip count and
// grid count are then equal by construction within that ceiling. With
// an explicit limit we paginate via cursor.
//
// `?limit=` is clamped to `LIST_LIMIT_MAX` (= `CURSOR_MAX_OFFSET`),
// the value the shared `EventsQuerySchema` advertises. Cursor
// pagination is always advanceable: when `limit > LIST_LIMIT_MAX`,
// the second page's offset would exceed the depth ceiling and
// `next_cursor` would silently come back null even with more rows
// queued. Callers that want everything in one shot should drop
// `?limit=` entirely.
function parseListLimit(raw: string | undefined): number | null {
  if (!raw || !STRICT_UINT_RE.test(raw)) return null;
  const n = Number.parseInt(raw, 10);
  if (!Number.isFinite(n)) return null;
  return Math.max(1, Math.min(LIST_LIMIT_MAX, n));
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

// Shared envelope for both /api/events and /api/events/past — cursor
// validation, page slicing, has_more / next_cursor emission.
//
// `fetchPage` returns rows starting at row 0 of the matching set; the
// (offset, limit) window is sliced locally. Earlier shapes that passed
// `offset` into `fetchPage` AND sliced again double-skipped on filter
// and past paths (which already apply SQL OFFSET).
async function buildListResponse(args: {
  cursor: string | undefined;
  limit: number | null;
  fetchPage: (totalRows: number) => Promise<unknown[]>;
}): Promise<Response> {
  // Validate the cursor regardless of `limit` — a bogus cursor must
  // 422 either way; silent acceptance would mask a client bug.
  const offset = decodeCursor(args.cursor);
  if (offset === null) {
    return new Response(
      JSON.stringify(
        validationError(
          [
            {
              loc: ["query", "cursor"],
              msg: "cursor payload must be a non-negative integer offset",
              type: "value_error.cursor",
            },
          ],
          { detail: "Invalid cursor" },
        ),
      ),
      {
        status: 422,
        headers: { "Content-Type": "application/json; charset=utf-8" },
      },
    );
  }

  if (args.limit === null) {
    // No `?limit=`: fetch up to the hard ceiling and return everything
    // from `offset` on, no cursor emitted. Without a page size we can't
    // advance further.
    const events = await args.fetchPage(LIST_LIMIT_HARD_MAX);
    const page = events.slice(offset);
    return jsonWithCache(
      {
        events: page,
        count: page.length,
        has_more: false,
        next_cursor: null,
      },
      eventsCacheControl(),
    );
  }

  // Explicit `?limit=`: cursor pagination as today.
  const fetchLimit = offset + args.limit + 1;
  const events = await args.fetchPage(fetchLimit);
  const page = events.slice(offset, offset + args.limit);
  const overflowed = events.length > offset + args.limit;
  const nextOffset = offset + args.limit;
  const canEmitCursor = overflowed && nextOffset <= CURSOR_MAX_OFFSET;
  const nextCursor = canEmitCursor ? encodeCursor(nextOffset) : null;
  return jsonWithCache(
    {
      events: page,
      count: page.length,
      has_more: canEmitCursor,
      next_cursor: nextCursor,
    },
    eventsCacheControl(),
  );
}

// ----- Register routes ----------------------------------------------------

export function registerEventRoutes(app: Hono<AppEnv>): void {
  // GET /api/events — landing's upcoming + undated feed. Date predicate
  // matches `FETCH_CITY_COUNTS_QUERY` so the chip totals and the grid
  // never disagree. Past events live behind /api/events/past.
  app.get(
    "/api/events",
    authOptional(),
    validateQuery(EventsListQuerySchema, { hint: EVENTS_LIST_HINT }),
    async (c) => {
      const q = c.get("validatedQuery") as EventsListQuery;
      const limit = parseListLimit(q.limit);
      const windowStart = parseWindowStart(q.window_start);
      // Drop sub-min-length queries before hitting the hybrid search
      // path — matches the POST /api/events/search body normalization
      // so `?query=a` lists events instead of running embedding work.
      const rawQuery = q.query?.trim() ?? "";
      const query =
        rawQuery.length >= SEARCH_QUERY_MIN_LENGTH ? rawQuery : undefined;

      const sql = getPool();
      return buildListResponse({
        cursor: q.cursor,
        limit,
        fetchPage: (totalRows) =>
          searchEvents({
            sql,
            limit: totalRows,
            query,
            time_intent: q.time_intent ?? null,
            city: q.city ?? null,
            event_type: q.event_type ?? null,
            genre: q.genre ?? null,
            venue: q.venue ?? null,
            timezone: q.timezone ?? null,
            ...(windowStart ? { window_start: windowStart } : {}),
          }),
      });
    },
  );

  // GET /api/events/past — past-only feed (most-recent first). Same
  // filter/cursor surface as /api/events; `time_intent`,
  // `window_start`, and `query` are accepted by the schema but ignored
  // — past is already a complete time intent.
  app.get(
    "/api/events/past",
    authOptional(),
    validateQuery(EventsListQuerySchema, { hint: EVENTS_LIST_HINT }),
    async (c) => {
      const q = c.get("validatedQuery") as EventsListQuery;
      const limit = parseListLimit(q.limit);

      const sql = getPool();
      return buildListResponse({
        cursor: q.cursor,
        limit,
        fetchPage: (totalRows) =>
          searchPastEvents({
            sql,
            limit: totalRows,
            city: q.city ?? null,
            event_type: q.event_type ?? null,
            genre: q.genre ?? null,
            venue: q.venue ?? null,
          }),
      });
    },
  );

  // Must precede /api/events/:poster_id so the static prefix wins.
  app.get("/api/events/city-counts", authOptional(), async (c) => {
    const sql = getPool();
    const cities = await getCityCounts({ sql });
    return jsonWithCache({ cities }, eventsCacheControl());
  });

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
      return c.json(
        codedError(
          "Event not found at the requested path — it may be deleted, unpublished, or the slug is stale.",
          "event_not_found",
        ),
        404,
      );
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
      return c.json(
        codedError(
          "Event not found at the requested path — it may be deleted, unpublished, or the slug is stale.",
          "event_not_found",
        ),
        404,
      );
    }
    return jsonWithCache(detail, detailCacheControl(Boolean(user)));
  });
}
