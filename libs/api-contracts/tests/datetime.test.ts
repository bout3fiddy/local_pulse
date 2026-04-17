import { describe, expect, it } from "bun:test";

import { DateTimeAmsterdam } from "../src/shared/datetime";

describe("DateTimeAmsterdam", () => {
  it("accepts an offset-bearing ISO string", () => {
    expect(() => DateTimeAmsterdam.parse("2026-04-16T18:00:00+02:00")).not.toThrow();
    expect(() => DateTimeAmsterdam.parse("2026-04-16T18:00:00-05:30")).not.toThrow();
  });

  it("rejects a Z-suffixed UTC string", () => {
    expect(() => DateTimeAmsterdam.parse("2026-04-16T18:00:00Z")).toThrow();
  });

  it("rejects a naive (no offset) string", () => {
    expect(() => DateTimeAmsterdam.parse("2026-04-16T18:00:00")).toThrow();
  });

  it("rejects a date-only string", () => {
    expect(() => DateTimeAmsterdam.parse("2026-04-16")).toThrow();
  });

  it("rejects a string with a fractional seconds component", () => {
    // Our regex does not accept `.000` — reject to keep the contract tight.
    expect(() => DateTimeAmsterdam.parse("2026-04-16T18:00:00.123+02:00")).toThrow();
  });
});
