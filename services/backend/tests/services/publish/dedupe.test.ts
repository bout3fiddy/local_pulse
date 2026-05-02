/**
 * Dedupe port tests.
 *
 * Golden assertions against the CANDIDATE_QUERY_SQL string itself: we
 * compare to the Python-source marker fragments so any drift stands
 * out. The scoring helper is exercised with the same input vectors as
 * the Python unit tests.
 */

import { describe, expect, test } from "bun:test";

import {
  buildDedupeInput,
  CANDIDATE_QUERY_SQL,
  candidateFromRow,
  computeCandidateScore,
  DEDUP_SINGLE_SIGNAL_MAX_SCORE,
  DEDUP_URL_EXACT_MATCH_SCORE,
  hasDedupeSignals,
} from "../../../src/services/publish/dedupe";

describe("CANDIDATE_QUERY_SQL structure", () => {
  test("includes pg_trgm + immutable_unaccent + date window", () => {
    expect(CANDIDATE_QUERY_SQL).toContain("public.immutable_unaccent");
    expect(CANDIDATE_QUERY_SQL).toContain("similarity(");
    expect(CANDIDATE_QUERY_SQL).toContain("%");
    expect(CANDIDATE_QUERY_SQL).toContain("make_interval(hours => $7::int)");
  });

  // Regression: title-prefix match must treat user titles as literal text,
  // not SQL LIKE patterns. Titles like "100% Hardcore" or "A_B Night"
  // would otherwise turn their `%`/`_` into wildcards and flag unrelated
  // rows as prefix matches, crossing the duplicate threshold in the
  // legacy-NULL-venue path and blocking valid publishes.
  test("title_prefix_match uses starts_with (literal), not LIKE with wildcards", () => {
    expect(CANDIDATE_QUERY_SQL).toContain("starts_with(public.immutable_unaccent(LOWER(e.title))");
    expect(CANDIDATE_QUERY_SQL).toContain("starts_with(public.immutable_unaccent(LOWER($1))");
    expect(CANDIDATE_QUERY_SQL).not.toMatch(/LIKE\s+public\.immutable_unaccent\(LOWER\(\$1\)\)\s*\|\|\s*'%'/);
    expect(CANDIDATE_QUERY_SQL).not.toMatch(/LIKE\s+public\.immutable_unaccent\(LOWER\(e\.title\)\)\s*\|\|\s*'%'/);
  });

  test("selects the same columns Python expects", () => {
    expect(CANDIDATE_QUERY_SQL).toContain("title_similarity");
    expect(CANDIDATE_QUERY_SQL).toContain("venue_similarity");
    expect(CANDIDATE_QUERY_SQL).toContain("city_similarity");
    expect(CANDIDATE_QUERY_SQL).toContain("location_similarity");
    expect(CANDIDATE_QUERY_SQL).toContain("url_exact_match");
    expect(CANDIDATE_QUERY_SQL).toContain("datetime_distance_hours");
  });

  test("filters by p.published = TRUE and status <> 'failed'", () => {
    expect(CANDIDATE_QUERY_SQL).toContain("p.published = TRUE");
    expect(CANDIDATE_QUERY_SQL).toContain("p.status <> 'failed'");
  });

  test("orders by url_exact_match, title, venue, updated_at", () => {
    expect(CANDIDATE_QUERY_SQL).toMatch(
      /ORDER BY[\s\S]*url_exact_match DESC[\s\S]*title_similarity DESC[\s\S]*venue_similarity DESC[\s\S]*e\.updated_at DESC/,
    );
  });

  test("limits by $8", () => {
    expect(CANDIDATE_QUERY_SQL).toContain("LIMIT $8");
  });
});

describe("buildDedupeInput / hasDedupeSignals", () => {
  test("normalizes whitespace + case on title/venue/city/location", () => {
    const input = buildDedupeInput({
      event_title: "  My  Event  ",
      venue_name: "\tThe Venue\n",
      venue_city: "AMSTERDAM",
      location_hint: "  Amsterdam ",
    });
    expect(input.event_title).toBe("my event");
    expect(input.venue_name).toBe("the venue");
    expect(input.venue_city).toBe("amsterdam");
    expect(input.location_hint).toBe("amsterdam");
  });

  test("urls are sorted, lowercased, and de-duped across ticketing + user", () => {
    const input = buildDedupeInput({
      ticketing_url: "HTTPS://TICKETS.COM/a",
      user_provided_urls: [
        "https://tickets.com/a",
        "https://another.site/x",
      ],
    });
    expect(input.urls).toEqual(["https://another.site/x", "https://tickets.com/a"]);
  });

  test("hasDedupeSignals returns false when everything empty", () => {
    const input = buildDedupeInput({});
    expect(hasDedupeSignals(input)).toBe(false);
  });

  test("hasDedupeSignals returns true when any signal present", () => {
    expect(hasDedupeSignals(buildDedupeInput({ event_title: "x" }))).toBe(true);
    expect(
      hasDedupeSignals(buildDedupeInput({ user_provided_urls: ["https://a"] })),
    ).toBe(true);
  });
});

describe("computeCandidateScore", () => {
  const baseInput = buildDedupeInput({
    event_title: "my event",
    venue_name: "the venue",
    venue_city: "amsterdam",
    event_datetime: new Date("2026-04-16T18:00:00Z"),
  });

  test("URL exact match floors to DEDUP_URL_EXACT_MATCH_SCORE", () => {
    const cand = candidateFromRow({
      poster_id: "p1",
      title_similarity: 0,
      venue_similarity: 0,
      city_similarity: 0,
      location_similarity: 0,
      url_exact_match: 1,
      datetime_distance_hours: null,
    });
    const score = computeCandidateScore({
      candidate: cand,
      input: baseInput,
      dateWindowHours: 48,
    });
    expect(score).toBe(DEDUP_URL_EXACT_MATCH_SCORE);
  });

  test("single signal is capped at single-signal threshold", () => {
    const titleOnly = buildDedupeInput({ event_title: "my event" });
    const cand = candidateFromRow({
      poster_id: "p1",
      title_similarity: 1,
      venue_similarity: 0,
      city_similarity: 0,
      location_similarity: 0,
      url_exact_match: 0,
      datetime_distance_hours: null,
    });
    const score = computeCandidateScore({
      candidate: cand,
      input: titleOnly,
      dateWindowHours: 48,
    });
    expect(score).toBeLessThanOrEqual(DEDUP_SINGLE_SIGNAL_MAX_SCORE);
    expect(score).toBe(DEDUP_SINGLE_SIGNAL_MAX_SCORE);
  });

  test("title + venue + city all match → score floors at 1.0 regardless of datetime", () => {
    // 0.18: datetime no longer contributes to the score blend, so a
    // matching triple of title/venue/city produces a 1.0 score even
    // when the candidate's datetime is hours away.
    const cand = candidateFromRow({
      poster_id: "p1",
      title_similarity: 1,
      venue_similarity: 1,
      city_similarity: 1,
      location_similarity: 1,
      url_exact_match: 0,
      datetime_distance_hours: 2,
    });
    const score = computeCandidateScore({
      candidate: cand,
      input: baseInput,
      dateWindowHours: 48,
    });
    expect(score).toBeCloseTo(1.0, 6);
  });

  // Datetime is not a score component — multi-night runs of the same
  // show merge under the existing slug. Datetime stays in the
  // candidate query for windowing only.
  test("datetime alone returns 0 (no datetime weight in score blend)", () => {
    const cand = candidateFromRow({
      poster_id: "p1",
      title_similarity: 0,
      venue_similarity: 0,
      city_similarity: 0,
      location_similarity: 0,
      url_exact_match: 0,
      datetime_distance_hours: 2,
    });
    const onlyDate = buildDedupeInput({
      event_datetime: new Date("2026-04-16T18:00:00Z"),
    });
    const score = computeCandidateScore({
      candidate: cand,
      input: onlyDate,
      dateWindowHours: 48,
    });
    expect(score).toBe(0);
  });

  test("multi-night run (same title+venue, different dates, no ticketing_url) merges", () => {
    const cand = candidateFromRow({
      poster_id: "existing-night-1",
      title_similarity: 1,
      venue_similarity: 1,
      city_similarity: 1,
      location_similarity: 0,
      url_exact_match: 0,
      datetime_distance_hours: 24, // next night
      ticketing_url_differs: false,
    });
    const score = computeCandidateScore({
      candidate: cand,
      input: baseInput,
      dateWindowHours: 168,
    });
    expect(score).toBeGreaterThanOrEqual(0.95);
  });

  test("identical title + venue but different ticketing URLs → score 0 (different events)", () => {
    const cand = candidateFromRow({
      poster_id: "existing",
      title_similarity: 1,
      venue_similarity: 1,
      city_similarity: 1,
      location_similarity: 0,
      url_exact_match: 0,
      datetime_distance_hours: 0,
      ticketing_url_differs: true,
    });
    const score = computeCandidateScore({
      candidate: cand,
      input: baseInput,
      dateWindowHours: 48,
    });
    expect(score).toBe(0);
  });

  // Regression: "Cocobolo" vs "Cocobolo — Shooting From the Hip release
  // show" both published at the same venue+datetime because the candidate
  // row had NULL venue_name in search_blob, dragging venue_similarity to
  // 0.0 and pushing the metadata score below the 0.82 threshold. Fix: when
  // candidate_venue_missing is true AND the titles share a prefix, treat
  // the title as a strong match AND skip the venue component — the
  // remaining title + city + datetime signals carry the match.
  test("lifts legacy-NULL candidate with prefix-matching title above threshold", () => {
    const cocoInput = buildDedupeInput({
      event_title: "Cocobolo",
      venue_name: "EKKO",
      venue_city: "Utrecht",
      event_datetime: new Date("2026-04-22T18:30:00Z"),
    });
    // Candidate row has title prefix overlap, same city, same datetime,
    // but venue_name is missing in search_blob. pg_trgm sim is diluted.
    const candLegacyNull = candidateFromRow({
      poster_id: "p-legacy",
      title_similarity: 0.28,
      venue_similarity: 0.0,
      city_similarity: 1.0,
      location_similarity: 0.0,
      url_exact_match: 0,
      datetime_distance_hours: 0,
      candidate_venue_missing: true,
      title_prefix_match: true,
    });
    const scoreWithLegacyNull = computeCandidateScore({
      candidate: candLegacyNull,
      input: cocoInput,
      dateWindowHours: 48,
    });
    expect(scoreWithLegacyNull).toBeGreaterThan(0.82);

    // Sanity 1: candidate with real venue but different string still
    // produces a low score (no venue-component masking when candidate has
    // a venue).
    const candRealMismatch = candidateFromRow({
      poster_id: "p-real",
      title_similarity: 0.55,
      venue_similarity: 0.0,
      city_similarity: 1.0,
      location_similarity: 0.0,
      url_exact_match: 0,
      datetime_distance_hours: 0,
      candidate_venue_missing: false,
      title_prefix_match: false,
    });
    expect(
      computeCandidateScore({
        candidate: candRealMismatch,
        input: cocoInput,
        dateWindowHours: 48,
      }),
    ).toBeLessThan(0.82);

    // Sanity 2: title_prefix_match on its own (without candidate_venue_missing)
    // does NOT boost the title score — the boost is scoped to the
    // legacy-null regression path.
    const candPrefixOnly = candidateFromRow({
      poster_id: "p-prefix",
      title_similarity: 0.28,
      venue_similarity: 0.4,
      city_similarity: 1.0,
      location_similarity: 0.0,
      url_exact_match: 0,
      datetime_distance_hours: 0,
      candidate_venue_missing: false,
      title_prefix_match: true,
    });
    expect(
      computeCandidateScore({
        candidate: candPrefixOnly,
        input: cocoInput,
        dateWindowHours: 48,
      }),
    ).toBeLessThan(0.82);
  });
});
