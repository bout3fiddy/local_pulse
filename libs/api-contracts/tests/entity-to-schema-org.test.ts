import { describe, expect, it } from "bun:test";

import { entityTypeToSchemaOrgType } from "../src/events/entity-to-schema-org";

describe("entityTypeToSchemaOrgType — best-effort free-form mapping", () => {
  it("maps group keywords to MusicGroup (case-insensitive)", () => {
    for (const value of ["band", "Orchestra", "ensemble", "trio", "duo", "Pop Group"]) {
      expect(entityTypeToSchemaOrgType(value)).toBe("MusicGroup");
    }
  });

  it("defaults to Person for unknown / individual values", () => {
    for (const value of ["dj", "musician", "speaker", "artist", "comedian", "rapper"]) {
      expect(entityTypeToSchemaOrgType(value)).toBe("Person");
    }
  });

  it("defaults to Person for empty / null / whitespace input", () => {
    expect(entityTypeToSchemaOrgType(null)).toBe("Person");
    expect(entityTypeToSchemaOrgType(undefined)).toBe("Person");
    expect(entityTypeToSchemaOrgType("")).toBe("Person");
    expect(entityTypeToSchemaOrgType("   ")).toBe("Person");
  });
});
