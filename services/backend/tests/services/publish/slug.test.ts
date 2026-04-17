/**
 * Event URL builder parity with Python's `_build_event_url`.
 */

import { describe, expect, test } from "bun:test";

import { buildEventUrl } from "../../../src/services/publish/slug";

describe("buildEventUrl", () => {
  test("formats /events/{city}/e/{title-slug}--{poster_id}/", () => {
    const url = buildEventUrl({
      posterId: "abc-123",
      title: "My Cool Event",
      venue_city: "Amsterdam",
    });
    expect(url).toBe("/events/amsterdam/e/my-cool-event--abc-123/");
  });

  test("no city → /events/e/{slug}/", () => {
    const url = buildEventUrl({
      posterId: "abc-123",
      title: "Test Event",
      venue_city: null,
    });
    expect(url).toBe("/events/e/test-event--abc-123/");
  });

  test("empty title → /events/{city}/e/{poster_id}/", () => {
    const url = buildEventUrl({
      posterId: "abc-123",
      title: "",
      venue_city: "Rotterdam",
    });
    expect(url).toBe("/events/rotterdam/e/abc-123/");
  });

  test("unicode city is slug-normalized", () => {
    const url = buildEventUrl({
      posterId: "def",
      title: "Show",
      venue_city: "Köln",
    });
    // createSlug strips diacritics → "koln"
    expect(url).toBe("/events/koln/e/show--def/");
  });

  test("leading/trailing whitespace on title + city is stripped", () => {
    const url = buildEventUrl({
      posterId: "xyz",
      title: "  Spaced Title  ",
      venue_city: "  Utrecht  ",
    });
    expect(url).toBe("/events/utrecht/e/spaced-title--xyz/");
  });
});
