import { describe, expect, it } from "bun:test";

import { EventPatchSchema } from "../src/events/patch";
import { PricingSchema, PricingSummarySchema } from "../src/shared/pricing";

describe("PricingSchema — strict-but-all-optional", () => {
  it("rejects unknown keys", () => {
    expect(() => PricingSchema.parse({ extra: "junk" })).toThrow();
  });

  it("rejects negative amount", () => {
    expect(() => PricingSchema.parse({ amount: -1 })).toThrow();
  });
});

describe("PricingSummarySchema — passthrough read shape", () => {
  it("tolerates extra keys (historical jsonb rows)", () => {
    expect(
      PricingSummarySchema.parse({ amount: 10, currency: "EUR", legacy: "ok" }),
    ).toEqual({ amount: 10, currency: "EUR", legacy: "ok" });
  });

  it("accepts min/max as additional canonical fields", () => {
    const value = { free: false, amount: 10, currency: "EUR", min: 5, max: 20 };
    expect(PricingSummarySchema.parse(value)).toEqual(value);
  });
});

describe("EventPatchSchema.pricing — round-trip via PricingSchema", () => {
  it("accepts the canonical {free, amount, currency} shape", () => {
    const value = { free: false, amount: 10, currency: "EUR" };
    expect(EventPatchSchema.parse({ pricing: value })).toEqual({ pricing: value });
  });

  it("accepts an explicit clear (null)", () => {
    expect(EventPatchSchema.parse({ pricing: null })).toEqual({ pricing: null });
  });

  it("rejects pricing with unknown keys (no junk in jsonb)", () => {
    expect(() =>
      EventPatchSchema.parse({ pricing: { amount: 10, junk: "x" } }),
    ).toThrow();
  });
});
