/**
 * Lock the wire type of `entity_id` across read shapes: integer-only.
 * `EntityCreateResponseSchema` keeps `.nullable()` because the backend's
 * `upsertEntity` declares `Promise<number | null>`.
 */
import { describe, expect, it } from "bun:test";

import { EntityCreateResponseSchema } from "../src/entities/entity";
import { EntitySchema } from "../src/events/detail";

const baseEntity = {
  name: "DJ Nobu",
  entity_type: "dj",
  description: null,
  event_role: null,
  links: null,
};

describe("entity_id wire type — integer-only", () => {
  it("EntitySchema rejects string entity_id (legacy UUID drift closed)", () => {
    expect(() =>
      EntitySchema.parse({ ...baseEntity, entity_id: "uuid-string" }),
    ).toThrow();
  });

  it("EntityCreateResponseSchema accepts entity_id: null (upsertEntity may return null)", () => {
    expect(
      EntityCreateResponseSchema.parse({ status: "created", entity_id: null }),
    ).toEqual({ status: "created", entity_id: null });
  });
});
