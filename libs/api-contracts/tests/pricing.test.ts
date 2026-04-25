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

  // R-PRICE-01: free=true contradicts a positive amount. Hard-rejected
  // at the schema boundary so the same rule applies to draft creates,
  // PATCH `pricing` updates, and any other PricingSchema consumer.
  it("rejects free=true with a positive amount", () => {
    const result = PricingSchema.safeParse({ free: true, amount: 25, currency: "EUR" });
    expect(result.success).toBe(false);
    if (!result.success) {
      expect(result.error.issues.some((i) => i.path.join(".") === "amount")).toBe(true);
    }
  });

  it("accepts free=true with amount=0 (registration-gated convention)", () => {
    expect(() =>
      PricingSchema.parse({ free: true, amount: 0, currency: "EUR" }),
    ).not.toThrow();
  });

  it("accepts free=true with amount omitted", () => {
    expect(PricingSchema.parse({ free: true })).toEqual({ free: true });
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
