import { describe, expect, it } from "bun:test";

import { sentenceCount } from "./sentences";

describe("sentenceCount", () => {
  it("returns 0 for empty / whitespace input", () => {
    expect(sentenceCount("")).toBe(0);
    expect(sentenceCount("   ")).toBe(0);
    expect(sentenceCount("\n\n")).toBe(0);
  });

  it("counts a single sentence", () => {
    expect(sentenceCount("Doors at 19.30.")).toBe(1);
    expect(sentenceCount("One short hook")).toBe(1);
  });

  it("counts two sentences", () => {
    expect(sentenceCount("First sentence. Second one.")).toBe(2);
    expect(sentenceCount("Question? Answer.")).toBe(2);
  });

  it("counts decimals inside a sentence as part of that sentence", () => {
    expect(sentenceCount("Tickets are 12.50.")).toBe(1);
    expect(sentenceCount("Doors at 19.30 EUR. One ticket.")).toBe(2);
  });

  it("counts an abbreviation-style period as a sentence break (ICU behaviour)", () => {
    // ICU's English segmenter has no abbreviation list, so `Mr.` and
    // `feat.` produce a sentence boundary. Documenting the behaviour
    // here so an agent debugging a paragraph that exceeds the cap sees
    // why — abbreviations cost a sentence under the structural gate.
    expect(sentenceCount("Mr. Stone plays. Doors are open.")).toBeGreaterThanOrEqual(2);
  });

  it("does not over-count ellipsis", () => {
    // ICU groups the trailing clause with the ellipsis-terminated one.
    // The cap is upper-bound only — under-counting here is fine; we're
    // guarding against accidentally inflating the sentence count past
    // the editorial 1-4 cap.
    expect(sentenceCount("Wait for it... here we go.")).toBeLessThanOrEqual(2);
  });

  it("counts a four-sentence body paragraph as four", () => {
    const paragraph =
      "Souleyman first toured Western audiences after a compilation lifted his cassette catalogue out of Hasakah weddings. The set leans into the keyboard-and-saz duo format that drove his early international releases. Expect mejwiz lines doubled by trance synths, dabke breakdowns, and the kind of percussive lock that asks the room to keep up. The pacing is built for sweat, not contemplation.";
    expect(sentenceCount(paragraph)).toBe(4);
  });
});
