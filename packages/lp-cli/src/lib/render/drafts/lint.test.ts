import { describe, expect, it } from "bun:test";

import type { DraftSummaryCard, PosterAuditFinding } from "../../audit";
import { makeStyles } from "../styles";
import { formatLintOutput, formatPosterFindings } from "./lint";

const STYLES_OFF = makeStyles(false);
const STYLES_ON = makeStyles(true);

const card: DraftSummaryCard = {
  paragraphs: { count: 0, max_sentences: 0, max_words: 0, max_chars: 0 },
  entities: { count: 0, with_links: 0 },
  embeds: 0,
  top_suggestions: [],
};

const posterFinding: PosterAuditFinding = {
  vector: "too_small",
  file: "p.jpg",
  message: "Below minimum dimensions.",
  action: "Use a poster ≥ 800px wide.",
  observed: { width: 200 },
};

describe("formatLintOutput", () => {
  it("renders the clean-pass header line", () => {
    const out = formatLintOutput({
      path: "ev.json",
      card,
      posterFindings: [],
      allFindings: [],
      pass: true,
      styles: STYLES_OFF,
    });
    expect(out).toContain("Lint: ev.json");
    expect(out).toContain("Schema: valid");
    expect(out).toContain("Audit: clean");
  });

  it("renders poster-content findings section when present", () => {
    const out = formatLintOutput({
      path: "ev.json",
      card,
      posterFindings: [posterFinding],
      allFindings: [],
      pass: false,
      styles: STYLES_OFF,
    });
    expect(out).toContain("Poster content findings (lint blocking):");
    expect(out).toContain("[too_small]");
    expect(out).toContain("p.jpg");
  });
});

describe("formatPosterFindings", () => {
  it("emits empty string when there are no findings", () => {
    expect(formatPosterFindings([], STYLES_OFF)).toBe("");
  });

  it("emits ANSI when styles enabled", () => {
    expect(formatPosterFindings([posterFinding], STYLES_ON)).toContain("\x1b[");
  });
});
