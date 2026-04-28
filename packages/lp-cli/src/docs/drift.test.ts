import { describe, expect, it } from "bun:test";

import { auditEventDraftData } from "../lib/audit/event-draft-audit";
import {
  BODY_MAX_SENTENCES,
  BODY_MIN_SENTENCES,
  INTRO_MAX_SENTENCES,
  INTRO_MIN_SENTENCES,
  MIN_TAGS_COUNT,
  REQUIRED_DESCRIPTION_PARAGRAPHS,
} from "../lib/audit/event-draft-audit";
import {
  AUDIT_RULES,
  isAuditRuleId,
} from "@localpulse/api-contracts/audit";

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

  describe("audit-rule registry ↔ runtime alignment", () => {
    // Every emitted finding is tagged with a rule_id by the `finding(...)`
    // factory; the factory throws if the id isn't in `AUDIT_RULES`. These
    // probes drive the runtime through a payload that triggers a broad
    // cross-section of audit functions and assert every emitted finding
    // resolves to a registered rule. Adding a new audit function without a
    // matching `AUDIT_RULES` entry surfaces here as a thrown error during
    // the audit run, not a silent gap.

    it("every finding emitted by a fixture sweep carries a registered rule_id", () => {
      const fixtures = buildFindingFixtures();
      const seenRuleIds = new Set<string>();
      for (const fixture of fixtures) {
        const result = auditEventDraftData(fixture);
        for (const f of result.findings) {
          expect(isAuditRuleId(f.rule_id)).toBe(true);
          expect(typeof f.inline_rule).toBe("string");
          expect(f.inline_rule.length).toBeGreaterThan(0);
          expect(typeof f.charter_anchor).toBe("string");
          expect(f.charter_anchor.length).toBeGreaterThan(0);
          seenRuleIds.add(f.rule_id);
        }
      }
      // Sanity: the sweep should hit at least a dozen distinct rules.
      // If this drops, the fixtures aren't exercising enough audit
      // functions and the alignment guard is too narrow.
      expect(seenRuleIds.size).toBeGreaterThanOrEqual(12);
    });

    it("AUDIT_RULES is non-trivial (≥40 entries)", () => {
      // Sanity floor: the registry should have roughly one entry per
      // distinct emitted finding (~60). Below 40 is a sign someone
      // squashed entries inadvertently.
      expect(AUDIT_RULES.length).toBeGreaterThanOrEqual(40);
    });
  });
});

// Minimal fixture set that exercises a wide cross-section of audit
// functions. Each entry is a deliberately-broken event draft that
// triggers one or more audit rules; the registry alignment test above
// walks every emitted finding and verifies its rule_id is registered.
function buildFindingFixtures(): Array<Parameters<typeof auditEventDraftData>[0]> {
  const baseFutureDate = "2099-01-01T20:00+01:00";
  const baseRange = { start: baseFutureDate, stop: "2099-01-01T22:00+01:00" };
  return [
    // Empty / placeholder draft — fires core, discovery, content rules.
    {
      title: "tbd",
      venue_name: "x",
      venue_city: "",
      event_type: "",
      tags: [],
      event_datetime_ranges: [baseRange],
      description: "",
      description_paragraphs: ["", ""],
      performers: [],
      entities: [],
      embed_urls: [],
      lineup_text: "",
      pricing: null,
      ticketing_url: null,
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
      is_music_event: true,
    },
    // Past datetime — fires `core.datetime_in_past`.
    {
      title: "Past Event Title Going",
      venue_name: "Real Venue",
      venue_city: "Amsterdam",
      event_type: "concert",
      tags: ["techno", "club", "live"],
      event_datetime_ranges: [
        { start: "2020-01-01T20:00+01:00", stop: "2020-01-01T22:00+01:00" },
      ],
      description:
        "A long enough description hook that clears the substantiveness floor for the audit.",
      description_paragraphs: [
        "Body paragraph one with enough words to clear the substantiveness audit floor.",
        "Body paragraph two with different content from paragraph one and the intro hook.",
      ],
      performers: ["Artist Name"],
      entities: [
        {
          name: "Artist Name",
          entity_type: "performer",
          event_role: "headliner",
          description: "A short bio for the artist.",
          links: [{ type: "spotify", url: "https://open.spotify.com/artist/abcdefghijklmnopqrstuv" }],
        },
      ],
      embed_urls: [
        { platform: "spotify", url: "https://open.spotify.com/artist/abcdefghijklmnopqrstuv" },
      ],
      lineup_text: "Doors 20:00 — Artist Name 21:00",
      pricing: { free: false, amount: 25, currency: "EUR" },
      ticketing_url: "https://example.com/tickets",
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
      is_music_event: true,
    },
    // Banned-voice phrase + em-dash + venue echo — voice / paragraphs / integrity.
    {
      title: "Some Concert",
      venue_name: "Melkweg",
      venue_city: "Amsterdam",
      event_type: "concert",
      tags: ["melkweg", "amsterdam", "concert"],
      event_datetime_ranges: [baseRange],
      description: "Get ready for an incredible night with Melkweg's iconic lineup featuring real talent.",
      description_paragraphs: [
        "Don't miss this magical experience — a celebration of unforgettable music.",
        "The ultimate experience awaits — prepare to be mesmerised by world-class talent.",
      ],
      performers: ["Some Artist"],
      entities: [],
      embed_urls: [],
      lineup_text: "TBA",
      pricing: { free: true },
      ticketing_url: "https://example.com/tickets",
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
      is_music_event: true,
    },
    // Music-event flag false but music-platform link in entities + embeds — integrity.
    {
      title: "Spoken Word Night Real Title",
      venue_name: "Some Café",
      venue_city: "Utrecht",
      event_type: "talk",
      tags: ["spoken-word", "literature", "evening"],
      event_datetime_ranges: [baseRange],
      description:
        "A spoken-word evening with three poets sharing new work and a discussion afterwards.",
      description_paragraphs: [
        "First paragraph that explains the programme structure of the night.",
        "Second paragraph naming the room character and audience format you can expect.",
      ],
      performers: ["Poet One"],
      entities: [
        {
          name: "Poet One",
          entity_type: "performer",
          event_role: "speaker",
          description: "Bio.",
          links: [{ type: "spotify", url: "https://open.spotify.com/artist/abcdefghijklmnopqrstuv" }],
        },
      ],
      embed_urls: [
        { platform: "spotify", url: "https://open.spotify.com/artist/abcdefghijklmnopqrstuv" },
      ],
      lineup_text: "Three poets, one host, q&a after",
      pricing: { free: true },
      ticketing_url: null,
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
      is_music_event: false,
    },
  ];
}
