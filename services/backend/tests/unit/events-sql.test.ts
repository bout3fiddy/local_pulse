import { describe, expect, test } from "bun:test";

import {
  FETCH_CATALOG_CITIES_QUERY,
  FETCH_CITY_FEED_EVENTS_QUERY,
  FETCH_EVENT_ROWS_QUERY,
  FETCH_PAST_EVENT_ROWS_QUERY,
} from "../../src/db/queries/events";

describe("event-list SQL: event_datetime_ranges participation in date LATERAL", () => {
  test("FETCH_EVENT_ROWS_QUERY and FETCH_PAST_EVENT_ROWS_QUERY read starts from event_datetime_ranges", () => {
    for (const sql of [
      FETCH_EVENT_ROWS_QUERY,
      FETCH_PAST_EVENT_ROWS_QUERY,
      FETCH_CATALOG_CITIES_QUERY,
      FETCH_CITY_FEED_EVENTS_QUERY,
    ]) {
      expect(sql).toContain("p.search_blob->>'event_datetime'");
      expect(sql).toContain("p.search_blob->'event_datetimes'");
      expect(sql).toContain("p.search_blob->'event_datetime_ranges'");
      expect(sql).toContain("(elem ->> 'start')");
      expect(sql).toContain("MIN(dt)");
    }
  });

  test("FETCH_CATALOG_CITIES_QUERY computes Europe/Amsterdam time buckets", () => {
    expect(FETCH_CATALOG_CITIES_QUERY).toContain("Europe/Amsterdam");
    expect(FETCH_CATALOG_CITIES_QUERY).toContain("today_count");
    expect(FETCH_CATALOG_CITIES_QUERY).toContain("tomorrow_count");
    expect(FETCH_CATALOG_CITIES_QUERY).toContain("next_week_count");
    expect(FETCH_CATALOG_CITIES_QUERY).toContain("upcoming_count");
    expect(FETCH_CATALOG_CITIES_QUERY).toContain("venue_count");
  });

  test("FETCH_EVENT_ROWS_QUERY supports free pricing filter and SQL offset", () => {
    expect(FETCH_EVENT_ROWS_QUERY).toContain("p.search_blob->'pricing'->>'free'");
    expect(FETCH_EVENT_ROWS_QUERY).toContain("LIMIT $10");
    expect(FETCH_EVENT_ROWS_QUERY).toContain("OFFSET $11");
  });
});
