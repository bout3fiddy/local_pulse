/**
 * Draft CRUD routes — list, get, create, patch, delete.
 *
 * Endpoints:
 *   - `GET    /api/drafts?status=...`
 *   - `GET    /api/drafts/{draftId}`
 *   - `POST   /api/drafts`
 *   - `PATCH  /api/drafts/{draftId}`
 *   - `DELETE /api/drafts/{draftId}`
 *
 * DELETE runs a single SQL transaction that:
 *   1. Reads the draft's media paths.
 *   2. Cascades `poster_draft_media` + deletes the `poster_drafts` row.
 *   3. If metadata references an unpublished poster shell, removes it.
 * Storage deletes are best-effort and run AFTER commit so a 5xx from R2
 * never rolls back a successful DB delete.
 */

import type { Hono } from "hono";
import { z } from "zod";

import {
  DraftInputSchema,
  DraftStatusSchema,
  normalizeEntities,
} from "@localpulse/api-contracts";

import type { AppEnv } from "../../app/createApp";
import type { Sql } from "postgres";
import type { AsyncStorageClient } from "../../storage/async";
import { authRequired } from "../../middleware/auth";
import { validateBody } from "../../middleware/validate";
import {
  hasDuplicateNaturalKeys,
  hasEmptyIdentity,
} from "../edit/entities";
import { AuthErrorMessages } from "../../shared/error-messages";
import {
  simpleError,
  structuredError,
  validationError,
} from "../../shared/error-responses";

function draftNotFound(draftId: string): ReturnType<typeof structuredError> {
  return structuredError(
    "draft_not_found",
    { draft_id: draftId },
    `Draft ${draftId} not found — it may be deleted or owned by a different account. Run \`localpulse drafts list --json\` to see available drafts.`,
  );
}
import { isUuid } from "../../shared/uuid";
import {
  deleteDraftInTransaction,
  findActiveDraftByPosterSha,
  getDraftById,
  insertDraft,
  listDraftsByUser,
  updateDraft,
} from "../../db/queries/drafts";
import {
  serializeDraftBase,
  serializeDraftRowWithPrimaryMedia,
} from "../../services/drafts/serializer";

const PG_UNIQUE_VIOLATION = "23505";

/** postgres.js surfaces the PG error code as `.code` on the thrown error. */
function isUniqueViolation(err: unknown): boolean {
  return (
    typeof err === "object" &&
    err !== null &&
    "code" in err &&
    (err as { code?: string }).code === PG_UNIQUE_VIOLATION
  );
}

export interface DraftsRouteDeps {
  readonly sql: Sql;
  readonly storage: AsyncStorageClient;
  readonly draftsBucket: string;
}

const QuerySchema = z.object({
  status: DraftStatusSchema.optional(),
});

export function registerDraftCrudRoutes(
  app: Hono<AppEnv>,
  deps: DraftsRouteDeps,
): void {
  // -------------------------------------------------------------------- list
  app.get("/api/drafts", authRequired(), async (c) => {
    const user = c.get("user");
    if (!user) return c.json(simpleError(AuthErrorMessages.NOT_AUTHENTICATED), 401);

    const qs = Object.fromEntries(new URL(c.req.url).searchParams.entries());
    const parsed = QuerySchema.safeParse(qs);
    if (!parsed.success) {
      return c.json(validationError(parsed.error.issues), 422);
    }

    const rows = await listDraftsByUser(deps.sql, user.email, parsed.data.status);
    const payload = await Promise.all(
      rows.map((row) =>
        serializeDraftRowWithPrimaryMedia(
          { storage: deps.storage, bucket: deps.draftsBucket },
          row,
        ),
      ),
    );
    return c.json(payload);
  });

  // --------------------------------------------------------------------- get
  app.get("/api/drafts/:draftId", authRequired(), async (c) => {
    const user = c.get("user");
    if (!user) return c.json(simpleError(AuthErrorMessages.NOT_AUTHENTICATED), 401);

    const draftId = c.req.param("draftId");
    if (!isUuid(draftId)) return c.json(draftNotFound(draftId), 404);
    const row = await getDraftById(deps.sql, draftId, user.email);
    if (!row) return c.json(draftNotFound(draftId), 404);

    const payload = await serializeDraftRowWithPrimaryMedia(
      { storage: deps.storage, bucket: deps.draftsBucket },
      row,
    );
    return c.json(payload);
  });

  // ------------------------------------------------------------------ create
  app.post(
    "/api/drafts",
    authRequired(),
    validateBody(DraftInputSchema),
    async (c) => {
      const user = c.get("user");
      if (!user) return c.json(simpleError(AuthErrorMessages.NOT_AUTHENTICATED), 401);
      const body = c.get("validatedBody") as z.infer<typeof DraftInputSchema>;

      // Fix 5: if caller passed a poster sha and we already have an
      // active draft for this (user, sha) pair, return that draft with
      // `collision: "existing"` instead of inserting a duplicate row.
      // Client re-uses the existing draft id for subsequent media
      // uploads / PATCHes.
      const sha = body.primary_poster_sha256 ?? null;
      if (sha) {
        const existing = await findActiveDraftByPosterSha(deps.sql, user.email, sha);
        if (existing) {
          return c.json({
            draft: serializeDraftBase(existing),
            collision: "existing" as const,
          });
        }
      }

      let row: Awaited<ReturnType<typeof insertDraft>>;
      try {
        row = await insertDraft(deps.sql, {
          userEmail: user.email,
          urls: body.urls ?? [],
          ticketUrl: body.ticket_url ?? null,
          locationHint: body.location_hint ?? null,
          extraContext: body.extra_context ?? null,
          status: body.status ?? "uploading",
          errorMessage: body.error_message ?? null,
          metadata: body.metadata ?? null,
          eventData: (body.event_data as Record<string, unknown> | null) ?? null,
          primaryPosterSha256: sha,
        });
      } catch (err) {
        // Concurrent POSTs with the same (user, sha) can both miss the
        // `findActiveDraftByPosterSha` read above and then race on the
        // partial unique index. One loses with a `23505` unique
        // violation. Recover by returning the collision envelope for
        // the winner's row instead of 500-ing the retry/double-submit.
        if (sha && isUniqueViolation(err)) {
          const existing = await findActiveDraftByPosterSha(deps.sql, user.email, sha);
          if (existing) {
            return c.json({
              draft: serializeDraftBase(existing),
              collision: "existing" as const,
            });
          }
        }
        throw err;
      }
      if (!row) {
        return c.json(
          simpleError(
            "Could not insert draft row — DB write returned no row (constraint or transient connection failure). Retry safe in 30s; the draft was not created.",
          ),
          500,
        );
      }
      return c.json(serializeDraftBase(row));
    },
  );

  // ------------------------------------------------------------------- patch
  app.patch(
    "/api/drafts/:draftId",
    authRequired(),
    validateBody(DraftInputSchema),
    async (c) => {
      const user = c.get("user");
      if (!user) return c.json(simpleError(AuthErrorMessages.NOT_AUTHENTICATED), 401);
      const draftId = c.req.param("draftId");
      if (!isUuid(draftId)) return c.json(draftNotFound(draftId), 404);
      const body = c.get("validatedBody") as z.infer<typeof DraftInputSchema>;

      // Reject "no fields" as 400 — an empty body is user error, not an
      // idempotent no-op.
      if (Object.keys(body).length === 0) {
        return c.json(
          simpleError(
            "PATCH body has no fields. Pass at least one of: `urls`, `ticket_url`, `location_hint`, `extra_context`, `status`, `error_message`, `metadata`, `event_data`. Did you mean `POST /api/drafts/:id/media` for media changes?",
          ),
          400,
        );
      }

      // Normalize server-side so all write paths agree on the canonical shape.
      // Re-check the identity invariants after normalization — `EntityDraftSchema.min(1)`
      // runs before the normalizer's `.trim()`, so `"   "` slips past validation
      // and collapses to `""`. Persisting that in a draft produces a deferred
      // `invalid_event_data` failure at publish time; rejecting here matches
      // the published POST/PUT paths and fails fast.
      if (body.event_data?.entities) {
        const normalized = normalizeEntities(body.event_data.entities);
        if (normalized.some(hasEmptyIdentity)) {
          return c.json(
            simpleError(
              "Every entity must have a non-empty `name` and `entity_type` after trim. Free-form values are allowed but they must be non-empty strings.",
            ),
            400,
          );
        }
        if (hasDuplicateNaturalKeys(normalized)) {
          return c.json(
            simpleError(
              "Duplicate entities — two entries collide on (name, entity_type) after case/whitespace normalization. Each entity must be distinct on that pair.",
            ),
            400,
          );
        }
        body.event_data.entities = normalized;
      }

      const row = await updateDraft(deps.sql, {
        draftId,
        userEmail: user.email,
        urls: body.urls,
        ticketUrl: body.ticket_url,
        locationHint: body.location_hint,
        extraContext: body.extra_context,
        status: body.status,
        errorMessage: body.error_message,
        metadata: body.metadata,
        eventData: body.event_data as Record<string, unknown> | null | undefined,
      });
      if (!row) return c.json(draftNotFound(draftId), 404);
      return c.json(serializeDraftBase(row));
    },
  );

  // ------------------------------------------------------------------ delete
  app.delete("/api/drafts/:draftId", authRequired(), async (c) => {
    const user = c.get("user");
    if (!user) return c.json(simpleError(AuthErrorMessages.NOT_AUTHENTICATED), 401);

    const draftId = c.req.param("draftId");
    if (!isUuid(draftId)) return c.json(draftNotFound(draftId), 404);
    const plan = await deleteDraftInTransaction(
      deps.sql,
      draftId,
      user.email,
    );
    if (!plan) return c.json(draftNotFound(draftId), 404);

    // Post-commit best-effort storage cleanup. Failures are logged and
    // swallowed — the DB is already consistent.
    const cleanups = plan.mediaPaths.map((path) =>
      deps.storage.deleteObject(deps.draftsBucket, path).catch((err: unknown) => {
        console.warn(
          `[drafts] Failed to delete draft media ${path}:`,
          err,
        );
      }),
    );
    await Promise.all(cleanups);

    return c.json({ status: "success", draft_id: String(draftId) });
  });
}
