/**
 * Hono router for the public read-only events surface.
 *
 * Endpoints:
 *   GET  /api/events                — structured filter + SQL offset pagination (limit default 50, max 1000).
 *   GET  /api/events/past           — past events feed (most-recent first).
 *   GET  /api/events/city-counts    — per-city upcoming counts.
 *   POST /api/events/batch          — multi-detail lookup (≤100 ids, read-only).
 *   GET  /api/events/by-slug/:slug  — detail by slug (optional city_slug).
 *   GET  /api/events/:poster_id     — detail by poster_id.
 */

import type { Hono } from "hono";
import { z } from "zod";

import {
  BatchEventDetailRequestSchema,
  PublicTimeIntentSchema,
} from "@localpulse/api-contracts";

import type { AppEnv } from "../app/createApp";
import {
  EVENTS_CACHE_MAX_AGE_SECONDS,
  EVENTS_CACHE_SWR_SECONDS,
  LIST_LIMIT_DEFAULT,
  LIST_LIMIT_MAX,
} from "../db/queries/events-constants";
import { getPool } from "../db/pool";
import { validateBody, validateQuery } from "../middleware/validate";
import { parseIsoDateParam } from "../shared/date-filter";
import { codedError } from "../shared/error-responses";
import {
  getCityCounts,
  getEventBySlug,
  getEventDetail,
  getEventsBatch,
  listEvents,
  listPastEvents,
} from "../services/events/read-service";
import { resolveTimezoneName } from "../services/events/time-window";

const eventsCacheControl = (): string =>
  `public, max-age=${EVENTS_CACHE_MAX_AGE_SECONDS}, stale-while-revalidate=${EVENTS_CACHE_SWR_SECONDS}`;

const STRICT_UINT_RE = /^\d+$/;

const EventsListQueryObject = z
  .object({
    city: z.string().trim().min(1).max(120).optional(),
    kind: z.string().trim().min(1).max(64).optional(),
    event_type: z.string().trim().min(1).max(64).optional(),
    free: z.enum(["true", "false"]).optional(),
    date_from: z.string().trim().min(1).max(64).optional(),
    date_to: z.string().trim().min(1).max(64).optional(),
    genre: z.string().trim().min(1).max(64).optional(),
    venue: z.string().trim().min(1).max(200).optional(),
    time_intent: PublicTimeIntentSchema.optional(),
    timezone: z.string().trim().min(1).max(64).optional(),
    window_start: z.string().trim().min(1).max(64).optional(),
    limit: z.string().regex(STRICT_UINT_RE).optional(),
    offset: z.string().regex(STRICT_UINT_RE).optional(),
  })
  .strict();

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
  if (val.date_from && !parseIsoDateParam(val.date_from)) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      path: ["date_from"],
      message: "date_from must be a valid ISO-8601 date or datetime",
    });
  }
  if (val.date_to && !parseIsoDateParam(val.date_to, { inclusiveDateEnd: true })) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      path: ["date_to"],
      message: "date_to must be a valid ISO-8601 date or datetime",
    });
  }
  if (val.window_start && !parseIsoDateParam(val.window_start)) {
    ctx.addIssue({
      code: z.ZodIssueCode.custom,
      path: ["window_start"],
      message: "window_start must be a valid ISO-8601 date or datetime",
    });
  }
  if (val.limit !== undefined) {
    const n = Number.parseInt(val.limit, 10);
    if (!Number.isFinite(n) || n < 1 || n > LIST_LIMIT_MAX) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["limit"],
        message: `limit must be between 1 and ${LIST_LIMIT_MAX}`,
      });
    }
  }
});

type EventsListQuery = z.infer<typeof EventsListQuerySchema>;

const EVENTS_LIST_HINT = `Supported keys: ${Object.keys(EventsListQueryObject.shape).join(", ")}.`;

function parseLimit(raw: string | undefined): number {
  if (!raw) return LIST_LIMIT_DEFAULT;
  const n = Number.parseInt(raw, 10);
  if (!Number.isFinite(n)) return LIST_LIMIT_DEFAULT;
  return Math.max(1, Math.min(LIST_LIMIT_MAX, n));
}

function parseOffset(raw: string | undefined): number {
  if (!raw) return 0;
  const n = Number.parseInt(raw, 10);
  return Number.isFinite(n) && n >= 0 ? n : 0;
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

export function registerEventRoutes(app: Hono<AppEnv>): void {
  // GET /api/events — read-only structured catalog listing.
  app.get(
    "/api/events",
    validateQuery(EventsListQuerySchema, { hint: EVENTS_LIST_HINT }),
    async (c) => {
      const q = c.get("validatedQuery") as EventsListQuery;
      const limit = parseLimit(q.limit);
      const offset = parseOffset(q.offset);
      const windowStart =
        parseIsoDateParam(q.date_from) ?? parseIsoDateParam(q.window_start);
      const windowEnd = parseIsoDateParam(q.date_to, { inclusiveDateEnd: true });
      const eventType = q.kind ?? q.event_type ?? null;
      const free = q.free === "true";

      const sql = getPool();
      const rows = await listEvents({
        sql,
        limit: limit + 1,
        offset,
        city: q.city ?? null,
        event_type: eventType,
        venue: q.venue ?? null,
        genre: q.genre ?? null,
        time_intent: q.time_intent ?? null,
        timezone: q.timezone ?? null,
        window_start: windowStart,
        window_end: windowEnd,
        free,
      });

      const hasMore = rows.length > limit;
      const events = rows.slice(0, limit);
      const nextOffset = hasMore ? offset + limit : null;

      return jsonWithCache(
        {
          events,
          count: events.length,
          has_more: hasMore,
          offset,
          limit,
          next_offset: nextOffset,
        },
        eventsCacheControl(),
      );
    },
  );

  // GET /api/events/past — past-only feed (most-recent first).
  app.get(
    "/api/events/past",
    validateQuery(EventsListQuerySchema, { hint: EVENTS_LIST_HINT }),
    async (c) => {
      const q = c.get("validatedQuery") as EventsListQuery;
      const limit = parseLimit(q.limit);
      const offset = parseOffset(q.offset);
      const eventType = q.kind ?? q.event_type ?? null;
      const free = q.free === "true";

      const sql = getPool();
      const rows = await listPastEvents({
        sql,
        limit: limit + 1,
        offset,
        city: q.city ?? null,
        event_type: eventType,
        venue: q.venue ?? null,
        genre: q.genre ?? null,
        free,
      });

      const hasMore = rows.length > limit;
      const events = rows.slice(0, limit);
      const nextOffset = hasMore ? offset + limit : null;

      return jsonWithCache(
        {
          events,
          count: events.length,
          has_more: hasMore,
          offset,
          limit,
          next_offset: nextOffset,
        },
        eventsCacheControl(),
      );
    },
  );

  app.get("/api/events/city-counts", async () => {
    const sql = getPool();
    const cities = await getCityCounts({ sql });
    return jsonWithCache({ cities }, eventsCacheControl());
  });

  app.post(
    "/api/events/batch",
    validateBody(BatchEventDetailRequestSchema),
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

  app.get("/api/events/by-slug/:event_slug", async (c) => {
    const slug = c.req.param("event_slug");
    const citySlug = new URL(c.req.url).searchParams.get("city_slug");

    const sql = getPool();
    const detail = await getEventBySlug({
      sql,
      city_slug: citySlug,
      event_slug: slug,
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
    return jsonWithCache(detail, eventsCacheControl());
  });

  app.get("/api/events/:poster_id", async (c) => {
    const posterId = c.req.param("poster_id");

    const sql = getPool();
    const detail = await getEventDetail({
      sql,
      poster_id: posterId,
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
    return jsonWithCache(detail, eventsCacheControl());
  });
}
