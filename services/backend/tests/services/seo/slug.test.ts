/**
 * Slug-service tests — port of `tests/frontend/test_slug_service.py`.
 */

import { describe, expect, test } from "bun:test";

import {
  createSlug,
  isSlugMatch,
  normalizeSlugCandidate,
  parseEventSlug,
} from "../../../src/services/seo/slug";

describe("createSlug", () => {
  test("empty string returns empty", () => {
    expect(createSlug("")).toBe("");
  });

  test("simple text", () => {
    expect(createSlug("Hello World")).toBe("hello-world");
  });

  test("removes special characters", () => {
    expect(createSlug("Event @ The Club!")).toBe("event-the-club");
    expect(createSlug("DJ's Night Out")).toBe("djs-night-out");
  });

  test("normalizes unicode diacritics to ASCII", () => {
    expect(createSlug("Café München")).toBe("cafe-munchen");
    expect(createSlug("Björk Concert")).toBe("bjork-concert");
    expect(createSlug("Niño Español")).toBe("nino-espanol");
  });

  test("handles multiple spaces", () => {
    expect(createSlug("Hello    World")).toBe("hello-world");
  });

  test("handles underscores", () => {
    expect(createSlug("hello_world_event")).toBe("hello-world-event");
  });

  test("removes multiple hyphens", () => {
    expect(createSlug("Hello---World")).toBe("hello-world");
  });

  test("strips leading/trailing hyphens", () => {
    expect(createSlug("---Hello---")).toBe("hello");
    expect(createSlug("-Event-")).toBe("event");
  });

  test("max length truncation", () => {
    const longText = "This is a very long event title that should be truncated";
    const result = createSlug(longText, 20);
    expect(result.length).toBeLessThanOrEqual(20);
  });

  test("max length does not leave trailing hyphen", () => {
    const result = createSlug("Hello World Test", 11);
    expect(result.endsWith("-")).toBe(false);
  });

  test("preserves numbers", () => {
    expect(createSlug("Event 2024")).toBe("event-2024");
    expect(createSlug("80s Night")).toBe("80s-night");
  });
});

describe("parseEventSlug", () => {
  test("no suffix returns base", () => {
    const { base_slug, poster_suffix } = parseEventSlug("summer-fest");
    expect(base_slug).toBe("summer-fest");
    expect(poster_suffix).toBeNull();
  });

  test("hex suffix parsed", () => {
    const { base_slug, poster_suffix } = parseEventSlug("summer-fest-deadbeef");
    expect(base_slug).toBe("summer-fest");
    expect(poster_suffix).toBe("deadbeef");
  });

  test("hex suffix with counter parsed", () => {
    const { base_slug, poster_suffix } = parseEventSlug(
      "summer-fest-deadbeef-2",
    );
    expect(base_slug).toBe("summer-fest");
    expect(poster_suffix).toBe("deadbeef");
  });

  test("non-hex suffix ignored", () => {
    const { base_slug, poster_suffix } = parseEventSlug("summer-fest-zzzzzzzz");
    expect(base_slug).toBe("summer-fest-zzzzzzzz");
    expect(poster_suffix).toBeNull();
  });

  test("short suffix ignored", () => {
    const { base_slug, poster_suffix } = parseEventSlug("summer-fest-deadbee");
    expect(base_slug).toBe("summer-fest-deadbee");
    expect(poster_suffix).toBeNull();
  });

  test("uuid suffix with double-dash parsed", () => {
    const { base_slug, poster_suffix } = parseEventSlug(
      "amsterdam-night--00000000-0000-0000-0000-000000000001",
    );
    expect(base_slug).toBe("amsterdam-night");
    expect(poster_suffix).toBe("00000000-0000-0000-0000-000000000001");
  });
});

describe("slug matching", () => {
  test("normalizeSlugCandidate trims + slugifies", () => {
    expect(normalizeSlugCandidate("  Cool Show  ")).toBe("cool-show");
  });

  test("isSlugMatch uses shared normalization", () => {
    expect(isSlugMatch("Cool Show", "cool-show")).toBe(true);
    expect(isSlugMatch("Cool Show", "other-show")).toBe(false);
  });
});
