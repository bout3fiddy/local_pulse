/**
 * Entity CRUD on published events.
 *
 * Ports:
 *   - POST   /api/events/{posterId}/entities            — create or upsert.
 *   - PUT    /api/events/{posterId}/entities            — bulk replace.
 *   - PATCH  /api/events/{posterId}/entities/{entityId} — partial update.
 *   - DELETE /api/events/{posterId}/entities/{entityId} — remove.
 *
 * After every mutation the handler calls `rebuildEntitySearchFields` so the
 * `artists` / `participants` / `full_text` scalars on `search_blob` stay in
 * sync with the `entities` table.
 *
 * GUARDRAIL: `entity_type` is free-form; no enum / allowlist checks are
 * performed beyond the Zod string limit.
 */

import type { Hono } from "hono";
import { z } from "zod";

import type { AppEnv } from "../../app/createApp";
import {
  EntityCreateSchema,
  EntityDraftSchema,
  EntityPatchSchema,
  MAX_ENTITIES_COUNT,
  normalizeEntities,
  normalizeEntity,
} from "@localpulse/api-contracts";

import { getPool } from "../../db/pool";
import {
  advisoryLock,
  deleteEntitiesByIds,
  deleteEntity,
  ENTITY_PATCHABLE_COLS,
  fetchEntitiesOrdered,
  fetchEntityOwner,
  fetchEventPerformers,
  fetchNextEntitySortOrder,
  fetchSearchBlob,
  replaceSearchBlob,
  updateEntityColumns,
  upsertEntity,
} from "../../db/queries/edit";
import { authRequired } from "../../middleware/auth";
import { validateBody } from "../../middleware/validate";
import {
  parseSearchBlob,
  rebuildEntitySearchFields,
} from "../../services/shared/search-blob/pure";
import { AuthErrorMessages } from "../../shared/error-messages";
import { codedError, simpleError } from "../../shared/error-responses";
import { requirePosterOwner } from "./ownership";

const ENTITY_ID_RE = /^\d+$/;

/**
 * Strictly parse a path segment as a positive integer entity id. The
 * FastAPI predecessor relied on Pydantic `int` coercion that rejected
 * partial tokens, so the Hono port must do the same rather than
 * silently accepting `Number.parseInt("123abc") === 123` and routing
 * to the wrong entity.
 *
 * Exported for unit testing.
 */
export function parseEntityId(raw: string): number | null {
  if (!ENTITY_ID_RE.test(raw)) return null;
  const parsed = Number.parseInt(raw, 10);
  if (!Number.isSafeInteger(parsed) || parsed <= 0) return null;
  return parsed;
}

async function rebuildEntitySearchBlob(
  sql: Parameters<typeof upsertEntity>[0],
  posterId: string,
): Promise<void> {
  // Always re-SELECT the persisted list. A prior version trusted an
  // in-memory `requested` list passed from bulk-replace; that was fragile
  // — any divergence between write semantics and the in-memory shape
  // (e.g. `upsertEntity` not touching `sort_order` on conflict) left the
  // search blob out of sync with the `entities` table. The extra SELECT
  // is the price of making the blob/table invariant hold unconditionally.
  const [entities, performers, blobRaw] = await Promise.all([
    fetchEntitiesOrdered(sql, posterId),
    fetchEventPerformers(sql, posterId),
    fetchSearchBlob(sql, posterId),
  ]);
  const blob = parseSearchBlob(blobRaw) ?? {};
  const next = rebuildEntitySearchFields({
    blob,
    basePerformers: performers,
    entities,
  });
  await replaceSearchBlob(sql, posterId, next);
}

/** Non-printable separator chosen so realistic entity names (which contain
 *  letters, digits, punctuation, whitespace) cannot collide across fields. */
const ENTITY_KEY_SEP = "\u0001";

/**
 * Natural-key identity used to diff a requested entity list against the
 * current DB rows. Must match the `entities` unique constraint:
 * `(poster_id, LOWER(TRIM(name)), entity_type)`.
 *
 * Exported for unit testing.
 */
export function entityKey(name: string, entityType: string): string {
  return `${name.trim().toLowerCase()}${ENTITY_KEY_SEP}${entityType}`;
}

const BulkEntitiesSchema = z
  .object({
    entities: z.array(EntityDraftSchema).max(MAX_ENTITIES_COUNT),
  })
  .strict();

/**
 * Zod's `min(1)` runs before our normalizer trims whitespace, so inputs
 * like `{"name":"   "}` pass validation and then collapse to `""` during
 * normalization. Re-check the post-trim identity before persisting — the
 * natural key (`LOWER(TRIM(name)), entity_type`) is otherwise meaningless
 * for blank-after-trim payloads.
 *
 * Exported for unit testing.
 */
export function hasEmptyIdentity(e: {
  name: string;
  entity_type: string;
}): boolean {
  return e.name.length === 0 || e.entity_type.length === 0;
}

/**
 * Detect duplicate natural keys in a bulk-replace payload. Duplicates
 * silently collapse via `ON CONFLICT` at the DB level, so we fail fast
 * at the boundary rather than reporting `count: requested.length` when
 * the persisted count is lower.
 *
 * Exported for unit testing.
 */
export function hasDuplicateNaturalKeys(
  entities: readonly { name: string; entity_type: string }[],
): boolean {
  const keys = new Set(
    entities.map((e) => entityKey(e.name, e.entity_type)),
  );
  return keys.size !== entities.length;
}

export function registerEntityRoutes(app: Hono<AppEnv>): void {
  // POST /api/events/:posterId/entities
  app.post(
    "/api/events/:posterId/entities",
    authRequired(),
    validateBody(EntityCreateSchema),
    async (c) => {
      const user = c.get("user");
      if (!user) return c.json(codedError(AuthErrorMessages.NOT_AUTHENTICATED, "auth_token_invalid"), 401);
      const posterId = c.req.param("posterId");

      const owned = await requirePosterOwner(c, posterId, user.email);
      if (!owned.ok) return owned.response;

      const body = normalizeEntity(
        c.get("validatedBody") as {
          name: string;
          entity_type: string;
          description?: string | null;
          event_role?: string | null;
          links?: { type: string; url: string }[] | null;
        },
      );

      if (hasEmptyIdentity(body)) {
        return c.json(
          simpleError(
            "Entity `name` and `entity_type` must not be empty after trim. Free-form values are allowed but they must be non-empty strings.",
          ),
          400,
        );
      }

      try {
        const sql = getPool();
        let entityId: number | null = null;
        await sql.begin(async (tx) => {
          // Serialize concurrent entity writes on this poster so the
          // sort_order scan (`fetchNextEntitySortOrder`) and the subsequent
          // upsert see a consistent snapshot.
          await advisoryLock(tx, posterId);
          const nextOrder = await fetchNextEntitySortOrder(tx, posterId);
          entityId = await upsertEntity(tx, {
            posterId,
            name: body.name,
            entity_type: body.entity_type,
            description: body.description ?? null,
            event_role: body.event_role ?? null,
            linksJson: JSON.stringify(body.links ?? []),
            sortOrder: nextOrder,
          });
          await rebuildEntitySearchBlob(tx, posterId);
        });
        return c.json({ status: "created", entity_id: entityId }, 201);
      } catch (err) {
        console.error("Failed to add entity", err);
        return c.json(
          simpleError(
            `Could not add entity for poster ${posterId} (DB transaction failed). Retry safe in 30s; the entity was not created.`,
          ),
          500,
        );
      }
    },
  );

  // PATCH /api/events/:posterId/entities/:entityId
  app.patch(
    "/api/events/:posterId/entities/:entityId",
    authRequired(),
    validateBody(EntityPatchSchema),
    async (c) => {
      const user = c.get("user");
      if (!user) return c.json(codedError(AuthErrorMessages.NOT_AUTHENTICATED, "auth_token_invalid"), 401);
      const posterId = c.req.param("posterId");
      const entityIdRaw = c.req.param("entityId");
      const entityId = parseEntityId(entityIdRaw);
      if (entityId === null) {
        return c.json(
          simpleError(
            `Entity ID "${entityIdRaw}" is not a valid positive integer. Use the numeric \`entity_id\` returned by \`POST /api/events/:id/entities\` or \`GET /api/cli/events/:id/editable\`.`,
          ),
          400,
        );
      }

      const owned = await requirePosterOwner(c, posterId, user.email);
      if (!owned.ok) return owned.response;

      const body = c.get("validatedBody") as Record<string, unknown>;
      const patch: Record<string, unknown> = {};
      for (const k of Object.keys(body)) {
        if (body[k] === undefined) continue;
        patch[k] = body[k];
      }
      if (Object.keys(patch).length === 0) {
        return c.json(
          simpleError(
            `PATCH body has no fields. Pass at least one of: ${(ENTITY_PATCHABLE_COLS as readonly string[]).join(", ")}.`,
          ),
          400,
        );
      }

      try {
        const sql = getPool();
        let notFound = false;
        await sql.begin(async (tx) => {
          await advisoryLock(tx, posterId);
          const owner = await fetchEntityOwner(tx, entityId, posterId);
          if (!owner) {
            notFound = true;
            return;
          }
          const sets: string[] = [];
          const params: unknown[] = [];
          let idx = 1;
          for (const [k, v] of Object.entries(patch)) {
            if (!(ENTITY_PATCHABLE_COLS as readonly string[]).includes(k))
              continue;
            if (k === "links") {
              sets.push(`${k} = $${idx}::jsonb`);
              params.push(JSON.stringify(v ?? []));
            } else {
              sets.push(`${k} = $${idx}`);
              params.push(v ?? null);
            }
            idx += 1;
          }
          sets.push("updated_at = now()");
          await updateEntityColumns(tx, { entityId, posterId, sets, params });
          await rebuildEntitySearchBlob(tx, posterId);
        });
        if (notFound) {
          return c.json(
            codedError(
              `Entity ${entityId} on poster ${posterId} not found — already deleted, or the id was never minted on this poster.`,
              "entity_not_found",
            ),
            404,
          );
        }
        return c.json({ status: "updated" });
      } catch (err) {
        console.error("Failed to patch entity", err);
        return c.json(
          simpleError(
            `Could not update entity ${entityId} on poster ${posterId} (DB transaction failed). Retry safe in 30s; the entity was not modified.`,
          ),
          500,
        );
      }
    },
  );

  // PUT /api/events/:posterId/entities — bulk replace in one transaction:
  // diff by natural key, delete missing, upsert requested, rebuild search
  // blob once (not N times).
  app.put(
    "/api/events/:posterId/entities",
    authRequired(),
    validateBody(BulkEntitiesSchema),
    async (c) => {
      const user = c.get("user");
      if (!user) return c.json(codedError(AuthErrorMessages.NOT_AUTHENTICATED, "auth_token_invalid"), 401);
      const posterId = c.req.param("posterId");

      const owned = await requirePosterOwner(c, posterId, user.email);
      if (!owned.ok) return owned.response;

      const body = c.get("validatedBody") as z.infer<typeof BulkEntitiesSchema>;
      const requested = normalizeEntities(body.entities);

      if (requested.some(hasEmptyIdentity)) {
        return c.json(
          simpleError(
            "Every entity must have a non-empty `name` and `entity_type` after trim. Free-form values are allowed but they must be non-empty strings.",
          ),
          400,
        );
      }

      // Fail closed on duplicate natural keys rather than silently
      // coalescing via ON CONFLICT. Duplicates are almost always a
      // payload-construction bug on the caller's side ("Alice" + "ALICE"
      // same entity_type collapse to one row via `LOWER(TRIM(name))`),
      // and silently returning `count: requested.length` would overstate
      // the persisted row count to CLI consumers.
      if (hasDuplicateNaturalKeys(requested)) {
        return c.json(
          simpleError(
            "Duplicate entities — two entries collide on (name, entity_type) after case/whitespace normalization. Each entity must be distinct on that pair.",
          ),
          400,
        );
      }

      const requestedKeys = new Set(
        requested.map((e) => entityKey(e.name, e.entity_type)),
      );

      try {
        const sql = getPool();
        await sql.begin(async (tx) => {
          // Serialize concurrent entity writes on this poster. Without
          // this, a POST / PATCH / DELETE interleaving with the
          // pre-upsert snapshot can leave entities that weren't in
          // `requested`, breaking the "replace everything" semantic.
          await advisoryLock(tx, posterId);
          const current = await fetchEntitiesOrdered(tx, posterId);
          const toDelete = current
            .filter((r) => !requestedKeys.has(entityKey(r.name, r.entity_type)))
            .map((r) => r.entity_id);
          await deleteEntitiesByIds(tx, toDelete, posterId);

          // Upsert preserves entity_id on (LOWER(TRIM(name)), entity_type)
          // match; rename via delete+create gets a new entity_id.
          // `updateSortOrder: true` makes conflict rows pick up the new
          // index so a reorder ([A,B] → [B,A]) actually reorders the DB
          // rows; `updateName: true` lets casing drift from the caller
          // override the originally-inserted name. Bounded at
          // MAX_ENTITIES_COUNT; batched upsert isn't worth the helper
          // plumbing at this scale.
          for (let i = 0; i < requested.length; i++) {
            const e = requested[i]!;
            await upsertEntity(tx, {
              posterId,
              name: e.name,
              entity_type: e.entity_type,
              description: e.description ?? null,
              event_role: e.event_role ?? null,
              linksJson: JSON.stringify(e.links ?? []),
              sortOrder: i,
              updateSortOrder: true,
              updateName: true,
            });
          }
          await rebuildEntitySearchBlob(tx, posterId);
        });
        return c.json({ status: "replaced", count: requested.length });
      } catch (err) {
        console.error("Failed to replace entities", err);
        return c.json(
          simpleError(
            `Could not replace entities for poster ${posterId} (DB transaction failed mid-update). Retry safe in 30s; existing entities were not modified.`,
          ),
          500,
        );
      }
    },
  );

  // DELETE /api/events/:posterId/entities/:entityId
  app.delete(
    "/api/events/:posterId/entities/:entityId",
    authRequired(),
    async (c) => {
      const user = c.get("user");
      if (!user) return c.json(codedError(AuthErrorMessages.NOT_AUTHENTICATED, "auth_token_invalid"), 401);
      const posterId = c.req.param("posterId");
      const entityIdRaw = c.req.param("entityId");
      const entityId = parseEntityId(entityIdRaw);
      if (entityId === null) {
        return c.json(
          simpleError(
            `Entity ID "${entityIdRaw}" is not a valid positive integer. Use the numeric \`entity_id\` returned by \`POST /api/events/:id/entities\` or \`GET /api/cli/events/:id/editable\`.`,
          ),
          400,
        );
      }

      const owned = await requirePosterOwner(c, posterId, user.email);
      if (!owned.ok) return owned.response;

      try {
        const sql = getPool();
        let deleted = false;
        await sql.begin(async (tx) => {
          await advisoryLock(tx, posterId);
          deleted = await deleteEntity(tx, entityId, posterId);
          if (deleted) await rebuildEntitySearchBlob(tx, posterId);
        });
        if (!deleted) {
          return c.json(
            codedError(
              `Entity ${entityId} on poster ${posterId} not found — already deleted, or the id was never minted on this poster.`,
              "entity_not_found",
            ),
            404,
          );
        }
        return c.json({ status: "deleted" });
      } catch (err) {
        console.error("Failed to delete entity", err);
        return c.json(
          simpleError(
            `Could not delete entity ${entityId} on poster ${posterId} (DB transaction failed). Retry safe in 30s; the entity was not modified.`,
          ),
          500,
        );
      }
    },
  );
}
