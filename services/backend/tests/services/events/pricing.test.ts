/**
 * Pricing parsing tests — port of the Python pricing tests.
 *
 * Covers:
 *   - Single-currency amount (€ / $ / £).
 *   - List of amounts → `min`/`max`.
 *   - Free-text "free" / "GRATIS" handling (free text is a fallback path).
 *   - Numeric coalescing on `amount: 0` + `min/max: 0`.
 */

import { afterAll, beforeAll, describe, expect, test } from "bun:test";

import { resetSettingsForTesting } from "../../../src/config/env";
import {
  buildPricingSummary,
  normalizePricing,
  parseRawPricing,
} from "../../../src/services/events/pricing";

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  process.env.DEFAULT_CURRENCY = "EUR";
  resetSettingsForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

describe("parseRawPricing", () => {
  test("euro single amount", () => {
    expect(parseRawPricing("€12.50")).toEqual({
      amount: 12.5,
      currency: "EUR",
      details: "€12.50",
    });
  });

  test("dollar single amount", () => {
    expect(parseRawPricing("$15")).toEqual({
      amount: 15,
      currency: "USD",
      details: "$15",
    });
  });

  test("european comma decimal", () => {
    expect(parseRawPricing("€10,50")).toEqual({
      amount: 10.5,
      currency: "EUR",
      details: "€10,50",
    });
  });

  test("list → min / max", () => {
    const res = parseRawPricing(["€10", "€15", "€20"]);
    expect(res).toEqual({
      min: 10,
      max: 20,
      currency: "EUR",
      details: "€10 | €15 | €20",
    });
  });

  test("dict passes through normalize", () => {
    expect(parseRawPricing({ amount: 10, currency: "EUR" })).toEqual({
      amount: 10,
      currency: "EUR",
    });
  });

  test("free text", () => {
    // Python's `_normalize_dict_pricing` returns early for `free=true` so
    // `details` is intentionally dropped.
    const res = parseRawPricing("Free entry") as Record<string, unknown>;
    expect(res).toEqual({ free: true });
  });

  test("gratis (only matches 'free' keyword like Python)", () => {
    const res = parseRawPricing("GRATIS");
    // Python matches only "free"; "GRATIS" has no symbol or match → plain details.
    expect(res).toEqual({ details: "GRATIS" });
  });

  test("null → empty dict", () => {
    expect(parseRawPricing(null)).toEqual({});
  });
});

describe("normalizePricing", () => {
  test("strips null fields", () => {
    const res = normalizePricing({
      amount: 10,
      currency: "EUR",
      min: null,
      max: null,
    });
    expect(res).toEqual({ amount: 10, currency: "EUR" });
  });

  test("free flag wins", () => {
    expect(normalizePricing({ free: true, amount: 0 })).toEqual({ free: true });
  });

  test("min + max preserved", () => {
    expect(normalizePricing({ min: 5, max: 10, currency: "EUR" })).toEqual({
      min: 5,
      max: 10,
      currency: "EUR",
    });
  });

  test("string coerces to details", () => {
    expect(normalizePricing("Donation based")).toEqual({
      details: "Donation based",
    });
  });
});

describe("buildPricingSummary", () => {
  test("extracts numeric summary from parsed dict", () => {
    const res = buildPricingSummary("€12.50");
    expect(res).toEqual({
      amount: 12.5,
      currency: "EUR",
    });
  });

  test("free text surfaces as free flag", () => {
    const res = buildPricingSummary("Free entry");
    expect(res).toEqual({ free: true });
  });

  test("null → null", () => {
    expect(buildPricingSummary(null)).toBeNull();
  });

  test("drops amount:0 unless free", () => {
    const res = buildPricingSummary({ amount: 0, currency: "EUR" });
    expect(res).toBeNull();
  });
});
