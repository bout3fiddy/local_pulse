import { describe, it, expect } from "vitest";
import {
  objectToSearchParams,
  objectToQueryString,
  objectToParams,
  validateUrlFormat,
} from "./url";

describe("url utils", () => {
  describe("objectToSearchParams", () => {
    it("converts object to URLSearchParams", () => {
      const result = objectToSearchParams({ city: "amsterdam", limit: 10 });

      expect(result.get("city")).toBe("amsterdam");
      expect(result.get("limit")).toBe("10");
    });

    it("excludes null values", () => {
      const result = objectToSearchParams({ city: "amsterdam", venue: null });

      expect(result.has("city")).toBe(true);
      expect(result.has("venue")).toBe(false);
    });

    it("excludes undefined values", () => {
      const result = objectToSearchParams({
        city: "amsterdam",
        venue: undefined,
      });

      expect(result.has("venue")).toBe(false);
    });

    it("excludes empty string values", () => {
      const result = objectToSearchParams({ city: "amsterdam", venue: "" });

      expect(result.has("venue")).toBe(false);
    });

    it("handles boolean values", () => {
      const result = objectToSearchParams({ active: true, disabled: false });

      expect(result.get("active")).toBe("true");
      expect(result.get("disabled")).toBe("false");
    });
  });

  describe("objectToQueryString", () => {
    it("converts object to query string with ?", () => {
      const result = objectToQueryString({ city: "amsterdam" });

      expect(result).toBe("?city=amsterdam");
    });

    it("returns empty string for empty object", () => {
      expect(objectToQueryString({})).toBe("");
    });

    it("returns empty string when all values are null", () => {
      expect(objectToQueryString({ a: null, b: undefined })).toBe("");
    });

    it("handles multiple params", () => {
      const result = objectToQueryString({ city: "amsterdam", limit: 10 });

      expect(result).toContain("city=amsterdam");
      expect(result).toContain("limit=10");
      expect(result.startsWith("?")).toBe(true);
    });
  });

  describe("objectToParams", () => {
    it("converts object to Record<string, string>", () => {
      const result = objectToParams({ city: "amsterdam", limit: 10 });

      expect(result).toEqual({ city: "amsterdam", limit: "10" });
    });

    it("excludes null and undefined values", () => {
      const result = objectToParams({
        city: "amsterdam",
        venue: null,
        date: undefined,
      });

      expect(result).toEqual({ city: "amsterdam" });
      expect(result).not.toHaveProperty("venue");
      expect(result).not.toHaveProperty("date");
    });

    it("excludes empty strings", () => {
      const result = objectToParams({ city: "amsterdam", venue: "" });

      expect(result).not.toHaveProperty("venue");
    });
  });

  describe("validateUrlFormat", () => {
    it("returns null for valid http URL", () => {
      expect(validateUrlFormat("http://example.com")).toBeNull();
    });

    it("returns null for valid https URL", () => {
      expect(validateUrlFormat("https://example.com/path?q=1")).toBeNull();
    });

    it("returns null for empty string", () => {
      expect(validateUrlFormat("")).toBeNull();
    });

    it("returns null for whitespace-only string", () => {
      expect(validateUrlFormat("   ")).toBeNull();
    });

    it("returns error for URL without protocol", () => {
      expect(validateUrlFormat("example.com")).toBe(
        "URL must start with http:// or https://",
      );
    });

    it("returns error for ftp protocol", () => {
      expect(validateUrlFormat("ftp://example.com")).toBe(
        "URL must start with http:// or https://",
      );
    });

    it("returns error for malformed URL with valid protocol", () => {
      expect(validateUrlFormat("http://")).toBe("Please enter a valid URL");
    });

    it("trims whitespace before validating", () => {
      expect(validateUrlFormat("  https://example.com  ")).toBeNull();
    });

    it("returns null for complex valid URLs", () => {
      expect(
        validateUrlFormat("https://facebook.com/events/123456789"),
      ).toBeNull();
      expect(
        validateUrlFormat(
          "https://www.eventbrite.com/e/event-name-tickets-123",
        ),
      ).toBeNull();
    });

    it("returns error for URL with spaces in body", () => {
      expect(validateUrlFormat("https://example .com")).toBe(
        "Please enter a valid URL",
      );
    });
  });
});
