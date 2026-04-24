/**
 * Unit test for the row → `CityCount[]` projection used by
 * `getCityCounts`. Kept pure so we can pin label/slug/count
 * normalisation without standing up a Postgres connection — the SQL
 * itself is covered by the integration suite in CI.
 */

import { afterAll, beforeAll, describe, expect, test } from "bun:test";

import { resetSettingsForTesting } from "../../../src/config/env";
import {
  mapCityCountRows,
  type CityCountRow,
} from "../../../src/services/events/read-service";

const ORIGINAL_ENV = { ...process.env };

beforeAll(() => {
  process.env.ENVIRONMENT = "test";
  process.env.LOCAL_MODE = "true";
  process.env.OBSERVABILITY_PROVIDER = "noop";
  resetSettingsForTesting();
});

afterAll(() => {
  process.env = { ...ORIGINAL_ENV };
  resetSettingsForTesting();
});

describe("mapCityCountRows", () => {
  test("maps rows to { city, slug, count } triples", () => {
    const rows: CityCountRow[] = [
      { slug_key: "amsterdam", display_city: "Amsterdam", count: 58n },
      { slug_key: "utrecht", display_city: "Utrecht", count: 62n },
    ];
    expect(mapCityCountRows(rows)).toEqual([
      { city: "Amsterdam", slug: "amsterdam", count: 58 },
      { city: "Utrecht", slug: "utrecht", count: 62 },
    ]);
  });

  test("drops rows with empty display label", () => {
    const rows: CityCountRow[] = [
      { slug_key: null, display_city: "", count: 5n },
      { slug_key: null, display_city: "   ", count: 3n },
      { slug_key: "rotterdam", display_city: "Rotterdam", count: 7n },
    ];
    expect(mapCityCountRows(rows)).toEqual([
      { city: "Rotterdam", slug: "rotterdam", count: 7 },
    ]);
  });

  test("drops rows with non-positive or non-finite counts", () => {
    const rows: CityCountRow[] = [
      { slug_key: "zero", display_city: "Zero", count: 0n },
      { slug_key: "neg", display_city: "Neg", count: -1 },
      { slug_key: "nan", display_city: "Nan", count: Number.NaN },
      { slug_key: "ok", display_city: "Ok", count: 1n },
    ];
    expect(mapCityCountRows(rows)).toEqual([
      { city: "Ok", slug: "ok", count: 1 },
    ]);
  });

  test("accepts numeric counts (postgres.js may return bigint, number, or string)", () => {
    const rows: CityCountRow[] = [
      { slug_key: "a", display_city: "A", count: 3 },
      { slug_key: "b", display_city: "B", count: "7" },
      { slug_key: "c", display_city: "C", count: 11n },
    ];
    expect(mapCityCountRows(rows).map((c) => c.count)).toEqual([3, 7, 11]);
  });
});
