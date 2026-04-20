/**
 * Shape-snapshot assertion for the sitemap events SQL. Guards against a
 * regression where someone strips the `event_datetime_ranges` branch from
 * the expiration LATERAL — which would cause ranges-only events to report
 * NULL `latest_event_datetime` and either leak past their 7-day grace
 * window or be kept in the sitemap forever.
 */

import { describe, expect, test } from "bun:test";

import { SITEMAP_EVENTS_QUERY } from "../../src/db/queries/sitemap";

describe("sitemap SQL: event_datetime_ranges participation", () => {
  test("SITEMAP_EVENTS_QUERY reads starts from event_datetime_ranges", () => {
    expect(SITEMAP_EVENTS_QUERY).toContain(
      "p.search_blob->'event_datetime_ranges'",
    );
    expect(SITEMAP_EVENTS_QUERY).toContain("(elem ->> 'start')");
  });

  test("all three datetime sources feed the expiration MAX(dt)", () => {
    expect(SITEMAP_EVENTS_QUERY).toContain("p.search_blob->>'event_datetime'");
    expect(SITEMAP_EVENTS_QUERY).toContain("p.search_blob->'event_datetimes'");
    expect(SITEMAP_EVENTS_QUERY).toContain("MAX(dt)");
  });
});
