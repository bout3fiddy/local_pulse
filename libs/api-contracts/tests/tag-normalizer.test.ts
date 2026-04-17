/**
 * Port of `tests/shared/test_tag_normalizer.py` — public behaviour only.
 */
import { describe, expect, it } from "bun:test";

import {
  MAX_NORMALIZED_TAGS,
  MAX_TAG_LENGTH,
  normalizeTag,
  normalizeTags,
} from "../src/shared/tags";

describe("normalizeTag", () => {
  it("strips and lowercases", () => {
    expect(normalizeTag("  Jazz  ")).toBe("jazz");
  });

  it("hyphenates whitespace", () => {
    expect(normalizeTag("Drum and Bass")).toBe("drum-and-bass");
  });

  it("drops punctuation", () => {
    expect(normalizeTag("Hip-Hop!!")).toBe("hip-hop");
  });

  it("returns null for empty", () => {
    expect(normalizeTag("")).toBeNull();
    expect(normalizeTag("   ")).toBeNull();
    expect(normalizeTag(null)).toBeNull();
  });

  it("truncates long input", () => {
    const long = "x".repeat(MAX_TAG_LENGTH + 50);
    const normalized = normalizeTag(long);
    expect(normalized).not.toBeNull();
    expect(normalized!.length).toBe(MAX_TAG_LENGTH);
  });

  it("keeps ampersand", () => {
    expect(normalizeTag("Drum & Bass")).toBe("drum-&-bass");
  });

  it("strips emoji", () => {
    expect(normalizeTag("Techno 🎉")).toBe("techno");
  });
});

describe("normalizeTags", () => {
  it("dedupes case-insensitive", () => {
    expect(normalizeTags(["Jazz", "jazz", "JAZZ", "Funk"])).toEqual(["jazz", "funk"]);
  });

  it("preserves first-occurrence order", () => {
    expect(normalizeTags(["Funk", "Jazz", "Funk"])).toEqual(["funk", "jazz"]);
  });

  it("caps at MAX_NORMALIZED_TAGS", () => {
    const inputs = Array.from({ length: MAX_NORMALIZED_TAGS + 10 }, (_, i) => `tag${i}`);
    expect(normalizeTags(inputs)).toHaveLength(MAX_NORMALIZED_TAGS);
  });

  it("handles null and non-strings", () => {
    expect(normalizeTags(null)).toEqual([]);
    expect(normalizeTags([null, "", "  ", "Pop"])).toEqual(["pop"]);
  });

  it("drops empty-after-cleaning entries", () => {
    expect(normalizeTags(["!!!", "???", "Rock"])).toEqual(["rock"]);
  });
});
