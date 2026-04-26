import { describe, expect, it } from "bun:test";

import {
  diceCoefficient,
  findMissingEntityCoverage,
  NAME_PARITY_DICE_THRESHOLD,
  normalizePerformerName,
} from "./name-similarity";

describe("normalizePerformerName", () => {
  it("lowercases and trims", () => {
    expect(normalizePerformerName("  Sona Jobarteh  ")).toBe("sona jobarteh");
  });

  it("folds accents to ASCII", () => {
    expect(normalizePerformerName("Café Rouge")).toBe("cafe rouge");
    expect(normalizePerformerName("Toumani Diabaté")).toBe("toumani diabate");
  });

  it("strips stage-name prefixes", () => {
    expect(normalizePerformerName("DJ Aizy")).toBe("aizy");
    expect(normalizePerformerName("MC Foo")).toBe("foo");
    expect(normalizePerformerName("feat. Mary J")).toBe("mary j");
    expect(normalizePerformerName("ft. Sam")).toBe("sam");
  });

  it("only strips a leading prefix, not embedded matches", () => {
    expect(normalizePerformerName("Lonely DJ Trio")).toBe("lonely dj trio");
  });

  it("replaces & / + with 'and' and collapses whitespace", () => {
    expect(normalizePerformerName("Simon & Garfunkel")).toBe("simon and garfunkel");
    expect(normalizePerformerName("Foo  +  Bar")).toBe("foo and bar");
  });

  it("returns empty string for blank input", () => {
    expect(normalizePerformerName("")).toBe("");
    expect(normalizePerformerName("   ")).toBe("");
  });
});

describe("diceCoefficient", () => {
  it("returns 1.0 for identical non-empty strings", () => {
    expect(diceCoefficient("aizy", "aizy")).toBe(1);
  });

  it("returns 0.0 for empty inputs", () => {
    expect(diceCoefficient("", "aizy")).toBe(0);
    expect(diceCoefficient("aizy", "")).toBe(0);
  });

  it("scores a single-character typo well above the threshold", () => {
    expect(diceCoefficient("aizy", "aizyy")).toBeGreaterThanOrEqual(
      NAME_PARITY_DICE_THRESHOLD,
    );
  });

  it("scores unrelated short names below the threshold", () => {
    expect(diceCoefficient("aizy", "kingsday")).toBeLessThan(
      NAME_PARITY_DICE_THRESHOLD,
    );
  });

  it("scores partial-prefix overlap below 1.0", () => {
    const score = diceCoefficient("alkerdeel", "alker");
    expect(score).toBeLessThan(1);
    expect(score).toBeGreaterThan(0);
  });

  it("returns 1.0 when both inputs are the same single character (Dutch hip-hop artist Q)", () => {
    expect(diceCoefficient("q", "q")).toBe(1);
  });

  it("returns 0.0 when one side is a single character and the other is longer", () => {
    expect(diceCoefficient("q", "queen")).toBe(0);
  });
});

describe("findMissingEntityCoverage", () => {
  it("returns empty when every performer has a matching entity", () => {
    const missing = findMissingEntityCoverage(
      ["Sona Jobarteh", "Omar Souleyman"],
      ["Sona Jobarteh", "Omar Souleyman"],
    );
    expect(missing).toEqual([]);
  });

  it("returns empty when entities differ only by stage-name prefix", () => {
    const missing = findMissingEntityCoverage(
      ["DJ Aizy", "MC Foo"],
      ["Aizy", "Foo"],
    );
    expect(missing).toEqual([]);
  });

  it("returns empty when entities differ only by accent folding", () => {
    const missing = findMissingEntityCoverage(
      ["Toumani Diabaté"],
      ["Toumani Diabate"],
    );
    expect(missing).toEqual([]);
  });

  it("flags every performer when entities is empty", () => {
    const missing = findMissingEntityCoverage(
      ["Aizy", "Fabel", "Nina Sanetti"],
      [],
    );
    expect(missing).toEqual(["Aizy", "Fabel", "Nina Sanetti"]);
  });

  it("flags performers without a fuzzy match", () => {
    const missing = findMissingEntityCoverage(
      ["DJ Aizy", "Nina Sanetti"],
      [{ name: "Unrelated" }].map((e) => e.name),
    );
    expect(missing).toEqual(["DJ Aizy", "Nina Sanetti"]);
  });

  it("accepts a typo within the Dice threshold", () => {
    const missing = findMissingEntityCoverage(["Aizy"], ["Aizyy"]);
    expect(missing).toEqual([]);
  });

  it("ignores blank/whitespace-only performers", () => {
    const missing = findMissingEntityCoverage(["", "  "], []);
    expect(missing).toEqual([]);
  });
});
