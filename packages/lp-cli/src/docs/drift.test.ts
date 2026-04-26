import { describe, expect, it } from "bun:test";

import {
  MAX_PARAGRAPH_SENTENCES,
  MIN_DESCRIPTION_PARAGRAPHS,
  MIN_PARAGRAPH_SENTENCES,
  MIN_TAGS_COUNT,
} from "../lib/audit/event-draft-audit";

import { COMMANDS } from "./commands";
import { HELP_TEXTS } from "./help-texts";

// Catch the staleness classes a third-party "audit" report described as
// "patched" but never actually merged (see /Users/.../local_pulse history,
// April 2026). These guards make the next regression a build failure rather
// than a polite review comment.

const flatten = (value: unknown): string[] => {
  if (typeof value === "string") return [value];
  if (Array.isArray(value)) return value.flatMap(flatten);
  if (value && typeof value === "object") return Object.values(value).flatMap(flatten);
  return [];
};

const COMMAND_STRINGS: string[] = COMMANDS.flatMap(flatten);
const HELP_STRINGS: string[] = Object.values(HELP_TEXTS);
const ALL_DOC_STRINGS: string[] = [...COMMAND_STRINGS, ...HELP_STRINGS];

const stringsContaining = (needle: string | RegExp): string[] =>
  ALL_DOC_STRINGS.filter((s) =>
    typeof needle === "string" ? s.includes(needle) : needle.test(s),
  );

describe("docs ↔ runtime drift guards", () => {
  describe("paragraph rule wording", () => {
    it("never advertises the deleted '2–3 sentences' rule", () => {
      expect(stringsContaining("2–3 sentences")).toEqual([]);
      expect(stringsContaining("2-3 sentences")).toEqual([]);
    });

    it("never advertises the deleted ≤60 words / ≤200 chars ceilings", () => {
      expect(stringsContaining("≤60 words")).toEqual([]);
      expect(stringsContaining("≤200 chars")).toEqual([]);
    });

    it("the published rule reflects the current MIN/MAX_PARAGRAPH_SENTENCES constants", () => {
      // If an editor ever changes the runtime constants away from 4–5
      // without updating the rule string, this test fires. The rule
      // appears in `commands.ts` checklists and `help-texts.ts` quality
      // checklists; both should stay in sync.
      const expected = `${MIN_PARAGRAPH_SENTENCES}–${MAX_PARAGRAPH_SENTENCES} sentences`;
      const hits = stringsContaining(expected);
      expect(hits.length).toBeGreaterThan(0);
    });

    it("the published rule cites the current MIN_DESCRIPTION_PARAGRAPHS floor", () => {
      const expected = `at least ${MIN_DESCRIPTION_PARAGRAPHS} paragraph`;
      const hits = stringsContaining(expected);
      expect(hits.length).toBeGreaterThan(0);
    });
  });

  describe("drafts lint exit-code wording", () => {
    const lintHelp = HELP_TEXTS["drafts.lint"];

    it("does not claim audit warnings are non-fatal", () => {
      expect(lintHelp).toBeDefined();
      expect(lintHelp).not.toContain("non-fatal");
      expect(lintHelp).not.toContain("Audit may have warnings");
    });

    it("documents that any finding (audit / poster / schema / unreadable file) exits 1", () => {
      expect(lintHelp).toMatch(/audit findings/i);
      expect(lintHelp).toMatch(/poster findings/i);
    });
  });

  describe("noun-verb command surface", () => {
    // Root-verb forms (`localpulse publish`, `localpulse search`,
    // `localpulse edit`) were retired in 0.12.0 and are now hard-rejected
    // by the runtime. They MUST NOT appear in documented examples or
    // checklists, but the `localpulse events publish` form (and equivalent)
    // must still be present.
    const rootVerb = (verb: string) =>
      new RegExp(String.raw`\blocalpulse ${verb}\b(?!\w)`, "g");
    const isStaleHit = (verb: string) => (s: string) => {
      const cleaned = s.replace(
        new RegExp(String.raw`localpulse events ${verb}`, "g"),
        "",
      );
      return rootVerb(verb).test(cleaned);
    };

    it("never advertises `localpulse publish` (root form)", () => {
      const hits = ALL_DOC_STRINGS.filter(isStaleHit("publish"));
      expect(hits).toEqual([]);
    });

    it("never advertises `localpulse search` (root form)", () => {
      const hits = ALL_DOC_STRINGS.filter(isStaleHit("search"));
      expect(hits).toEqual([]);
    });

    it("never advertises `localpulse edit` (root form)", () => {
      const hits = ALL_DOC_STRINGS.filter(isStaleHit("edit"));
      expect(hits).toEqual([]);
    });

    it("still advertises the canonical `localpulse events publish` form", () => {
      const hits = stringsContaining("localpulse events publish");
      expect(hits.length).toBeGreaterThan(0);
    });
  });

  describe("music embed rule wording", () => {
    // The audit allows EXACTLY ONE headliner embed, not "at least one".
    // Catch checklist drift toward the looser, incorrect framing.
    it("never advertises 'at least one' for music embeds", () => {
      const looseEmbedHits = ALL_DOC_STRINGS.filter((s) =>
        /music events? carry at least one/i.test(s),
      );
      expect(looseEmbedHits).toEqual([]);
    });
  });

  describe("tag count rule", () => {
    it("references the current MIN_TAGS_COUNT floor", () => {
      const tagFloor = `≥${MIN_TAGS_COUNT} tags`;
      const altFloor = `at least ${MIN_TAGS_COUNT} tags`;
      const hits = ALL_DOC_STRINGS.filter(
        (s) => s.includes(tagFloor) || s.includes(altFloor),
      );
      expect(hits.length).toBeGreaterThan(0);
    });
  });
});
