import { describe, expect, it } from "bun:test";

import { validateEventInput } from "./event-input";

const VALID_INPUT = {
  title: "Omar Souleyman",
  venue_name: "Melkweg",
  venue_city: "Amsterdam",
  event_type: "concert",
  tags: ["dabke", "techno", "energetic"],
  description: {
    intro:
      "The Syrian dabke phenomenon returns to Amsterdam with a live band and a new programme of Damascus-via-diaspora dance music.",
    lineup_focus:
      "Souleyman first toured Western audiences after a compilation lifted his cassette catalogue out of Hasakah weddings. The set leans into the keyboard-and-saz duo format that drove his early international releases. Expect mejwiz lines doubled by trance synths, dabke breakdowns, and the kind of percussive lock that asks the room to keep up. The pacing is built for sweat, not contemplation.",
    experience_focus:
      "The new live band carries an Amsterdam string quartet adapting the call-and-response sections, plus two longtime collaborators on percussion. Set times run roughly seventy minutes with a short interlude. Doors are at the front of the Melkweg Max room, with the bar staying open through the set. Bring earplugs and a willingness to move.",
  },
  performers: ["Omar Souleyman"],
  lineup_text: "Omar Souleyman with full live band, plus a local opener confirmed closer to the date.",
  pricing: { free: false, amount: 18, currency: "EUR" },
  embed_urls: [
    { url: "https://open.spotify.com/artist/0wbV1wgB1IpDFvPI8jUyak", platform: "spotify" },
  ],
  ticketing_url: "https://example.com/tickets",
  entities: [
    {
      name: "Omar Souleyman",
      entity_type: "musician",
      event_role: "headliner",
      description: "Syrian dabke vocalist.",
      links: [
        { url: "https://open.spotify.com/artist/0wbV1wgB1IpDFvPI8jUyak", type: "spotify" },
      ],
    },
  ],
  is_cancelled: false,
  is_sold_out: false,
  is_postponed: false,
  is_music_event: true,
  event_datetime_ranges: [
    { start: "2027-05-21T20:00:00+02:00", stop: "2027-05-21T23:00:00+02:00" },
  ],
};

function withDescription(overrides: Partial<typeof VALID_INPUT.description>) {
  return { ...VALID_INPUT, description: { ...VALID_INPUT.description, ...overrides } };
}

describe("validateEventInput", () => {
  it("accepts a full valid event with all three description slots", () => {
    const result = validateEventInput(VALID_INPUT);
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.data.description.intro).toBe(VALID_INPUT.description.intro);
      expect(result.data.description.lineup_focus).toBe(VALID_INPUT.description.lineup_focus);
      expect(result.data.description.experience_focus).toBe(VALID_INPUT.description.experience_focus);
    }
  });

  it("rejects a non-object payload", () => {
    const result = validateEventInput("not an object");
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.findings[0]?.field).toBe("(root)");
    }
  });

  it("rejects the legacy flat `description: string` shape with a migration hint", () => {
    const legacy = {
      ...VALID_INPUT,
      description: "Flat description string from v0.12.0.",
      description_paragraphs: ["Body paragraph."],
    };
    const result = validateEventInput(legacy);
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.findings.some((f) => /v0\.13\.0 replaced/.test(f.message))).toBe(true);
    }
  });

  it("rejects the legacy flat `description_paragraphs: string[]` shape", () => {
    const legacy = {
      ...VALID_INPUT,
      description: undefined,
      description_paragraphs: ["Body paragraph."],
    };
    delete (legacy as Record<string, unknown>).description;
    const result = validateEventInput(legacy);
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.findings.some((f) => /v0\.13\.0 replaced/.test(f.message))).toBe(true);
    }
  });

  it("rejects an empty intro", () => {
    const result = validateEventInput(withDescription({ intro: "" }));
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.findings.some((f) => f.field.startsWith("description.intro"))).toBe(true);
    }
  });

  it("rejects a whitespace-only slot (regression: must produce a sentence-count finding, not silently pass)", () => {
    // Regression for PR #146 review (Bugbot): the post-parse
    // sentence-count check used to `continue` on whitespace-only,
    // letting a draft with `intro: "   "` slip through because Zod's
    // `min(1)` only counts characters, not non-whitespace.
    // `sentenceCount("   ")` returns 0, which lands below `min` (1)
    // and produces the finding — same semantics as the old
    // `inSentenceRange` refine.
    const result = validateEventInput(withDescription({ lineup_focus: "   " }));
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(
        result.findings.some((f) => f.field === "description.lineup_focus"),
      ).toBe(true);
    }
  });

  it("rejects a 3-sentence intro (cap is 2)", () => {
    const tooLongIntro = "First sentence here. Second sentence here. Third sentence here.";
    const result = validateEventInput(withDescription({ intro: tooLongIntro }));
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(result.findings.some((f) => f.field.startsWith("description.intro"))).toBe(true);
    }
  });

  it("accepts a 1-sentence body slot (lineup_focus)", () => {
    const result = validateEventInput(
      withDescription({ lineup_focus: "Single-sentence body slot." }),
    );
    expect(result.ok).toBe(true);
  });

  it("rejects a 5-sentence experience_focus (cap is 4)", () => {
    const fiveSentences = "One. Two more. Three more. Four more. Five more.";
    const result = validateEventInput(
      withDescription({ experience_focus: fiveSentences }),
    );
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(
        result.findings.some((f) => f.field.startsWith("description.experience_focus")),
      ).toBe(true);
    }
  });

  it("rejects a missing slot (omitted lineup_focus)", () => {
    const partial = {
      ...VALID_INPUT,
      description: {
        intro: VALID_INPUT.description.intro,
        experience_focus: VALID_INPUT.description.experience_focus,
      },
    };
    const result = validateEventInput(partial);
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(
        result.findings.some((f) => f.field.includes("description.lineup_focus")),
      ).toBe(true);
    }
  });

  it("rejects an unknown field on the description block", () => {
    const result = validateEventInput({
      ...VALID_INPUT,
      description: { ...VALID_INPUT.description, footer: "extra" },
    });
    expect(result.ok).toBe(false);
    if (!result.ok) {
      expect(
        result.findings.some((f) => f.field.includes("description.footer")),
      ).toBe(true);
    }
  });
});
