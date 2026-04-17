/**
 * Hono router for the public events read surface.
 *
 * Ports `src/local_pulse/public_runtime/api/event_routes.py`:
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
import { validateBody } from "../middleware/validate";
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

const SEARCH_TIME_INTENT = ["today", "weekend", "upcoming"] as const;

const SearchBodySchema = z
  .object({
    query: z.string().trim().max(SEARCH_QUERY_MAX_LENGTH).optional().default(""),
    time_intent: z.enum(SEARCH_TIME_INTENT).nullish(),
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

// Python parity: `BatchEventsRequest.poster_ids` is `list[str]` with no
// UUID format validation. Non-UUIDs are forwarded to the DB and fall out
// of the response as missing ids — not a 4xx error.
const BatchBodySchema = z.object({
  poster_ids: z.array(z.string()).min(1).max(10),
});

// ----- Helpers ------------------------------------------------------------

function clampListLimit(raw: string | undefined): number {
  const fallback = 50;
  if (!raw) return fallback;
  const n = Number.parseInt(raw, 10);
  if (!Number.isFinite(n)) return fallback;
  return Math.max(1, Math.min(100, n));
}

function clampOffset(raw: string | undefined): number {
  if (!raw) return 0;
  const n = Number.parseInt(raw, 10);
  if (!Number.isFinite(n) || n < 0) return 0;
  return n;
}

function parseWindowStart(raw: string | undefined): Date | null {
  if (!raw) return null;
  const d = new Date(raw);
  return Number.isNaN(d.getTime()) ? null : d;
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
  app.get("/api/events", authOptional(), async (c) => {
    const qs = new URL(c.req.url).searchParams;
    const city = qs.get("city") ?? undefined;
    const eventType = qs.get("event_type") ?? undefined;
    const genre = qs.get("genre") ?? undefined;
    const venue = qs.get("venue") ?? undefined;
    const limit = clampListLimit(qs.get("limit") ?? undefined);
    const offset = clampOffset(qs.get("offset") ?? undefined);
    const windowStart = parseWindowStart(qs.get("window_start") ?? undefined);

    const sql = getPool();
    // Fetch limit + 1 to detect pagination.
    const events = await searchEvents({
      sql,
      limit: limit + 1,
      offset,
      city: city ?? null,
      event_type: eventType ?? null,
      genre: genre ?? null,
      venue: venue ?? null,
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
      return c.json({ detail: "Event not found" }, 404);
    }
    return jsonWithCache(detail, detailCacheControl(Boolean(user)));
  });

  // GET /api/events/{poster_id} — detail by id.
  //
  // Python parity: `event_routes.py` passes the raw string through to
  // the DB and relies on a null detail for 404. No pre-validation here
  // so non-UUID input behaves identically across backends.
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
      return c.json({ detail: "Event not found" }, 404);
    }
    return jsonWithCache(detail, detailCacheControl(Boolean(user)));
  });
}
