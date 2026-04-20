/**
 * Shape-snapshot assertions for the event-list / search SQL. We don't have a
 * DB-integration harness here; these tests guard against a regression where
 * someone strips the `event_datetime_ranges` branch from the shared date
 * LATERAL, which would silently break chronological sort / expiration for
 * events whose `search_blob` is ranges-only.
 *
 * See `services/backend/src/db/queries/events.ts` for the query body and
 * `services/backend/src/db/queries/sitemap.ts` for the sitemap counterpart.
 */

import { describe, expect, test } from "bun:test";

import {
  FETCH_EVENT_ROWS_QUERY,
  FETCH_SEARCH_ROWS_QUERY,
} from "../../src/db/queries/events";

describe("event-list SQL: event_datetime_ranges participation in date LATERAL", () => {
  test("FETCH_EVENT_ROWS_QUERY reads starts from event_datetime_ranges", () => {
    expect(FETCH_EVENT_ROWS_QUERY).toContain(
      "p.search_blob->'event_datetime_ranges'",
    );
    expect(FETCH_EVENT_ROWS_QUERY).toContain("(elem ->> 'start')");
  });

  test("FETCH_SEARCH_ROWS_QUERY reads starts from event_datetime_ranges", () => {
    expect(FETCH_SEARCH_ROWS_QUERY).toContain(
      "p.search_blob->'event_datetime_ranges'",
    );
    expect(FETCH_SEARCH_ROWS_QUERY).toContain("(elem ->> 'start')");
  });

  test("the ranges branch is part of the UNION that feeds MIN(dt)", () => {
    // The LATERAL builds a `dates(dt)` subquery via UNION ALL over:
    //   (a) search_blob->>'event_datetime'
    //   (b) jsonb_array_elements_text(search_blob->'event_datetimes')
    //   (c) jsonb_array_elements(search_blob->'event_datetime_ranges').start
    // MIN(dt) then drives next_event_datetime. Assert all three branches are
    // present so the ORDER BY respects ranges-only events.
    for (const sql of [FETCH_EVENT_ROWS_QUERY, FETCH_SEARCH_ROWS_QUERY]) {
      expect(sql).toContain("p.search_blob->>'event_datetime'");
      expect(sql).toContain("p.search_blob->'event_datetimes'");
      expect(sql).toContain("p.search_blob->'event_datetime_ranges'");
      expect(sql).toContain("MIN(dt)");
    }
  });
});
