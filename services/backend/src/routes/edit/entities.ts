/**
 * Entity CRUD on published events.
 *
 * Ports:
 *   - POST   /api/events/{posterId}/entities            — create or upsert.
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

import type { AppEnv } from "../../app/createApp";
import {
  EntityCreateSchema,
  EntityPatchSchema,
} from "@localpulse/api-contracts";

import { getPool } from "../../db/pool";
import {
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
import { simpleError } from "../../shared/error-responses";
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
  await replaceSearchBlob(sql, posterId, JSON.stringify(next));
}

export function registerEntityRoutes(app: Hono<AppEnv>): void {
  // POST /api/events/:posterId/entities
  app.post(
    "/api/events/:posterId/entities",
    authRequired(),
    validateBody(EntityCreateSchema),
    async (c) => {
      const user = c.get("user");
      if (!user) return c.json(simpleError("Not authenticated"), 401);
      const posterId = c.req.param("posterId");

      const owned = await requirePosterOwner(c, posterId, user.email);
      if (!owned.ok) return owned.response;

      const body = c.get("validatedBody") as {
        name: string;
        entity_type: string;
        description?: string | null;
        event_role?: string | null;
        links?: { type: string; url: string }[] | null;
      };

      try {
        const sql = getPool();
        let entityId: number | null = null;
        await sql.begin(async (tx) => {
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
        return c.json(simpleError("Failed to add entity"), 500);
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
      if (!user) return c.json(simpleError("Not authenticated"), 401);
      const posterId = c.req.param("posterId");
      const entityId = parseEntityId(c.req.param("entityId"));
      if (entityId === null) {
        return c.json(simpleError("Invalid entity ID"), 400);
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
        return c.json(simpleError("No fields to update"), 400);
      }

      try {
        const sql = getPool();
        let notFound = false;
        await sql.begin(async (tx) => {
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
        if (notFound) return c.json(simpleError("Entity not found"), 404);
        return c.json({ status: "updated" });
      } catch (err) {
        console.error("Failed to patch entity", err);
        return c.json(simpleError("Failed to update entity"), 500);
      }
    },
  );

  // DELETE /api/events/:posterId/entities/:entityId
  app.delete(
    "/api/events/:posterId/entities/:entityId",
    authRequired(),
    async (c) => {
      const user = c.get("user");
      if (!user) return c.json(simpleError("Not authenticated"), 401);
      const posterId = c.req.param("posterId");
      const entityId = parseEntityId(c.req.param("entityId"));
      if (entityId === null) {
        return c.json(simpleError("Invalid entity ID"), 400);
      }

      const owned = await requirePosterOwner(c, posterId, user.email);
      if (!owned.ok) return owned.response;

      try {
        const sql = getPool();
        let deleted = false;
        await sql.begin(async (tx) => {
          deleted = await deleteEntity(tx, entityId, posterId);
          if (deleted) await rebuildEntitySearchBlob(tx, posterId);
        });
        if (!deleted) return c.json(simpleError("Entity not found"), 404);
        return c.json({ status: "deleted" });
      } catch (err) {
        console.error("Failed to delete entity", err);
        return c.json(simpleError("Failed to delete entity"), 500);
      }
    },
  );
}
