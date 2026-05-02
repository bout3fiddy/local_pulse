/**
 * `PATCH /api/events/{id}` — structured partial update.
 *
 * Flow:
 *   1. Auth + ownership gate.
 *   2. Load poster metadata; require status in PUBLISHABLE_STATUSES.
 *   3. Zod-validate body → collect provided fields.
 *   4. Derive `event_datetime` / `event_datetimes` from ranges if present.
 *   5. In a transaction:
 *        a. UPDATE events (scalar + array + JSONB fields).
 *        b. UPDATE posters (ticketing_url + chained jsonb_set on search_blob).
 *   6. Embedding recompute lives on the publish path — not rerun here.
 *   7. Return refreshed event detail via `getEventDetail`.
 */

import type { Context, Hono } from "hono";
import { z } from "zod";

import type { AppEnv } from "../../app/createApp";
import { getPool } from "../../db/pool";
import {
  fetchEntitiesOrdered,
  fetchEventPerformers,
} from "../../db/queries/edit";
import { authRequired } from "../../middleware/auth";
import { validateBody } from "../../middleware/validate";
import {
  EVENT_FIELD_REGISTRY,
  EventPatchSchema,
  partitionByStorage,
} from "@localpulse/api-contracts";
import { isPublishableStatus } from "../../services/edit/ownership";
import { coerceEventDatetimes } from "../../services/edit/event-datetimes";
import {
  buildSearchBlobUpdate,
  parseSearchBlob,
} from "../../services/edit/search-blob-adapter";
import { getEventDetail } from "../../services/events/read-service";
import { AuthErrorMessages } from "../../shared/error-messages";
import { posterNotEditableState } from "../../shared/error-builders";
import { codedError, simpleError } from "../../shared/error-responses";
import { requirePosterOwner } from "./ownership";

// ---------------------------------------------------------------------------
// Body schema — augment the contract with semantic checks beyond shape
// ---------------------------------------------------------------------------

const ALLOWED_URL_SCHEMES = new Set(["http:", "https:"]);

export const EventPatchBodySchema = EventPatchSchema.superRefine((val, ctx) => {
  if (typeof val.ticketing_url === "string" && val.ticketing_url.trim()) {
    const trimmed = val.ticketing_url.trim();
    try {
      const url = new URL(trimmed);
      if (!ALLOWED_URL_SCHEMES.has(url.protocol)) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ["ticketing_url"],
          message: `\`ticketing_url\` scheme "${url.protocol.replace(
            ":",
            "",
          )}" not allowed — only http/https permitted (got: "${trimmed}").`,
        });
      }
    } catch {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["ticketing_url"],
        message: `\`ticketing_url\` is not a parseable URL (got: "${trimmed}"). Provide a full https:// URL or omit the field.`,
      });
    }
  }

  // event_datetime must be a full ISO-8601 string with timezone that
  // represents a real calendar instant. Lenient `new Date(raw)`
  // normalizes impossible dates (`2026-02-30T12:00:00Z` → March 2) and
  // truly garbage strings, both of which would silently mutate or
  // clear the stored event time in the PATCH path.
  if (typeof val.event_datetime === "string" && val.event_datetime) {
    if (!hasTimezone(val.event_datetime)) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["event_datetime"],
        message: `\`event_datetime\` must include timezone information (got: "${val.event_datetime}"). Use the form "2026-05-15T22:00:00+02:00" or "...Z".`,
      });
    } else if (!isValidIsoDatetimeWithTz(val.event_datetime)) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["event_datetime"],
        message: `\`event_datetime\` is not a valid ISO-8601 datetime (got: "${val.event_datetime}"). Check the date is calendar-real (no Feb 30) and time fields are in range.`,
      });
    }
  }
  if (Array.isArray(val.event_datetimes)) {
    val.event_datetimes.forEach((v, i) => {
      if (!v) return;
      if (!hasTimezone(v)) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ["event_datetimes", i],
          message: `\`event_datetimes[${i}]\` must include timezone information (got: "${v}"). Use the form "2026-05-15T22:00:00+02:00" or "...Z".`,
        });
      } else if (!isValidIsoDatetimeWithTz(v)) {
        ctx.addIssue({
          code: z.ZodIssueCode.custom,
          path: ["event_datetimes", i],
          message: `\`event_datetimes[${i}]\` is not a valid ISO-8601 datetime (got: "${v}"). Check the date is calendar-real and time fields are in range.`,
        });
      }
    });
  }
});

function hasTimezone(iso: string): boolean {
  return /[Zz]|[+-]\d\d:\d\d$/.test(iso);
}

const ISO_DATETIME_WITH_TZ_STRICT =
  /^(\d{4})-(\d{2})-(\d{2})[T ](\d{2}):(\d{2})(?::(\d{2})(?:\.\d+)?)?(Z|[+-]\d{2}:?\d{2})$/;

/**
 * Strict ISO-8601 datetime validator shared by event_datetime and
 * event_datetimes. Rejects time-field overflow (24:00, :60) and
 * calendar-impossible dates (`2026-02-30`, `2026-02-29` in a non-leap
 * year) regardless of the timezone offset — calendar validity is
 * timezone-independent.
 */
function isValidIsoDatetimeWithTz(raw: string): boolean {
  const match = ISO_DATETIME_WITH_TZ_STRICT.exec(raw);
  if (!match) return false;
  const [, yStr, moStr, dStr, hStr, miStr, sStr] = match;
  const y = Number.parseInt(yStr, 10);
  const mo = Number.parseInt(moStr, 10);
  const d = Number.parseInt(dStr, 10);
  const h = Number.parseInt(hStr, 10);
  const mi = Number.parseInt(miStr, 10);
  const s = sStr === undefined ? 0 : Number.parseInt(sStr, 10);
  if (mo < 1 || mo > 12 || d < 1 || d > 31) return false;
  if (h > 23 || mi > 59 || s > 59) return false;
  const check = new Date(Date.UTC(y, mo - 1, d));
  if (
    check.getUTCFullYear() !== y ||
    check.getUTCMonth() + 1 !== mo ||
    check.getUTCDate() !== d
  ) {
    return false;
  }
  return !Number.isNaN(new Date(raw).getTime());
}

type EventPatchBody = z.infer<typeof EventPatchBodySchema>;

// Column partitioning — derived from `EVENT_FIELD_REGISTRY`. Adding a new
// editable event field is one registry entry; the scalar / array / jsonb /
// cast / poster-direct maps follow automatically.
const {
  scalarCols: EVENT_SCALAR_COLS,
  arrayCols: EVENT_ARRAY_COLS,
  jsonbCols: EVENT_JSON_COLS,
  casts: EVENT_CAST_MAP,
  posterDirect: POSTER_DIRECT_COL_MAP,
} = partitionByStorage(EVENT_FIELD_REGISTRY);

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
      if (!user) return c.json(codedError(AuthErrorMessages.NOT_AUTHENTICATED, "auth_token_invalid"), 401);
      const posterId = c.req.param("posterId");

      const owned = await requirePosterOwner(c, posterId, user.email);
      if (!owned.ok) return owned.response;
      const poster = owned.row;
      if (poster.status && !isPublishableStatus(poster.status)) {
        return c.json(posterNotEditableState(posterId, poster.status), 409);
      }

      const sql = getPool();

      const body = c.get("validatedBody") as EventPatchBody;
      const patch = materializePatch(body);

      if (typeof patch.title === "string" && !patch.title.trim()) {
        return c.json(
          simpleError(
            "`title` cannot be blank or whitespace-only. Provide a non-empty title, or omit the field to keep the current value.",
          ),
          400,
        );
      }
      if (patch.event_datetime === "") patch.event_datetime = null;

      derivePatchDatetimes(patch);

      if (Object.keys(patch).length === 0) {
        return c.json(
          simpleError(
            "PATCH body has no editable fields after coercion. Pass at least one field from `EVENT_FIELD_REGISTRY` (see `/api/cli/events/:id/editable` for allowed keys). Did you mean `PUT /api/events/:id/entities` for entity changes?",
          ),
          400,
        );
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

          // 2) UPDATE posters (+ chained search_blob jsonb_set).
          // Fetch post-write performers + entities inside the tx so the
          // search-blob projection sees the state the events row just
          // committed to, and concurrent entity mutations serialize.
          const currentBlob = parseSearchBlob(poster.search_blob);
          const [currentPerformers, entities] = await Promise.all([
            fetchEventPerformers(tx, posterId),
            fetchEntitiesOrdered(tx, posterId),
          ]);
          const posterStmt = buildPostersUpdateStatement({
            patch,
            userEmail: user.email,
            posterId,
            currentBlob,
            currentPerformers,
            entities,
          });
          await tx.unsafe(posterStmt.text, posterStmt.params as unknown as never[]);
        });
      } catch (err) {
        console.error("Failed to patch event", err);
        return classifyEventPatchError(c, err, posterId);
      }

      // Return refreshed detail after the UPDATE.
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
 * Classify postgres errors from the patch transaction. Permanent
 * constraint violations route to 422 (`constraint_violation`) so
 * workers fix the input rather than retrying; connection-class
 * errors stay 500 + retry.
 */
/** SQLSTATE classes handled as permanent input errors:
 *  - `22xxx` data exceptions (numeric out of range, datetime format, etc.)
 *  - `23xxx` integrity constraint violations (unique, FK, check, not-null,
 *    exclusion, restrict). The full class is treated as non-retryable so
 *    less-common codes (e.g. `23P01` exclusion violations) don't fall
 *    through to the 500 retry path.
 */
function isPgInputErrorCode(code: string): boolean {
  return code.startsWith("22") || code.startsWith("23");
}

export function classifyEventPatchError(
  c: Context<AppEnv>,
  err: unknown,
  posterId: string,
): Response {
  const pg = readPostgresError(err);
  if (pg && isPgInputErrorCode(pg.code)) {
    return c.json(
      {
        detail: `Could not apply event patch for poster ${posterId} — DB rejected the patch as a permanent constraint violation (${pg.code}${pg.constraint ? ` ${pg.constraint}` : ""}). Fix the input and resubmit; retry without changes will fail identically.`,
        code: "constraint_violation",
        validation_issues: [
          {
            field: pgConstraintField(pg),
            message: pg.detail ?? pg.message ?? "constraint violation",
            type: pg.code,
            constraint: pg.constraint ?? null,
          },
        ],
      },
      422,
    );
  }
  return c.json(
    simpleError(
      `Could not apply event patch for poster ${posterId} — DB transaction failed (likely a transient connection error). Retry safe in 30s; the event was not modified.`,
    ),
    500,
  );
}

function readPostgresError(
  err: unknown,
): { code: string; constraint?: string; detail?: string; message?: string } | null {
  if (!err || typeof err !== "object") return null;
  const e = err as Record<string, unknown>;
  if (typeof e.code !== "string") return null;
  return {
    code: e.code,
    constraint: typeof e.constraint === "string" ? e.constraint : undefined,
    detail: typeof e.detail === "string" ? e.detail : undefined,
    message: typeof e.message === "string" ? e.message : undefined,
  };
}

function pgConstraintField(pg: { constraint?: string }): string {
  // Best-effort field hint from the constraint name. `events_<col>_*` is
  // the convention; trim prefix so workers see the field, not the index.
  if (!pg.constraint) return "(unknown)";
  const trimmed = pg.constraint.replace(/^(events_|posters_|entities_)/i, "");
  const beforeSuffix = trimmed.replace(/(_check|_key|_fkey|_idx)$/i, "");
  return beforeSuffix || pg.constraint;
}

/**
 * Drop `undefined` fields from the validated body so downstream code can
 * treat `in patch` as "was provided". `null` is preserved as an explicit
 * clear.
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
 * `event_datetime` + `event_datetimes` scalars. Precedence: ranges win,
 * then list, then scalar.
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
      // See `services/publish/search-blob.ts` for the postgres.js jsonb footgun.
      sets.push(`${col} = $${i}::jsonb`);
      params.push(json[col] ?? null);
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
 * `jsonb_set` calls.
 *
 * `currentPerformers` + `entities` are the canonical DB state the
 * `search_blob` projection needs to rebuild `artists`/`participants`
 * whenever `performers` is touched by the patch. Callers fetch both
 * inside the same transaction that runs the UPDATE.
 */
export function buildPostersUpdateStatement(args: {
  readonly patch: Record<string, unknown>;
  readonly userEmail: string;
  readonly posterId: string;
  readonly currentBlob: Record<string, unknown> | null;
  readonly currentPerformers: readonly string[];
  readonly entities: readonly { name: string; entity_type: string }[];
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
    currentPerformers: args.currentPerformers,
    entities: args.entities,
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
