/**
 * Event URL builder - exercises the contract-level slug grammar via
 * the publish-side `buildEventUrl` wrapper. The regression tests below
 * assert that publish and SEO produce byte-equal canonical URLs for
 * the same row — they must share the `citySlugFromLocation` fallback.
 */

import { describe, expect, test } from "bun:test";

import { buildEventUrl } from "../../../src/services/publish/slug";
import { buildEventPathFromSearchBlob } from "../../../src/services/seo/url";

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

  // --------------------------------------------------------------------------
  // Regression: publish URL must equal SEO canonical for every row
  // shape. Publish must delegate to the same grammar as SEO; dropping
  // the location fallback splits the URLs in two.
  // --------------------------------------------------------------------------

  test("null venue_city + parseable venue_address matches SEO canonical", () => {
    const publishUrl = buildEventUrl({
      posterId: "abc-123",
      title: "Summer Fest",
      venue_city: null,
      venue_address: "Weteringschans 6-8, Amsterdam, Netherlands",
      venue_name: "Paradiso",
    });
    const seoUrl = buildEventPathFromSearchBlob({
      posterId: "abc-123",
      searchBlob: {
        title: "Summer Fest",
        venue_city: null,
        venue_address: "Weteringschans 6-8, Amsterdam, Netherlands",
        venue_name: "Paradiso",
      },
    });
    expect(publishUrl).toBe(seoUrl);
    expect(publishUrl).toBe("/events/amsterdam/e/summer-fest--abc-123/");
  });

  test("2-part venue_address + matching venue_name matches SEO canonical", () => {
    const publishUrl = buildEventUrl({
      posterId: "abc-123",
      title: "Summer Fest",
      venue_city: null,
      venue_address: "Paradiso, Amsterdam",
      venue_name: "Paradiso",
    });
    const seoUrl = buildEventPathFromSearchBlob({
      posterId: "abc-123",
      searchBlob: {
        title: "Summer Fest",
        venue_city: null,
        venue_address: "Paradiso, Amsterdam",
        venue_name: "Paradiso",
      },
    });
    expect(publishUrl).toBe(seoUrl);
    expect(publishUrl).toBe("/events/amsterdam/e/summer-fest--abc-123/");
  });

  test("explicit venue_city still wins when venue_address disagrees", () => {
    const publishUrl = buildEventUrl({
      posterId: "abc-123",
      title: "Summer Fest",
      venue_city: "Rotterdam",
      venue_address: "Street, Amsterdam, Netherlands",
      venue_name: "Paradiso",
    });
    const seoUrl = buildEventPathFromSearchBlob({
      posterId: "abc-123",
      searchBlob: {
        title: "Summer Fest",
        venue_city: "Rotterdam",
        venue_address: "Street, Amsterdam, Netherlands",
        venue_name: "Paradiso",
      },
    });
    expect(publishUrl).toBe(seoUrl);
    expect(publishUrl).toBe("/events/rotterdam/e/summer-fest--abc-123/");
  });
});
