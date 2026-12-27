/**
 * Unit test for the row → `CityCount[]` projection used by
 * `getCityCounts`. Kept pure so we can pin label/slug/count
 * normalisation without standing up a Postgres connection — the SQL
 * itself is covered by the integration suite in CI.
 */

import { afterAll, beforeAll, describe, expect, test } from "bun:test";

import { resetSettingsForTesting } from "../../../src/config/env";
import {
  mapCatalogCityRows,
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
  test("maps rows to { city, slug, count } triples sorted by count desc", () => {
    const rows: CityCountRow[] = [
      { slug_key: "amsterdam", display_city: "Amsterdam", count: 58n },
      { slug_key: "utrecht", display_city: "Utrecht", count: 62n },
    ];
    expect(mapCityCountRows(rows)).toEqual([
      { city: "Utrecht", slug: "utrecht", count: 62 },
      { city: "Amsterdam", slug: "amsterdam", count: 58 },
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
    expect(mapCityCountRows(rows).map((c) => c.count)).toEqual([11, 7, 3]);
  });

  // Regression: server chip slugs must be produced with `createSlug`
  // — the same normalisation the landing's `filterEventsByCitySlug`
  // applies — so clicking a chip actually filters the events it
  // counted. Postal-prefixed or country-tagged variants of the same
  // display name keep their distinct slugs, matching the client-side
  // behaviour.
  test("slug uses createSlug (matches filterEventsByCitySlug semantics)", () => {
    const rows: CityCountRow[] = [
      { slug_key: "3511 bd utrecht", display_city: "3511 BD Utrecht", count: 4n },
      { slug_key: "amsterdam nl", display_city: "Amsterdam NL", count: 6n },
    ];
    // Without `createSlug`, both rows would emit "utrecht" /
    // "amsterdam" and collide with cleaner rows that share the same
    // stripped slug, silently changing the target of the client's
    // city filter.
    expect(mapCityCountRows(rows)).toEqual([
      { city: "Amsterdam NL", slug: "amsterdam-nl", count: 6 },
      { city: "3511 BD Utrecht", slug: "3511-bd-utrecht", count: 4 },
    ]);
  });

  // Regression: two SQL buckets can still collapse to one frontend
  // slug (e.g. "Amsterdam Noord" and "Amsterdam-Noord"). Merge them
  // so the response has unique slugs; keep the higher-count label so
  // the chip matches the dominant variant.
  test("merges SQL rows that collapse to the same frontend slug", () => {
    const rows: CityCountRow[] = [
      { slug_key: "amsterdam noord", display_city: "Amsterdam Noord", count: 2n },
      { slug_key: "amsterdam-noord", display_city: "Amsterdam-Noord", count: 5n },
    ];
    const out = mapCityCountRows(rows);
    expect(out).toEqual([
      { city: "Amsterdam-Noord", slug: "amsterdam-noord", count: 7 },
    ]);
  });

  // Regression: the label-winner must compare against the highest
  // *individual* row count, not the running total. Otherwise the
  // function is order-dependent: after two small rows are accumulated
  // into `count`, a later third row with the largest single count
  // can no longer beat the inflated total, so the dominant display
  // label is lost. SQL's `ORDER BY count DESC` papers over it, but a
  // unit consumer passing rows in any other order hits the bug.
  test("label-winner resolves independently of input row order", () => {
    const rows: CityCountRow[] = [
      { slug_key: "amsterdam noord", display_city: "Amsterdam Noord", count: 2n },
      { slug_key: "AMSTERDAM NOORD", display_city: "AMSTERDAM NOORD", count: 3n },
      { slug_key: "amsterdam-noord", display_city: "Amsterdam-Noord", count: 5n },
    ];
    const out = mapCityCountRows(rows);
    expect(out).toEqual([
      { city: "Amsterdam-Noord", slug: "amsterdam-noord", count: 10 },
    ]);
  });
});

describe("mapCatalogCityRows country", () => {
  const row = (display_city: string, country_code: string | null, upcoming_count = 1) => ({
    slug_key: display_city.toLowerCase(),
    display_city,
    country_code,
    venue_count: 1,
    today_count: 0,
    tomorrow_count: 0,
    next_week_count: 0,
    upcoming_count,
  });

  test("names the country stored with the events, and never assumes one", () => {
    const cities = mapCatalogCityRows([row("Madrid", "ES", 3), row("Lisbon", "PT", 2), row("Atlantis", null)]);
    expect(cities.map((c) => [c.city, c.country])).toEqual([
      ["Madrid", "Spain"],
      ["Lisbon", "Portugal"],
      ["Atlantis", "Other"],
    ]);
  });

  test("keeps a known country when spellings of a city merge", () => {
    const cities = mapCatalogCityRows([row("Den Haag", null, 5), row("Den-Haag", "NL", 1)]);
    expect(cities.map((c) => c.country)).toEqual(["Netherlands"]);
  });
});
