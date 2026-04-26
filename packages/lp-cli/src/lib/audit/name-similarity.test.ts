import { describe, expect, it } from "bun:test";

import {
  findMissingEntityCoverage,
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

  it("replaces & / + with 'and' and collapses whitespace", () => {
    expect(normalizePerformerName("Simon & Garfunkel")).toBe("simon and garfunkel");
    expect(normalizePerformerName("Foo  +  Bar")).toBe("foo and bar");
  });

  it("does not strip stage-name prefixes (no scene-specific vocabulary)", () => {
    // Regression: prior implementation stripped a hardcoded list of
    // English/electronic-music/hip-hop prefixes (`DJ `, `MC `,
    // `feat. `, `ft. `, `live: `). That list privileged certain scenes
    // and languages over others, which AGENTS.md forbids
    // (entity vocabulary is strictly free-form). The normalizer must
    // now leave these tokens intact.
    expect(normalizePerformerName("DJ Aizy")).toBe("dj aizy");
    expect(normalizePerformerName("MC Foo")).toBe("mc foo");
    expect(normalizePerformerName("feat. Mary J")).toBe("feat. mary j");
    expect(normalizePerformerName("ft. Sam")).toBe("ft. sam");
    expect(normalizePerformerName("Live: Hold Steady")).toBe("live: hold steady");
  });

  it("returns empty string for blank input", () => {
    expect(normalizePerformerName("")).toBe("");
    expect(normalizePerformerName("   ")).toBe("");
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

  it("matches across case and surrounding whitespace", () => {
    const missing = findMissingEntityCoverage(
      ["  Sona Jobarteh  "],
      ["sona jobarteh"],
    );
    expect(missing).toEqual([]);
  });

  it("matches across accent folding", () => {
    const missing = findMissingEntityCoverage(
      ["Toumani Diabaté"],
      ["Toumani Diabate"],
    );
    expect(missing).toEqual([]);
  });

  it("matches across `&` / `+` ↔ `and`", () => {
    const missing = findMissingEntityCoverage(
      ["Simon & Garfunkel", "Foo + Bar"],
      ["simon and garfunkel", "Foo and Bar"],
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

  it("flags performers with no exact match (no scene vocabulary)", () => {
    // Regression: the prior fuzzy implementation stripped `DJ ` /
    // `MC ` / `feat. ` / `ft. ` / `live: ` so e.g. "DJ Aizy" matched
    // an entity named "Aizy". That hardcoded vocabulary privileged
    // English/electronic-music/hip-hop conventions and is removed.
    // The audit now enforces mirroring: if the performer is "DJ Aizy"
    // the entity name must also be "DJ Aizy" (modulo case + accents +
    // `&`/`+` ↔ `and`).
    const missing = findMissingEntityCoverage(
      ["DJ Aizy", "MC Foo", "feat. Mary J", "ft. Sam", "Live: Hold Steady"],
      ["Aizy", "Foo", "Mary J", "Sam", "Hold Steady"],
    );
    expect(missing).toEqual([
      "DJ Aizy",
      "MC Foo",
      "feat. Mary J",
      "ft. Sam",
      "Live: Hold Steady",
    ]);
  });

  it("flags performers with a typo (no fuzzy tolerance)", () => {
    // Regression: prior implementation accepted Dice's coefficient
    // ≥ 0.6 so `"Aizy"` ↔ `"Aizyy"` matched. The audit now requires
    // exact equality after normalize.
    const missing = findMissingEntityCoverage(["Aizy"], ["Aizyy"]);
    expect(missing).toEqual(["Aizy"]);
  });

  it("flags performers with no related entity", () => {
    const missing = findMissingEntityCoverage(
      ["Aizy", "Nina Sanetti"],
      ["Unrelated"],
    );
    expect(missing).toEqual(["Aizy", "Nina Sanetti"]);
  });

  it("ignores blank/whitespace-only performers", () => {
    const missing = findMissingEntityCoverage(["", "  "], []);
    expect(missing).toEqual([]);
  });
});
