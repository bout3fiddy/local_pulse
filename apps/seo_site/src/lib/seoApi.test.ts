import { describe, expect, it } from "bun:test";
import { normalizePathname, resolveCanonicalRedirectPath } from "./seoApi";

describe("seoApi path normalization", () => {
  it("normalizes trailing slashes and query strings", () => {
    expect(normalizePathname("/events/utrecht/e/test/")).toBe("/events/utrecht/e/test");
    expect(normalizePathname("/events/utrecht/e/test/?utm=1")).toBe("/events/utrecht/e/test");
    expect(normalizePathname("https://localpulse.nl/events/e/test/")).toBe("/events/e/test");
  });

  it("normalizes blank paths to root", () => {
    expect(normalizePathname("")).toBe("/");
    expect(normalizePathname("   ")).toBe("/");
  });
});

describe("resolveCanonicalRedirectPath", () => {
  it("returns null when request path already matches canonical", () => {
    expect(resolveCanonicalRedirectPath("/events/utrecht/e/test/", "/events/utrecht/e/test/")).toBe(
      null,
    );
    expect(resolveCanonicalRedirectPath("/events/utrecht/e/test", "/events/utrecht/e/test/")).toBe(
      null,
    );
  });

  it("returns canonical path when request path differs", () => {
    expect(
      resolveCanonicalRedirectPath(
        "/events/netherlands/e/test/",
        "/events/utrecht/e/test/",
      ),
    ).toBe("/events/utrecht/e/test/");
  });
});
