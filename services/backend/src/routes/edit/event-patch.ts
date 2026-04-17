/**
 * `PATCH /api/events/{id}` — structured partial update.
 *
 * Flow (mirrors `edit_routes.py::patch_event`):
 *   1. Auth + ownership gate.
 *   2. Load poster metadata; require status in PUBLISHABLE_STATUSES.
 *   3. Zod-validate body → collect provided fields.
 *   4. Derive `event_datetime` / `event_datetimes` from ranges if present.
 *   5. In a transaction:
 *        a. UPDATE events (scalar + array + JSONB fields).
 *        b. UPDATE posters (ticketing_url + chained jsonb_set on search_blob).
 *   6. (Optional) trigger embedding recompute — deferred to WP-10 since
 *       `safe_compute_and_store_embedding` lives on the publish path.
 *   7. Return refreshed event detail via `getEventDetail`.
 */

import type { Hono } from "hono";
import { z } from "zod";

import type { AppEnv } from "../../app/createApp";
import { getPool } from "../../db/pool";
import { authRequired } from "../../middleware/auth";
import { validateBody } from "../../middleware/validate";
import { EventPatchSchema } from "@localpulse/api-contracts";
import { PUBLISHABLE_STATUSES } from "../../services/edit/ownership";
import { coerceEventDatetimes } from "../../services/edit/event-datetimes";
import {
  buildSearchBlobUpdate,
  parseSearchBlob,
} from "../../services/edit/search-blob-adapter";
import { getEventDetail } from "../../services/events/read-service";
import { simpleError } from "../../shared/error-responses";
import { requirePosterOwner } from "./ownership";

// ---------------------------------------------------------------------------
// Body schema — augment the contract with Python's extra semantic checks
// ---------------------------------------------------------------------------

const ALLOWED_URL_SCHEMES = new Set(["http:", "https:"]);

const EventPatchBodySchema = EventPatchSchema.superRefine((val, ctx) => {
  if (typeof val.ticketing_url === "string" && val.ticketing_url.trim()) {
    const trimmed = val.ticketing_url.trim();
    try {
      const url = new URL(trimmed);
      if (!ALLOWED_URL_SCHEMES.has(url.protocol)) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ["ticketing_url"],
          message: `Invalid ticketing URL: scheme '${url.protocol.replace(
            ":",
            "",
          )}' not allowed. Only http/https permitted.`,
        });
      }
    } catch {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["ticketing_url"],
        message: "Invalid ticketing URL",
      });
    }
  }

  // Python `validate_event_datetime` — must include a timezone.
  if (typeof val.event_datetime === "string" && val.event_datetime) {
    if (!hasTimezone(val.event_datetime)) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["event_datetime"],
        message: "event_datetime must include timezone information",
      });
    }
  }
  if (Array.isArray(val.event_datetimes)) {
    val.event_datetimes.forEach((v, i) => {
      if (v && !hasTimezone(v)) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ["event_datetimes", i],
          message: `event_datetimes[${i}] must include timezone information`,
        });
      }
    });
  }
});

function hasTimezone(iso: string): boolean {
  return /[Zz]|[+-]\d\d:\d\d$/.test(iso);
}

type EventPatchBody = z.infer<typeof EventPatchBodySchema>;

// ---------------------------------------------------------------------------
// Column partitioning
// ---------------------------------------------------------------------------

const EVENT_SCALAR_COLS = [
  "title",
  "description",
  "event_datetime",
  "event_datetimes",
  "is_cancelled",
  "is_sold_out",
  "is_postponed",
  "lineup_text",
] as const;

const EVENT_ARRAY_COLS = [
  "description_paragraphs",
  "performers",
  "tags",
] as const;

const EVENT_JSON_COLS = ["embed_urls", "pricing", "event_datetime_ranges"] as const;

const EVENT_CAST_MAP: Readonly<Record<string, string>> = {
  event_datetime: "::timestamptz",
  event_datetimes: "::timestamptz[]",
};

const POSTER_DIRECT_COL_MAP: Readonly<Record<string, string>> = {
  ticketing_url: "ticketing_url",
};

// ---------------------------------------------------------------------------
// Handler
// ---------------------------------------------------------------------------

export function registerEventPatchRoute(app: Hono<AppEnv>): void {
  app.patch(
    "/api/events/:posterId",
    authRequired(),
    validateBody(EventPatchBodySchema),
    async (c) => {
      const user = c.get("user");
      if (!user) return c.json(simpleError("Not authenticated"), 401);
      const posterId = c.req.param("posterId");

      const owned = await requirePosterOwner(c, posterId, user.email);
      if (!owned.ok) return owned.response;
      const poster = owned.row;
      if (
        poster.status &&
        !PUBLISHABLE_STATUSES.includes(poster.status as "compiled" | "enriched")
      ) {
        return c.json(simpleError("Poster is not ready for editing"), 409);
      }

      const sql = getPool();

      const body = c.get("validatedBody") as EventPatchBody;
      const patch = materializePatch(body);

      if (typeof patch.title === "string" && !patch.title.trim()) {
        return c.json(simpleError("Title cannot be blank"), 400);
      }
      if (patch.event_datetime === "") patch.event_datetime = null;

      derivePatchDatetimes(patch);

      if (Object.keys(patch).length === 0) {
        return c.json(simpleError("No fields to update"), 400);
      }

      try {
        await sql.begin(async (tx) => {
          // 1) UPDATE events
          const eventsStmt = buildEventsUpdateStatement(patch);
          if (eventsStmt) {
            await tx.unsafe(eventsStmt.text, [
              ...eventsStmt.params,
              posterId,
            ] as unknown as never[]);
          }

          // 2) UPDATE posters (+ chained search_blob jsonb_set)
          const currentBlob = parseSearchBlob(poster.search_blob);
          const posterStmt = buildPostersUpdateStatement({
            patch,
            userEmail: user.email,
            posterId,
            currentBlob,
          });
          await tx.unsafe(posterStmt.text, posterStmt.params as unknown as never[]);
        });
      } catch (err) {
        console.error("Failed to patch event", err);
        return c.json(simpleError("Failed to update event"), 500);
      }

      // Return refreshed detail, matching Python.
      const detail = await getEventDetail({
        sql,
        poster_id: posterId,
        owner_email: user.email,
      });
      if (!detail) {
        return c.json({ status: "success", poster_id: posterId });
      }
      return c.json(detail);
    },
  );
}

// ---------------------------------------------------------------------------
// Helpers (exported for tests)
// ---------------------------------------------------------------------------

/**
 * Drop `undefined` fields from the validated body so downstream code can
 * treat `in patch` as "was provided" (Python's `model_dump(exclude_unset=True)`
 * equivalent). `null` is preserved as an explicit clear.
 */
export function materializePatch(
  body: Record<string, unknown>,
): Record<string, unknown> {
  const out: Record<string, unknown> = {};
  for (const [k, v] of Object.entries(body)) {
    if (v === undefined) continue;
    out[k] = v;
  }
  return out;
}

/**
 * Fold `event_datetime_ranges` / `event_datetimes` into
 * `event_datetime` + `event_datetimes` scalars. Mirrors the Python
 * precedence: ranges win, then list, then scalar.
 */
export function derivePatchDatetimes(patch: Record<string, unknown>): void {
  if (Object.prototype.hasOwnProperty.call(patch, "event_datetime_ranges")) {
    const ranges = (patch.event_datetime_ranges ?? []) as readonly Record<
      string,
      unknown
    >[];
    const starts: string[] = [];
    for (const r of ranges) {
      const s = (r as { start?: unknown }).start;
      if (typeof s === "string" && s) starts.push(s);
    }
    patch.event_datetimes = starts.length > 0 ? starts : null;
    patch.event_datetime = starts[0] ?? null;
    return;
  }
  if (Object.prototype.hasOwnProperty.call(patch, "event_datetimes")) {
    const list = (patch.event_datetimes ?? []) as readonly unknown[];
    patch.event_datetime = (list[0] as string | undefined) ?? null;
  }
}

export interface BuiltStatement {
  readonly text: string;
  readonly params: readonly unknown[];
}

/**
 * Produce the `UPDATE events SET ... WHERE poster_id = $N` statement.
 * Returns `null` when the patch touches no event columns.
 *
 * The caller appends `posterId` as the final parameter before executing.
 */
export function buildEventsUpdateStatement(
  patch: Record<string, unknown>,
): BuiltStatement | null {
  const scalar: Record<string, unknown> = {};
  for (const k of EVENT_SCALAR_COLS) {
    if (Object.prototype.hasOwnProperty.call(patch, k)) {
      scalar[k] = patch[k];
    }
  }
  const array: Record<string, unknown> = {};
  for (const k of EVENT_ARRAY_COLS) {
    if (Object.prototype.hasOwnProperty.call(patch, k)) {
      array[k] = patch[k];
    }
  }
  const json: Record<string, unknown> = {};
  for (const k of EVENT_JSON_COLS) {
    if (Object.prototype.hasOwnProperty.call(patch, k)) {
      json[k] = patch[k];
    }
  }

  const coerced = coerceEventDatetimes(scalar);
  const all: Record<string, unknown> = { ...coerced, ...array, ...json };
  const keys = Object.keys(all);
  if (keys.length === 0) return null;

  const sets: string[] = [];
  const params: unknown[] = [];
  keys.forEach((col, idx) => {
    const i = idx + 1;
    if (col in json) {
      sets.push(`${col} = $${i}::jsonb`);
      params.push(JSON.stringify(json[col] ?? null));
    } else if (col in EVENT_CAST_MAP) {
      sets.push(`${col} = $${i}${EVENT_CAST_MAP[col]}`);
      params.push(all[col]);
    } else {
      sets.push(`${col} = $${i}`);
      params.push(all[col]);
    }
  });
  const where = `$${keys.length + 1}`;
  return {
    text: `UPDATE events SET ${sets.join(", ")} WHERE poster_id = ${where}`,
    params,
  };
}

/**
 * Build the `UPDATE posters SET ...` statement including chained
 * `jsonb_set` calls. Mirrors the inline Python implementation.
 */
export function buildPostersUpdateStatement(args: {
  readonly patch: Record<string, unknown>;
  readonly userEmail: string;
  readonly posterId: string;
  readonly currentBlob: Record<string, unknown> | null;
}): BuiltStatement {
  const sets: string[] = ["last_edited_by = $1", "last_edited_at = NOW()"];
  const params: unknown[] = [args.userEmail];
  let pidx = 2;

  for (const [key, col] of Object.entries(POSTER_DIRECT_COL_MAP)) {
    if (Object.prototype.hasOwnProperty.call(args.patch, key)) {
      sets.push(`${col} = $${pidx}`);
      params.push(args.patch[key]);
      pidx += 1;
    }
  }

  const blobPlan = buildSearchBlobUpdate({
    currentBlob: args.currentBlob,
    partial: args.patch,
    startIndex: pidx,
  });
  if (blobPlan.hasPatches) {
    sets.push(blobPlan.sqlFragment);
    params.push(...blobPlan.params);
    pidx = blobPlan.nextIndex;
  }

  params.push(args.posterId);
  const text = `UPDATE posters SET ${sets.join(", ")} WHERE poster_id = $${pidx}`;
  return { text, params };
}
