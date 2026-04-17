/**
 * Entity CRUD — `POST/PATCH/DELETE /api/events/{poster_id}/entities/*`.
 *
 * Shapes mirror `services/public-runtime/src/lib/api/events.ts` entity
 * helpers and the Python side of the entity routes.
 *
 * GUARDRAIL: `entity_type` is free-form — DO NOT add an enum or
 * normalization allowlist here. Entity vocabulary is strictly free-form
 * per `AGENTS.md`; pattern-matching on entity_type values is a bug.
 */
import { z } from "zod";

import {
  EntityDraftSchema,
  EntityLinkSchema,
  MAX_ENTITY_DESCRIPTION_LENGTH,
  MAX_ENTITY_LINKS,
  MAX_ENTITY_NAME_LENGTH,
  MAX_ENTITY_ROLE_LENGTH,
} from "../drafts/event-draft-data";
import { nullableOptional } from "../shared/nullable";

/** `POST /api/events/{poster_id}/entities` — reuse the draft shape. */
export const EntityCreateSchema = EntityDraftSchema;
export type EntityCreate = z.infer<typeof EntityCreateSchema>;

export const EntityCreateResponseSchema = z.object({
  status: z.string(),
  entity_id: z.number().int().nullable(),
});

export type EntityCreateResponse = z.infer<typeof EntityCreateResponseSchema>;

/** PATCH body — every field optional and nullable to match the read contract. */
export const EntityPatchSchema = z
  .object({
    name: nullableOptional(z.string().max(MAX_ENTITY_NAME_LENGTH)),
    // Free-form string, explicitly no enum (see guardrail above).
    entity_type: nullableOptional(z.string().max(100)),
    description: nullableOptional(z.string().max(MAX_ENTITY_DESCRIPTION_LENGTH)),
    event_role: nullableOptional(z.string().max(MAX_ENTITY_ROLE_LENGTH)),
    links: nullableOptional(z.array(EntityLinkSchema).max(MAX_ENTITY_LINKS)),
  })
  .strict();

export type EntityPatch = z.infer<typeof EntityPatchSchema>;

export const EntityDeleteResponseSchema = z.object({
  status: z.string(),
});

export type EntityDeleteResponse = z.infer<typeof EntityDeleteResponseSchema>;
