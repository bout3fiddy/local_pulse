/**
 * Regression tests for `resolveRedirectUrl`.
 *
 * Codex P2: the helper only handled `Location` values starting with
 * `/` and returned other relative values unchanged. RFC 7231 allows
 * `../next`, `foo`, protocol-relative `//other.example`, and the full
 * absolute form. After the fix, every RFC-valid relative reference
 * resolves against the current hop URL.
 */

import { describe, expect, test } from "bun:test";

import { resolveRedirectUrl } from "../../src/shared/fetch";

describe("resolveRedirectUrl", () => {
  test("absolute Location is returned unchanged", () => {
    expect(
      resolveRedirectUrl(
        "https://a.example/one",
        "https://b.example/two",
      ),
    ).toBe("https://b.example/two");
  });

  test("root-relative Location is resolved against origin", () => {
    expect(
      resolveRedirectUrl(
        "https://a.example/one/two",
        "/next",
      ),
    ).toBe("https://a.example/next");
  });

  test("relative Location without leading slash is resolved against path", () => {
    // Regression: `foo` used to be returned as-is (then failed URL
    // parsing on the next iteration of safeFetch).
    expect(
      resolveRedirectUrl(
        "https://a.example/one/",
        "foo",
      ),
    ).toBe("https://a.example/one/foo");
  });

  test("`../next` resolves via base-URL dot-segment traversal", () => {
    // Regression: `../next` was passed through verbatim and then
    // validateUrlSafe would reject it as a non-URL.
    expect(
      resolveRedirectUrl(
        "https://a.example/one/two/three",
        "../next",
      ),
    ).toBe("https://a.example/one/next");
  });

  test("protocol-relative `//other.example` keeps the scheme", () => {
    expect(
      resolveRedirectUrl(
        "https://a.example/one",
        "//other.example/next",
      ),
    ).toBe("https://other.example/next");
  });
});
