import { describe, expect, it } from "bun:test";

import { SCHEMA_ORG_PERSON } from "../src/events/entity-to-schema-org";

describe("SCHEMA_ORG_PERSON — free-form entity policy", () => {
  // Regression: JSON-LD performer @type must not pattern-match on
  // user-supplied `entity_type` values (AGENTS.md free-form rule).
  // The only exported constant is `Person`, which is the safe default
  // we use for every performer regardless of the underlying free-form
  // taxonomy.
  it("is the canonical 'Person' literal", () => {
    expect(SCHEMA_ORG_PERSON).toBe("Person");
  });
});
