/**
 * Entity INSERTs for the publish path. Single multi-row statement via
 * UNNEST — one round-trip regardless of entity count.
 *
 * GUARDRAILS:
 *   - `entity_type` is free-form (no enum / allowlist / pattern match).
 *   - Uniqueness: ON CONFLICT (poster_id, LOWER(TRIM(name)), entity_type).
 *     Do not "simplify" to a flat unique index.
 *   - `sort_order` is the positional index from the input list.
 */

import type { TransactionSql } from "postgres";

import type { EventDraftData } from "@localpulse/api-contracts";

export interface InsertEntitiesArgs {
  readonly posterId: string;
  readonly entities: EventDraftData["entities"];
}

export async function insertEntities(
  conn: TransactionSql,
  args: InsertEntitiesArgs,
): Promise<void> {
  const entities = args.entities ?? [];
  if (entities.length === 0) return;

  const names: string[] = [];
  const types: string[] = [];
  const descriptions: (string | null)[] = [];
  const roles: (string | null)[] = [];
  const linksJson: string[] = [];
  const sortOrders: number[] = [];
  for (let idx = 0; idx < entities.length; idx++) {
    const entity = entities[idx];
    if (!entity) continue;
    names.push(entity.name);
    types.push(entity.entity_type);
    descriptions.push(entity.description ?? null);
    roles.push(entity.event_role ?? null);
    linksJson.push(JSON.stringify(entity.links ?? []));
    sortOrders.push(idx);
  }

  await conn.unsafe(
    `
      INSERT INTO entities (poster_id, name, entity_type, description,
          event_role, links, sort_order)
      SELECT $1,
             name,
             entity_type,
             description,
             event_role,
             links::jsonb,
             sort_order
      FROM UNNEST(
        $2::text[],
        $3::text[],
        $4::text[],
        $5::text[],
        $6::text[],
        $7::int[]
      ) AS t(name, entity_type, description, event_role, links, sort_order)
      ON CONFLICT (poster_id, LOWER(TRIM(name)), entity_type)
      DO UPDATE SET description = EXCLUDED.description,
          event_role = EXCLUDED.event_role,
          links = EXCLUDED.links,
          sort_order = EXCLUDED.sort_order,
          updated_at = NOW()
    `,
    [
      args.posterId,
      names,
      types,
      descriptions,
      roles,
      linksJson,
      sortOrders,
    ] as unknown as never[],
  );
}
