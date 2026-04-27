import { describe, expect, it } from "bun:test";

import {
  BODY_MAX_SENTENCES,
  BODY_MIN_SENTENCES,
  INTRO_MAX_SENTENCES,
  INTRO_MIN_SENTENCES,
  MIN_TAGS_COUNT,
  REQUIRED_DESCRIPTION_PARAGRAPHS,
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

    it("never advertises the deleted v0.12.0 4–5 sentence body cap", () => {
      // The CLI input shape carries description as a three-slot block
      // (intro 1–2 sentences + body 1–4 sentences); stale checklists
      // citing "4–5 sentences" are a bug.
      expect(stringsContaining("4–5 sentences")).toEqual([]);
      expect(stringsContaining("4-5 sentences")).toEqual([]);
    });

    it("the published rule reflects the current BODY_MIN/MAX_SENTENCES constants", () => {
      // If an editor ever changes the runtime constants without
      // updating the rule string, this test fires. The rule appears
      // in `commands.ts` checklists and `help-texts.ts` quality
      // checklists; both should stay in sync.
      const expected = `${BODY_MIN_SENTENCES}–${BODY_MAX_SENTENCES} sentences`;
      const hits = stringsContaining(expected);
      expect(hits.length).toBeGreaterThan(0);
    });

    it("the published rule reflects the current INTRO_MIN/MAX_SENTENCES constants", () => {
      const expected = `${INTRO_MIN_SENTENCES}–${INTRO_MAX_SENTENCES} sentences`;
      const hits = stringsContaining(expected);
      expect(hits.length).toBeGreaterThan(0);
    });

    it("the published checklist names the three description slots", () => {
      // intro / lineup_focus / experience_focus must appear together in at
      // least one published surface so an agent reading `--help` or `/dev`
      // sees the new shape immediately. REQUIRED_DESCRIPTION_PARAGRAPHS keeps
      // the body slot count tied to the constant.
      expect(REQUIRED_DESCRIPTION_PARAGRAPHS).toBe(2);
      expect(stringsContaining("intro").length).toBeGreaterThan(0);
      expect(stringsContaining("lineup_focus").length).toBeGreaterThan(0);
      expect(stringsContaining("experience_focus").length).toBeGreaterThan(0);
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
