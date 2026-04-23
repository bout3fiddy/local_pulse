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

  // Regression: the strict schema coerces missing `free` to `false` so
  // downstream code can rely on a boolean tri-state → bi-state. Zod
  // `.optional()` alone would yield `free: undefined`.
  it("defaults `free` to false when the key is absent", () => {
    expect(PricingSchema.parse({})).toEqual({ free: false });
    expect(PricingSchema.parse({ amount: 10, currency: "EUR" })).toEqual({
      free: false,
      amount: 10,
      currency: "EUR",
    });
  });
});

describe("PricingSummarySchema — passthrough read shape", () => {
  it("tolerates extra keys (historical jsonb rows)", () => {
    // PricingSummarySchema shares the canonical base shape, so `free`
    // also defaults to `false` here when the key is absent.
    expect(
      PricingSummarySchema.parse({ amount: 10, currency: "EUR", legacy: "ok" }),
    ).toEqual({ free: false, amount: 10, currency: "EUR", legacy: "ok" });
  });

  it("accepts min/max as additional canonical fields", () => {
    const value = { free: false, amount: 10, currency: "EUR", min: 5, max: 20 };
    expect(PricingSummarySchema.parse(value)).toEqual(value);
  });

  // Regression: read schema must tolerate historical jsonb rows that
  // would fail write-side validation (e.g. legacy negative `amount`,
  // long-form `currency` strings). `PricingSchema` still rejects these
  // at the write boundary.
  it("tolerates negative amount on the read path (write schema still rejects)", () => {
    expect(
      PricingSummarySchema.parse({ amount: -5, currency: "EUR" }),
    ).toMatchObject({ amount: -5, currency: "EUR" });
    expect(() => PricingSchema.parse({ amount: -5 })).toThrow();
  });

  it("tolerates long currency strings on the read path (write schema still rejects)", () => {
    const longCurrency = "New Zealand Dollar";
    expect(
      PricingSummarySchema.parse({ amount: 10, currency: longCurrency }),
    ).toMatchObject({ amount: 10, currency: longCurrency });
    expect(() => PricingSchema.parse({ currency: longCurrency })).toThrow();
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
