import { afterEach, beforeEach, describe, expect, it } from "bun:test";

import {
  auditEmbedUrlLiveness,
  auditEventDraftData,
  countTerminalPunctuation,
  finding,
  formatAuditFindings,
} from "./event-draft-audit";
import type { EventDraftData } from "@localpulse/api-contracts";

const FULL_PAYLOAD: EventDraftData = {
  title: "Omar Souleyman",
  venue_name: "Melkweg",
  venue_city: "Amsterdam",
  event_type: "concert",
  tags: ["dabke", "techno", "energetic"],
  // ≥60 chars, ≥10 words, no title echo. Hooks the feed card.
  description:
    "The Syrian dabke phenomenon returns to Amsterdam with a live band and a new programme of Damascus-via-diaspora dance music.",
  // Two paragraphs, each 4–5 sentences. Body copy with concrete content.
  description_paragraphs: [
    "Souleyman first toured Western audiences after a compilation lifted his cassette catalogue out of Hasakah weddings. The set leans into the keyboard-and-saz duo format that drove his early international releases. Expect mejwiz lines doubled by trance synths, dabke breakdowns, and the kind of percussive lock that asks the room to keep up. The pacing is built for sweat, not contemplation.",
    "The new live band carries an Amsterdam string quartet adapting the call-and-response sections, plus two longtime collaborators on percussion. Set times run roughly seventy minutes with a short interlude. Doors are at the front of the Melkweg Max room, with the bar staying open through the set. Bring earplugs and a willingness to move.",
  ],
  performers: ["Omar Souleyman"],
  lineup_text: "Omar Souleyman with full live band, plus a local opener confirmed closer to the date.",
  ticketing_url: "https://example.com/tickets",
  pricing: { free: false, amount: 18, currency: "EUR" },
  embed_urls: [
    { url: "https://open.spotify.com/artist/0wbV1wgB1IpDFvPI8jUyak", platform: "spotify" },
  ],
  entities: [
    {
      name: "Omar Souleyman",
      entity_type: "artist",
      description: "Syrian dabke musician",
      event_role: "headliner",
      links: [
        { type: "spotify", url: "https://open.spotify.com/artist/0wbV1wgB1IpDFvPI8jUyak" },
        { type: "instagram", url: "https://instagram.com/omarsouleyman" },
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

function payloadWith(overrides: Partial<EventDraftData>): EventDraftData {
  return { ...FULL_PAYLOAD, ...overrides };
}

describe("auditEventDraftData", () => {
  it("passes a full, complete payload", () => {
    const result = auditEventDraftData(FULL_PAYLOAD);
    expect(result.pass).toBe(true);
    expect(result.findings).toHaveLength(0);
  });

  // Fix 6 regression: non-music events should pass audit without
  // embeds/entities/performers. The agent declares `is_music_event: false`
  // and the music-specific checks stand down.
  it("passes a non-music event with empty embed_urls/entities/performers", () => {
    const nonMusic = payloadWith({
      is_music_event: false,
      title: "M'n pa was een hoarder - snuffelmarkt",
      embed_urls: [],
      entities: [],
      performers: [],
    });
    const result = auditEventDraftData(nonMusic);
    expect(result.findings.some((f) => f.field === "embed_urls")).toBe(false);
    expect(result.findings.some((f) => f.field === "performers")).toBe(false);
    expect(result.findings.some((f) => f.field === "entities")).toBe(false);
  });

  it("still flags a music event with empty embed_urls", () => {
    const music = payloadWith({
      is_music_event: true,
      embed_urls: [],
      entities: [],
      performers: [],
    });
    const result = auditEventDraftData(music);
    expect(result.findings.some((f) => f.field === "embed_urls")).toBe(true);
  });

  // Core fields
  it("flags a trivial title", () => {
    const result = auditEventDraftData(payloadWith({ title: "X" }));
    expect(result.pass).toBe(false);
    expect(result.findings.some((f) => f.field === "title")).toBe(true);
  });

  it("flags a placeholder title", () => {
    const result = auditEventDraftData(payloadWith({ title: "test" }));
    expect(result.pass).toBe(false);
    expect(result.findings.some((f) => f.field === "title")).toBe(true);
  });

  it("flags a trivial venue name", () => {
    const result = auditEventDraftData(payloadWith({ venue_name: "XY" }));
    expect(result.pass).toBe(false);
    expect(result.findings.some((f) => f.field === "venue_name")).toBe(true);
  });

  it("flags past datetime ranges", () => {
    const result = auditEventDraftData(payloadWith({
      event_datetime_ranges: [{ start: "2020-01-01T20:00:00+02:00" }],
    }));
    expect(result.pass).toBe(false);
    expect(result.findings.some((f) => f.field === "event_datetime_ranges")).toBe(true);
  });

  // Discoverability
  it("warns when venue_city is missing", () => {
    const result = auditEventDraftData(payloadWith({ venue_city: null }));
    expect(result.findings.some((f) => f.field === "venue_city")).toBe(true);
  });

  it("warns when event_type is missing", () => {
    const result = auditEventDraftData(payloadWith({ event_type: null }));
    expect(result.findings.some((f) => f.field === "event_type")).toBe(true);
  });

  it("warns when tags are empty", () => {
    const result = auditEventDraftData(payloadWith({ tags: [] }));
    expect(result.findings.some((f) => f.field === "tags")).toBe(true);
  });

  // Content
  it("warns when description and description_paragraphs are both empty", () => {
    const result = auditEventDraftData(payloadWith({
      description: null,
      description_paragraphs: [],
    }));
    expect(result.findings.some((f) => f.field === "description")).toBe(true);
  });

  // `description` AND `description_paragraphs[]` are both required for
  // every publishable event. Empty paragraphs trip `auditContent` on
  // `description_paragraphs`; missing `description` trips
  // `auditContent` on `description`.
  it("blocks when description is present but body slots are empty", () => {
    const result = auditEventDraftData(payloadWith({
      description:
        "A genuinely substantive hook that hits the audit length floor for description copy on the event page.",
      description_paragraphs: [],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field.startsWith("description_paragraphs[") &&
          /lineup_focus.*empty/i.test(f.message),
      ),
    ).toBe(true);
    expect(
      result.findings.some(
        (f) =>
          f.field.startsWith("description_paragraphs[") &&
          /experience_focus.*empty/i.test(f.message),
      ),
    ).toBe(true);
  });

  it("blocks when description_paragraphs is present but description is null", () => {
    const result = auditEventDraftData(payloadWith({
      description: null,
      description_paragraphs: [
        "Body paragraph one with enough sentences to clear the floor. Second sentence carries the angle. Third sentence builds the room scene. Fourth sentence closes with concrete logistics.",
        "Second paragraph adds a separate angle to the body copy. Another sentence tracks the support act. A third sentence sketches the room's energy. A fourth closes the body.",
      ],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "description" && /description\.intro.*hook/i.test(f.message),
      ),
    ).toBe(true);
  });

  // Pricing
  it("warns when pricing is missing", () => {
    const result = auditEventDraftData(payloadWith({ pricing: null }));
    expect(result.findings.some((f) => f.field === "pricing")).toBe(true);
  });

  it("warns when paid event has no ticketing_url", () => {
    const result = auditEventDraftData(payloadWith({
      pricing: { free: false, amount: 25, currency: "EUR" },
      ticketing_url: null,
    }));
    expect(result.findings.some((f) => f.field === "ticketing_url")).toBe(true);
  });

  it("does not warn about ticketing_url for free events", () => {
    const result = auditEventDraftData(payloadWith({
      pricing: { free: true },
      ticketing_url: null,
    }));
    expect(result.findings.some((f) => f.field === "ticketing_url")).toBe(false);
  });

  it("warns when pricing has amount but no currency", () => {
    const result = auditEventDraftData(payloadWith({
      pricing: { free: false, amount: 25 },
    }));
    expect(result.findings.some((f) => f.field === "pricing.currency")).toBe(true);
  });

  it("warns when pricing is not free but has no amount", () => {
    const result = auditEventDraftData(payloadWith({
      pricing: { free: false, currency: "EUR" },
    }));
    expect(result.findings.some((f) => f.field === "pricing.amount")).toBe(true);
  });

  it("warns when free event has a non-zero amount", () => {
    const result = auditEventDraftData(payloadWith({
      pricing: { free: true, amount: 50, currency: "EUR" },
    }));
    expect(result.findings.some((f) => f.field === "pricing")).toBe(true);
  });

  it("does not warn when free event has no amount", () => {
    const result = auditEventDraftData(payloadWith({
      pricing: { free: true },
      ticketing_url: null,
    }));
    expect(result.findings.some((f) => f.field === "pricing")).toBe(false);
  });

  it("warns when paid event has zero amount", () => {
    const result = auditEventDraftData(payloadWith({
      pricing: { free: false, amount: 0, currency: "EUR" },
    }));
    expect(result.findings.some((f) => f.field === "pricing.amount")).toBe(true);
  });

  // Lineup
  it("warns when no performers and no entities", () => {
    const result = auditEventDraftData(payloadWith({
      performers: [],
      entities: [],
    }));
    expect(result.findings.some((f) => f.field === "performers")).toBe(true);
  });

  it("passes when entities exist but performers are empty", () => {
    const result = auditEventDraftData(payloadWith({
      performers: [],
    }));
    // Has entities from FULL_PAYLOAD
    expect(result.findings.some((f) => f.field === "performers")).toBe(false);
  });

  // Entity quality
  it("warns when entity has no event_role", () => {
    const result = auditEventDraftData(payloadWith({
      entities: [{ name: "DJ Test", entity_type: "artist" }],
    }));
    expect(result.findings.some((f) => f.field === "entities[0].event_role")).toBe(true);
  });

  it("warns on entities[0].description when only description is missing", () => {
    // With links present, the combined `entities[0]` finding does not fire
    // so the individual description finding is the signal the user sees.
    const result = auditEventDraftData(payloadWith({
      entities: [{
        name: "DJ Test",
        entity_type: "artist",
        event_role: "headliner",
        links: [{ type: "instagram", url: "https://instagram.com/dj_test" }],
      }],
    }));
    expect(result.findings.some((f) => f.field === "entities[0].description")).toBe(true);
  });

  it("emits an entities.no_links advisory when only links are missing", () => {
    const result = auditEventDraftData(payloadWith({
      entities: [{
        name: "DJ Test",
        entity_type: "artist",
        event_role: "headliner",
        description: "A touring DJ.",
      }],
    }));
    // `entities.no_links` is warn-tier — surfaces in advisories[],
    // not findings[].
    expect(result.findings.some((f) => f.field === "entities[0].links")).toBe(false);
    expect(
      result.advisories.some(
        (f) =>
          f.field === "entities[0].links" &&
          f.rule_id === "entities.no_links",
      ),
    ).toBe(true);
  });

  it("emits a single combined advisory when an entity has neither description nor links", () => {
    // Regression: the per-field findings (`entities[i].description`,
    // `entities[i].links`) used to fire alongside the combined
    // `entities[i]` finding, so one under-linked entity produced three
    // findings. Suppress the per-field ones when both are missing so
    // the stronger combined finding stands alone. Now warn-tier so it
    // surfaces in advisories[] rather than blocking findings[].
    const result = auditEventDraftData(payloadWith({
      entities: [{
        name: "DJ Test",
        entity_type: "artist",
        event_role: "headliner",
      }],
    }));
    const entityFindings = result.findings.filter((f) =>
      f.field.startsWith("entities["),
    );
    expect(entityFindings).toEqual([]);
    const entityAdvisories = result.advisories.filter((f) =>
      f.field.startsWith("entities["),
    );
    expect(entityAdvisories.map((f) => f.field)).toEqual(["entities[0]"]);
  });

  it("does not warn when entity has at least one link", () => {
    const result = auditEventDraftData(payloadWith({
      // Clear embed_urls so the music-link-coverage check doesn't flag the
      // Instagram-only link — this test is about `auditUnderlinkedEntities`.
      embed_urls: [],
      entities: [
        {
          name: "DJ Test",
          entity_type: "artist",
          description: "A DJ",
          event_role: "headliner",
          links: [{ type: "instagram", url: "https://instagram.com/dj_test" }],
        },
      ],
    }));
    expect(result.findings.some((f) => f.field === "entities[0].links")).toBe(false);
  });

  it("does not warn when entity has all quality fields", () => {
    const result = auditEventDraftData(FULL_PAYLOAD);
    expect(result.findings.filter((f) => f.field.startsWith("entities["))).toHaveLength(0);
  });

  // Paragraph shape
  // Body-slot contract is the band 1 ≤ sentences ≤ 4.
  it("flags body slots with more than 4 sentences", () => {
    const longParagraph =
      "One. Two. Three. Four sentences. Five sentences in a wall of text.";
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [longParagraph, "Just one sentence body."],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /sentences \(max 4\)/.test(f.message),
      ),
    ).toBe(true);
  });

  it("does not flag short 2- or 3-sentence body slots (1–4 band)", () => {
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [
        "One idea here. Another sentence. A closing thought.",
        "Body para two. Another sentence. A closing thought. Final sentence.",
      ],
    }));
    expect(
      result.findings.filter(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /sentence/.test(f.message),
      ),
    ).toHaveLength(0);
  });

  it("does not flag body slots in the 1–4 sentence band", () => {
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [
        "Single concrete sentence body.",
        "One. Two. Three. Four.",
      ],
    }));
    expect(
      result.findings.filter(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /sentence/.test(f.message),
      ),
    ).toHaveLength(0);
  });

  // Closes the `drafts edit --set description=…` bypass: the input
  // schema enforces 1–2 intro sentences at parse time, but `--set`
  // jumps straight to the wire shape and skips the schema. The audit
  // re-runs the cap so a 3-sentence hook still blocks.
  it("flags an intro slot with more than 2 sentences", () => {
    const result = auditEventDraftData(payloadWith({
      description: "First. Second. Third sentence sneaks past the schema.",
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "description" &&
          /description\.intro/i.test(f.message) &&
          /sentences \(max 2\)/.test(f.message),
      ),
    ).toBe(true);
  });

  it("does not flag a 1- or 2-sentence intro", () => {
    const oneSentence = auditEventDraftData(payloadWith({
      description: "Single concrete hook sentence describing the night.",
    }));
    expect(
      oneSentence.findings.find(
        (f) => f.field === "description" && /sentences? \(max 2\)/.test(f.message),
      ),
    ).toBeUndefined();
    const twoSentences = auditEventDraftData(payloadWith({
      description: "First sentence hook. Second sentence rounds it out.",
    }));
    expect(
      twoSentences.findings.find(
        (f) => f.field === "description" && /sentences? \(max 2\)/.test(f.message),
      ),
    ).toBeUndefined();
  });

  // URL-aware sentence counting
  it("does not count dots inside URLs as sentence terminators", () => {
    // Regression: bugbot+codex flagged that dots inside URLs inflate the
    // sentence count and block legitimate two-sentence paragraphs from
    // passing publish. A paragraph with one URL and two sentences must
    // count 2 sentences, not 2 + (dots-in-URL).
    expect(
      countTerminalPunctuation(
        "Details at https://venue.example/events.html. See you there.",
      ),
    ).toBe(2);
    // www. prefix URLs are also stripped.
    expect(
      countTerminalPunctuation(
        "Go to www.venue.example/page.html. Then come back.",
      ),
    ).toBe(2);
  });

  it("does not flag a 2-sentence paragraph that contains a URL", () => {
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [
        "Details at https://venue.example/events.html. See you there.",
      ],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /sentences \(max/.test(f.message),
      ),
    ).toBe(false);
  });

  // Per-paragraph character/word caps were removed: only the sentence
  // band 4–5 governs paragraph length.
  it("does not flag long paragraphs as long as they stay in the 4–5 sentence band", () => {
    const dense = "Sentence one with plenty of words to push the character count up. ".repeat(4);
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [`${dense}Sentence five wraps the paragraph.`, "Para two. Two. Three. Four."],
    }));
    expect(
      result.findings.filter(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /(characters|words) \(max/.test(f.message),
      ),
    ).toHaveLength(0);
  });

  it("does not flag paragraphs under the (now-removed) character cap", () => {
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: ["Short body paragraph. Another sentence."],
    }));
    expect(
      result.findings.filter(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /characters \(max 200\)/.test(f.message),
      ),
    ).toHaveLength(0);
  });

  // Separator characters
  it("flags middle-dot separator in a paragraph", () => {
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: ["Doors 19:30 · Start 20:30 · End 22:15."],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /Inline separator character/.test(f.message),
      ),
    ).toBe(true);
  });

  it("flags middle-dot separator in lineup_text", () => {
    const result = auditEventDraftData(payloadWith({
      lineup_text: "Doors 19:30 · Start 20:30 · Expected end 22:00",
    }));
    expect(
      result.findings.some(
        (f) => f.field === "lineup_text" && /Inline separator character/.test(f.message),
      ),
    ).toBe(true);
  });

  it("flags pipe separator in lineup_text", () => {
    const result = auditEventDraftData(payloadWith({
      lineup_text: "Doors 19:30 | Start 20:30 | End 22:00",
    }));
    expect(
      result.findings.some((f) => f.field === "lineup_text"),
    ).toBe(true);
  });

  it("flags slash separator and lists '/' in the finding message", () => {
    // Regression: SEPARATOR_REGEX catches `/` but the finding message used
    // to omit it, so users had no way to tell which character triggered.
    const result = auditEventDraftData(payloadWith({
      lineup_text: "Doors 19:30 / Start 20:30 / End 22:00",
    }));
    const slashFinding = result.findings.find(
      (f) => f.field === "lineup_text" && /Inline separator character/.test(f.message),
    );
    expect(slashFinding).toBeDefined();
    expect(slashFinding!.message).toContain("/");
  });

  it("does not flag clean lineup_text using sentences", () => {
    const result = auditEventDraftData(payloadWith({
      lineup_text: "Doors at 19:30. Start 20:30. End 22:00. No support act.",
    }));
    expect(
      result.findings.filter(
        (f) => f.field === "lineup_text" && /Inline separator character/.test(f.message),
      ),
    ).toHaveLength(0);
  });

  // Biographical density
  it("flags a paragraph with more than MAX_BIO_YEAR_TOKENS (2) year tokens", () => {
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [
        "Formed in 2008, signed in 2011, first UK tour in 2015.",
      ],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /year tokens \(max 2\)/.test(f.message),
      ),
    ).toBe(true);
  });

  it("does not flag a paragraph with exactly 2 year tokens", () => {
    // Regression: the threshold is `> MAX_BIO_YEAR_TOKENS`, not `>=`, so a
    // paragraph at the boundary must stay clean. Guards against the
    // constant being out of sync with the check (bugbot flagged this).
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [
        "The festival ran from 2022 to 2024 at the harbour stage.",
      ],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /year tokens/.test(f.message),
      ),
    ).toBe(false);
  });

  it("flags a paragraph that mentions a performer's name 2+ times", () => {
    const result = auditEventDraftData(payloadWith({
      performers: ["Sona Jobarteh"],
      description_paragraphs: [
        "Sona Jobarteh plays the kora. Sona Jobarteh grew up in London.",
      ],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /reads as a bio/.test(f.message),
      ),
    ).toBe(true);
  });

  it("does not flag paragraphs that mention a performer once", () => {
    const result = auditEventDraftData(payloadWith({
      performers: ["Omar Souleyman"],
      description_paragraphs: [
        "Omar Souleyman returns to Melkweg for a 75-minute dabke set.",
      ],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "description_paragraphs[0]" && /reads as a bio/.test(f.message),
      ),
    ).toBe(false);
  });

  // Word cap was removed. The sentence band (4–5) governs length;
  // a 70-word paragraph that lands inside the band is fine.
  it("does not flag word-count alone (no cap)", () => {
    const wordy =
      "Sentence one with extra detail and a long preamble. Sentence two carries another concrete fact. Sentence three sketches the room. Sentence four closes the paragraph and makes sure the count clears the band floor.";
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [wordy, "Para two. Two. Three. Four."],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /words \(max/.test(f.message),
      ),
    ).toBe(false);
  });

  it("does not flag paragraph shape on an in-band paragraph", () => {
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [
        "The duo performs at the venue. Short, focused songs with harmonies. They've been touring this set since the fall. Tonight wraps the European leg.",
        "Doors open at twenty hundred. The bar stays open until midnight. Set times are announced on the venue website. Bring a coat for the queue.",
      ],
    }));
    expect(
      result.findings.filter(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /sentence/.test(f.message),
      ),
    ).toHaveLength(0);
  });

  // Description duplication
  it("flags when description duplicates paragraph[0]", () => {
    const hook = "The Syrian dabke master returns to Melkweg with a new band.";
    const result = auditEventDraftData(payloadWith({
      description: hook,
      description_paragraphs: [hook],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "description" &&
          /overlaps/.test(f.message),
      ),
    ).toBe(true);
  });

  it("does not flag when description is a distinct hook", () => {
    const result = auditEventDraftData(payloadWith({
      description: "Syrian dabke-techno returns to Melkweg.",
      description_paragraphs: [
        "The band arrives fresh off a European tour. The set spans 75 minutes.",
      ],
    }));
    expect(
      result.findings.filter(
        (f) => f.field === "description" && /overlaps/.test(f.message),
      ),
    ).toHaveLength(0);
  });

  // Logistics duplication
  it("flags paragraph that duplicates lineup_text tokens", () => {
    const result = auditEventDraftData(payloadWith({
      lineup_text: "Doors 19:30, start 20:30, end 22:15. Room: Club Nine. No support act.",
      description_paragraphs: [
        "Doors 19:30, start 20:30, end 22:15, room Club Nine, no support act.",
      ],
    }));
    const finding = result.findings.find(
      (f) =>
        f.field === "description_paragraphs[0]" &&
        f.rule_id === "paragraphs.duplicates_lineup",
    );
    expect(finding).toBeDefined();
    expect(/tokens with `lineup_text`/.test(finding!.message)).toBe(true);
    // Item 2 enrichment: overlap intersection + ratio attached as
    // structured data so agents don't have to guess which tokens
    // overlapped.
    const tokens = finding!.data?.overlap_tokens;
    expect(Array.isArray(tokens)).toBe(true);
    expect(tokens as string[]).toEqual(
      expect.arrayContaining(["doors", "start", "room", "club", "nine"]),
    );
    expect(typeof finding!.data?.overlap_ratio).toBe("number");
  });

  it("does not flag paragraph unrelated to lineup_text", () => {
    const result = auditEventDraftData(payloadWith({
      lineup_text: "Doors 19:30, start 20:30. Room: Cloud Nine.",
      description_paragraphs: [
        "Ordinary Elephant are an American duo from Louisiana. Their third album captures fourteen small songs.",
      ],
    }));
    expect(
      result.findings.filter(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /tokens with `lineup_text`/.test(f.message),
      ),
    ).toHaveLength(0);
  });

  it("does not false-positive on short lineup_text with a single token", () => {
    // Regression: `lineup_text: "DJ Sets"` tokenizes to `["sets"]` (one
    // significant token after length-3 filter). The old min-denominator
    // overlap would report 100% overlap for any paragraph containing
    // "sets" and block publish. Require a minimum token count before
    // trusting the overlap signal.
    const result = auditEventDraftData(payloadWith({
      lineup_text: "DJ Sets",
      description_paragraphs: [
        "Three producers play back-to-back sets across the club floor and the garden stage, running without interruptions from midnight until close.",
      ],
    }));
    expect(
      result.findings.filter(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /tokens with `lineup_text`/.test(f.message),
      ),
    ).toHaveLength(0);
  });

  // Banned voice
  it("flags banned marketing phrase in a paragraph", () => {
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: ["Get ready to have the time of your life."],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /Marketing phrase/.test(f.message),
      ),
    ).toBe(true);
  });

  it("flags banned adjective in description", () => {
    const result = auditEventDraftData(payloadWith({
      description: "A celebrated artist returns for an unforgettable evening.",
    }));
    expect(
      result.findings.some(
        (f) => f.field === "description" && /Marketing phrase/.test(f.message),
      ),
    ).toBe(true);
  });

  it("flags 'elegant' as banned adjective", () => {
    // Regression: the charter lists 'elegant' as banned, so the voice regex
    // must catch it alongside the other adjectives.
    const result = auditEventDraftData(payloadWith({
      description: "An elegant set from the trio on the main stage.",
    }));
    expect(
      result.findings.some(
        (f) => f.field === "description" && /Marketing phrase/.test(f.message),
      ),
    ).toBe(true);
  });

  it("does not flag clean prose as marketing voice", () => {
    const result = auditEventDraftData(payloadWith({
      description: "Syrian dabke returns to Melkweg for a 75-minute set.",
      description_paragraphs: [
        "The band arrives fresh from a European tour. Expect percussion-led dabke with synthesised keys.",
      ],
    }));
    expect(
      result.findings.filter((f) => /Marketing phrase/.test(f.message)),
    ).toHaveLength(0);
  });

  // Underlinked entities
  it("emits a warn-tier advisory when an entity has no links and no description", () => {
    const result = auditEventDraftData(payloadWith({
      entities: [{ name: "Grote Zaal", entity_type: "venue", event_role: "host" }],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "entities[0]" && /no links and no description/.test(f.message),
      ),
    ).toBe(false);
    expect(
      result.advisories.some(
        (f) =>
          f.field === "entities[0]" &&
          f.rule_id === "entities.underlinked",
      ),
    ).toBe(true);
  });

  it("does not flag entity with description but no links", () => {
    const result = auditEventDraftData(payloadWith({
      entities: [
        {
          name: "Grote Zaal",
          entity_type: "venue",
          event_role: "host",
          description: "Main hall at TivoliVredenburg, 2000 capacity.",
        },
      ],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "entities[0]" && /no links and no description/.test(f.message),
      ),
    ).toBe(false);
  });

  // Entity / performer ratio
  it("flags entity count far exceeding performer count", () => {
    const result = auditEventDraftData(payloadWith({
      performers: ["Headliner"],
      entities: [
        { name: "a", entity_type: "x", event_role: "y", description: "bio", links: [{ type: "w", url: "https://a" }] },
        { name: "b", entity_type: "x", event_role: "y", description: "bio", links: [{ type: "w", url: "https://b" }] },
        { name: "c", entity_type: "x", event_role: "y", description: "bio", links: [{ type: "w", url: "https://c" }] },
      ],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "entities" && /entities vs .* performers/.test(f.message),
      ),
    ).toBe(true);
  });

  it("does not flag balanced entity/performer ratio", () => {
    const result = auditEventDraftData(FULL_PAYLOAD);
    expect(
      result.findings.some(
        (f) => f.field === "entities" && /entities vs .* performers/.test(f.message),
      ),
    ).toBe(false);
  });

  // Embed presence
  it("warns when embed_urls is empty", () => {
    const result = auditEventDraftData(payloadWith({ embed_urls: [] }));
    expect(
      result.findings.some((f) => f.field === "embed_urls"),
    ).toBe(true);
  });

  it("does not warn when embed_urls has entries", () => {
    const result = auditEventDraftData(FULL_PAYLOAD);
    expect(
      result.findings.some((f) => f.field === "embed_urls"),
    ).toBe(false);
  });

  // Tag echoes
  it("flags tag that echoes venue_name", () => {
    const result = auditEventDraftData(payloadWith({
      venue_name: "Melkweg",
      tags: ["techno", "melkweg"],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "tags[1]" && /echoes the venue name/.test(f.message),
      ),
    ).toBe(true);
  });

  it("flags tag that matches a venue-name word", () => {
    // Word-boundary match: tag "melkweg" is a word inside
    // "melkweg amsterdam" → flagged as venue echo.
    const result = auditEventDraftData(payloadWith({
      venue_name: "Melkweg Amsterdam",
      tags: ["techno", "melkweg"],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "tags[1]" && /echoes the venue name/.test(f.message),
      ),
    ).toBe(true);
  });

  it("does not flag a tag that is only a substring of a venue-name word", () => {
    // Regression: the old `venue.includes(tag) && tag.length >= 6` branch
    // flagged tag="knight" inside "the knight hotel" (OK) but also
    // flagged taxonomy tags whose letters happened to appear inside a
    // venue word (e.g. tag="garden" inside "The Gardens" → "gardens"
    // contains "garden" as a substring → false positive). Word-boundary
    // match cleans that up.
    const result = auditEventDraftData(payloadWith({
      venue_name: "The Gardens",
      tags: ["techno", "garden"],
    }));
    expect(
      result.findings.filter(
        (f) => f.field === "tags[1]" && /echoes the venue name/.test(f.message),
      ),
    ).toHaveLength(0);
  });

  it("flags tag that echoes title exactly", () => {
    const result = auditEventDraftData(payloadWith({
      title: "Omar Souleyman",
      tags: ["techno", "omar souleyman"],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "tags[1]" && /echoes the event title/.test(f.message),
      ),
    ).toBe(true);
  });

  it("does not flag normal tags", () => {
    const result = auditEventDraftData(payloadWith({
      tags: ["dabke", "techno", "energetic"],
    }));
    expect(
      result.findings.filter((f) => f.field.startsWith("tags[")),
    ).toHaveLength(0);
  });

  // The audit enforces the structural shape of the wire payload —
  // exactly two body slots, one per of `lineup_focus` / `experience_focus`.
  it("flags `experience_focus` empty when only one body paragraph is provided", () => {
    const result = auditEventDraftData(payloadWith({
      description: "Syrian dabke returns to Melkweg with a full live band.",
      description_paragraphs: [
        "A single body paragraph. Another sentence to clear the band. Third sentence builds context. Fourth closes the paragraph.",
      ],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs[1]" &&
          /experience_focus.*empty/i.test(f.message),
      ),
    ).toBe(true);
  });

  it("flags both body slots empty when description_paragraphs is missing", () => {
    const result = auditEventDraftData(payloadWith({
      description:
        "Syrian dabke returns to Melkweg, with a live band and a new programme of dance music drawn from the Damascus tradition.",
      description_paragraphs: [],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /lineup_focus.*empty/i.test(f.message),
      ),
    ).toBe(true);
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs[1]" &&
          /experience_focus.*empty/i.test(f.message),
      ),
    ).toBe(true);
  });

  it("does not block paragraph count when at least 2 paragraphs exist", () => {
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [
        "Para one. Two. Three. Four sentences.",
        "Para two. Two. Three. Four sentences.",
      ],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs" &&
          /Only \d+ paragraph/.test(f.message),
      ),
    ).toBe(false);
  });

  // Description / paragraph semantic overlap
  it("flags paragraph that semantically repeats description", () => {
    const result = auditEventDraftData(payloadWith({
      description:
        "American husband-and-wife duo Ordinary Elephant play Club Nine on a rescheduled Roots date, drawing from their self-titled 2024 third album of banjo, guitar, mandolin and tightly braided vocals.",
      description_paragraphs: [
        "Ordinary Elephant, the husband-and-wife duo, draw from their self-titled 2024 third album with banjo, guitar, mandolin and braided vocals. The rescheduled Roots date opens the touring cycle.",
        "Second distinct paragraph about programme shape.",
      ],
    }));
    const finding = result.findings.find(
      (f) =>
        f.field === "description_paragraphs[0]" &&
        f.rule_id === "description.paragraph_overlaps_intro",
    );
    expect(finding).toBeDefined();
    expect(
      /shares .* of its content tokens with `description`/.test(
        finding!.message,
      ),
    ).toBe(true);
    // Item 2 enrichment.
    const tokens = finding!.data?.overlap_tokens;
    expect(Array.isArray(tokens)).toBe(true);
    expect(tokens as string[]).toEqual(
      expect.arrayContaining(["ordinary", "elephant", "duo", "album"]),
    );
    expect(typeof finding!.data?.overlap_ratio).toBe("number");
  });

  it("does not flag paragraph that expands on a distinct angle", () => {
    const result = auditEventDraftData(payloadWith({
      description: "Ordinary Elephant play Club Nine touring their 2024 self-titled third album.",
      description_paragraphs: [
        "The record collects fourteen short songs with tight two-voice harmony, in the Gillian Welch and David Rawlings lineage — narrative lyrics and sparse instrumental beds.",
        "The Utrecht date is the rescheduled 13 May show; existing ticket holders were notified by email.",
      ],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field.startsWith("description_paragraphs[") &&
          /of its content tokens with `description`/.test(f.message),
      ),
    ).toBe(false);
  });

  // Slash separator
  it("flags slash separator in lineup_text", () => {
    const result = auditEventDraftData(payloadWith({
      lineup_text: "Doors 19:30 / Start 20:30 / End 22:15",
    }));
    expect(
      result.findings.some(
        (f) => f.field === "lineup_text" && /Inline separator character/.test(f.message),
      ),
    ).toBe(true);
  });

  // Pricing in lineup_text
  it("flags a Euro amount in lineup_text", () => {
    const result = auditEventDraftData(payloadWith({
      lineup_text:
        "Programme: Janáček SQ No. 1. Regular €24.65 / Under-30 €13.50.",
    }));
    expect(
      result.findings.some(
        (f) => f.field === "lineup_text" && /Pricing detected/.test(f.message),
      ),
    ).toBe(true);
  });

  it("flags a currency amount in lineup_text with ISO code", () => {
    const result = auditEventDraftData(payloadWith({
      lineup_text: "Programme TBA. Door 25.00 EUR.",
    }));
    expect(
      result.findings.some(
        (f) => f.field === "lineup_text" && /Pricing detected/.test(f.message),
      ),
    ).toBe(true);
  });

  it("does not flag lineup_text without pricing", () => {
    const result = auditEventDraftData(payloadWith({
      lineup_text:
        "Programme: Leoš Janáček String Quartet No. 1 'Kreutzer Sonata' (1923). Ludwig van Beethoven, two movements from Violin Sonata No. 9 Op. 47.",
    }));
    expect(
      result.findings.some(
        (f) => f.field === "lineup_text" && /Pricing detected/.test(f.message),
      ),
    ).toBe(false);
  });

  // Missing lineup_text
  it("flags a draft with no lineup_text", () => {
    const result = auditEventDraftData(payloadWith({ lineup_text: undefined }));
    expect(
      result.findings.some(
        (f) => f.field === "lineup_text" && /No `lineup_text`/.test(f.message),
      ),
    ).toBe(true);
  });

  it("flags a draft with empty lineup_text", () => {
    const result = auditEventDraftData(payloadWith({ lineup_text: "   " }));
    expect(
      result.findings.some(
        (f) => f.field === "lineup_text" && /No `lineup_text`/.test(f.message),
      ),
    ).toBe(true);
  });

  it("does not flag a draft with a lineup_text line", () => {
    const result = auditEventDraftData(FULL_PAYLOAD);
    expect(
      result.findings.some(
        (f) => f.field === "lineup_text" && /No `lineup_text`/.test(f.message),
      ),
    ).toBe(false);
  });

  // Headliner entity coverage
  it("flags a performer + embed but no entity", () => {
    const result = auditEventDraftData(payloadWith({
      performers: ["Ordinary Elephant"],
      embed_urls: [
        { url: "https://open.spotify.com/artist/4KDRZ2NwxT9UZ0RyG8gHFs", platform: "spotify" },
      ],
      entities: [],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "entities" && /has an `embed_urls` entry but no matching `entities`/.test(f.message),
      ),
    ).toBe(true);
  });

  it("does not flag when performers exist but embed_urls is empty", () => {
    const result = auditEventDraftData(payloadWith({
      performers: ["Solo Act"],
      embed_urls: [],
      entities: [],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "entities" && /has an `embed_urls` entry/.test(f.message),
      ),
    ).toBe(false);
  });

  it("does not flag when an entity is already present", () => {
    const result = auditEventDraftData(FULL_PAYLOAD);
    expect(
      result.findings.some(
        (f) => f.field === "entities" && /no matching `entities`/.test(f.message),
      ),
    ).toBe(false);
  });

  // Multiple embeds
  it("flags more than one embed entry", () => {
    const result = auditEventDraftData(payloadWith({
      embed_urls: [
        { url: "https://open.spotify.com/artist/aaa", platform: "spotify" },
        { url: "https://soundcloud.com/support", platform: "soundcloud" },
      ],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "embed_urls" && /has 2 embeds/.test(f.message),
      ),
    ).toBe(true);
  });

  it("does not flag a single embed", () => {
    const result = auditEventDraftData(FULL_PAYLOAD);
    expect(
      result.findings.some(
        (f) => f.field === "embed_urls" && /has \d+ embeds/.test(f.message),
      ),
    ).toBe(false);
  });

  // Performers-without-entities: draft has performers listed but no entity
  // rows. People & Places renders empty — agent failure mode we see most.
  it("blocks every performer when entities is empty (name parity)", () => {
    const result = auditEventDraftData(payloadWith({
      performers: ["Omar Souleyman", "Support Act"],
      entities: [],
    }));
    const hit = result.findings.find(
      (f) => f.field === "entities" && /Performers without a matching entity/.test(f.message),
    );
    expect(hit).toBeDefined();
    expect(hit?.message).toContain("Omar Souleyman");
    expect(hit?.message).toContain("Support Act");
  });

  it("does not flag performer coverage when every name has an exact match", () => {
    const result = auditEventDraftData(FULL_PAYLOAD);
    expect(
      result.findings.some(
        (f) =>
          f.field === "entities" &&
          /Performers without a matching entity/.test(f.message),
      ),
    ).toBe(false);
  });

  // Entity music-link coverage: when the event has a music-platform embed,
  // each linked entity should also carry a music-platform link.
  it("warns when a musician entity has links but no music-platform link", () => {
    const result = auditEventDraftData(payloadWith({
      embed_urls: [
        { url: "https://open.spotify.com/artist/abc", platform: "spotify" },
      ],
      entities: [
        {
          name: "Omar Souleyman",
          entity_type: "artist",
          event_role: "headliner",
          description: "Syrian dabke.",
          links: [{ type: "instagram", url: "https://instagram.com/omar" }],
        },
      ],
    }));
    const hit = result.findings.find(
      (f) =>
        f.field === "entities[0].links" &&
        /none point to Bandcamp, Spotify, SoundCloud, or YouTube/.test(f.message),
    );
    expect(hit).toBeDefined();
  });

  it("does not flag a musician entity that already carries a Spotify link", () => {
    const result = auditEventDraftData(payloadWith({
      embed_urls: [
        { url: "https://open.spotify.com/artist/abc", platform: "spotify" },
      ],
      entities: [
        {
          name: "Omar Souleyman",
          entity_type: "artist",
          event_role: "headliner",
          description: "Syrian dabke.",
          links: [
            { type: "spotify", url: "https://open.spotify.com/artist/abc" },
          ],
        },
      ],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "entities[0].links" &&
          /none point to Spotify/.test(f.message),
      ),
    ).toBe(false);
  });

  it("accepts SoundCloud or YouTube as valid music-platform entity links", () => {
    const result = auditEventDraftData(payloadWith({
      performers: ["DJ One", "DJ Two"],
      embed_urls: [
        { url: "https://open.spotify.com/artist/abc", platform: "spotify" },
      ],
      entities: [
        {
          name: "DJ One",
          entity_type: "artist",
          event_role: "headliner",
          description: "Club DJ.",
          links: [{ type: "soundcloud", url: "https://soundcloud.com/dj-one" }],
        },
        {
          name: "DJ Two",
          entity_type: "artist",
          event_role: "support",
          description: "Warmup.",
          links: [{ type: "youtube", url: "https://youtube.com/@djtwo" }],
        },
      ],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field.startsWith("entities[") &&
          f.field.endsWith(".links") &&
          /none point to Spotify/.test(f.message),
      ),
    ).toBe(false);
  });

  it("does not run the music-link check when the event has no music embed", () => {
    const result = auditEventDraftData(payloadWith({
      embed_urls: [],
      entities: [
        {
          name: "Panel Speaker",
          entity_type: "speaker",
          event_role: "speaker",
          description: "Philosophy professor.",
          links: [{ type: "website", url: "https://example.com" }],
        },
      ],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "entities[0].links" &&
          /none point to Spotify/.test(f.message),
      ),
    ).toBe(false);
  });

  // Regression: the music-link audit used to fire on every entity with links
  // whenever the event had a music embed. Entities are free-form (venues,
  // promoters, places can appear), so that blanket rule produced false
  // positives and blocked publish on legitimate drafts. Scope is now
  // restricted to entities whose name is in `performers[]` (the "bill").
  it("does not flag a non-bill entity (e.g. venue/promoter) with non-music links", () => {
    const result = auditEventDraftData(payloadWith({
      performers: ["Omar Souleyman"],
      embed_urls: [
        { url: "https://open.spotify.com/artist/abc", platform: "spotify" },
      ],
      entities: [
        {
          name: "Omar Souleyman",
          entity_type: "artist",
          event_role: "headliner",
          description: "Syrian dabke.",
          links: [
            { type: "spotify", url: "https://open.spotify.com/artist/abc" },
          ],
        },
        {
          name: "Melkweg",
          entity_type: "venue",
          event_role: "host venue",
          description: "The Amsterdam venue.",
          links: [{ type: "website", url: "https://melkweg.nl" }],
        },
        {
          name: "Night Collective",
          entity_type: "promoter",
          event_role: "presenter",
          description: "Local promoter.",
          links: [{ type: "instagram", url: "https://instagram.com/nc" }],
        },
      ],
    }));
    expect(
      result.findings.some(
        (f) =>
          (f.field === "entities[1].links" || f.field === "entities[2].links") &&
          /none point to Spotify/.test(f.message),
      ),
    ).toBe(false);
  });

  // Regression: after scoping to bill entities, a musician with a description
  // but zero links previously slipped past — `!hasAnyLink` skipped it here,
  // and `auditUnderlinkedEntities` only fires when both description AND links
  // are missing. So a musical event could publish with a musician-entity
  // that had no music-platform link at all. Music-link coverage now also
  // flags bill entities with no links (provided they have a description, so
  // the combined `auditUnderlinkedEntities` finding doesn't already cover it).
  it("flags a bill entity with description but no links when the event is musical", () => {
    const result = auditEventDraftData(payloadWith({
      performers: ["Omar Souleyman"],
      embed_urls: [
        { url: "https://open.spotify.com/artist/abc", platform: "spotify" },
      ],
      entities: [
        {
          name: "Omar Souleyman",
          entity_type: "artist",
          event_role: "headliner",
          description: "Syrian dabke musician.",
          links: [],
        },
      ],
    }));
    const hit = result.findings.find(
      (f) =>
        f.field === "entities[0].links" &&
        /musicians need a Bandcamp, Spotify, SoundCloud, or YouTube link/.test(f.message),
    );
    expect(hit).toBeDefined();
  });

  it("does not double-flag when a bill entity has no description and no links", () => {
    // `auditUnderlinkedEntities` owns this case with a combined
    // `entities[i]` advisory; `auditEntityMusicLinkCoverage` stays silent so
    // we don't pile a second finding on the same entity row.
    const result = auditEventDraftData(payloadWith({
      performers: ["Omar Souleyman"],
      embed_urls: [
        { url: "https://open.spotify.com/artist/abc", platform: "spotify" },
      ],
      entities: [
        {
          name: "Omar Souleyman",
          entity_type: "artist",
          event_role: "headliner",
          description: null,
          links: [],
        },
      ],
    }));
    const musicLinkHits = result.findings.filter(
      (f) =>
        f.field === "entities[0].links" &&
        /Bandcamp, Spotify, SoundCloud, or YouTube/.test(f.message),
    );
    expect(musicLinkHits).toHaveLength(0);
    expect(
      result.advisories.some(
        (f) => f.field === "entities[0]" && /no links and no description/.test(f.message),
      ),
    ).toBe(true);
  });

  it("does not run the music-link check when performers is empty", () => {
    // Without a `performers[]` bill to match against, we cannot structurally
    // identify musician entities; skip the check rather than fire on every
    // linked entity.
    const result = auditEventDraftData(payloadWith({
      performers: [],
      embed_urls: [
        { url: "https://open.spotify.com/artist/abc", platform: "spotify" },
      ],
      entities: [
        {
          name: "Some Collective",
          entity_type: "promoter",
          event_role: "presenter",
          description: "A promoter.",
          links: [{ type: "instagram", url: "https://instagram.com/sc" }],
        },
      ],
    }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "entities[0].links" &&
          /none point to Spotify/.test(f.message),
      ),
    ).toBe(false);
  });
});

describe("auditLanguage", () => {
  const ENGLISH_DESCRIPTION =
    "Tonight the band returns to the stage with their new record.";
  const DUTCH_DESCRIPTION =
    "Eén van de meest invloedrijke artiesten uit Brazilië komt naar Nederland.";
  const FRENCH_DESCRIPTION =
    "Un concert exceptionnel autour des chansons de Brel et Brassens, accompagné par un quatuor à cordes.";
  const SPANISH_DESCRIPTION =
    "Una noche de tango en vivo con bailarines invitados de Buenos Aires.";
  const PORTUGUESE_DESCRIPTION =
    "Uma noite de bossa nova e samba com convidados especiais do Rio de Janeiro.";
  const ENGLISH_PARAGRAPH = "An evening of stories, rhythms, and special guests from across the Atlantic.";
  const DUTCH_PARAGRAPH =
    "Eén van de meest invloedrijke artiesten uit Brazilië speelt vanavond in Melkweg.";

  it("flags a Dutch description with one finding on `description`", () => {
    const result = auditEventDraftData(payloadWith({ description: DUTCH_DESCRIPTION }));
    const langFindings = result.findings.filter((f) => /non-English/.test(f.message));
    expect(langFindings).toHaveLength(1);
    expect(langFindings[0]!.field).toBe("description");
  });

  it("does not flag the FULL_PAYLOAD English description", () => {
    const result = auditEventDraftData(FULL_PAYLOAD);
    expect(result.findings.some((f) => /non-English/.test(f.message))).toBe(false);
  });

  it("does not flag English that quotes a Dutch album title in italics", () => {
    const description =
      "She returns to the stage with songs from her new album *Iemand Die Op Sarah Lijkt*, joined by a six-piece band.";
    const result = auditEventDraftData(
      payloadWith({ description, description_paragraphs: [ENGLISH_PARAGRAPH] }),
    );
    expect(result.findings.some((f) => /non-English/.test(f.message))).toBe(false);
  });

  it.each([
    ["Spanish", SPANISH_DESCRIPTION],
    ["French", FRENCH_DESCRIPTION],
    ["Portuguese", PORTUGUESE_DESCRIPTION],
  ])("flags a %s description with one finding on `description`", (_lang, description) => {
    const result = auditEventDraftData(payloadWith({ description }));
    const langFindings = result.findings.filter((f) => /non-English/.test(f.message));
    expect(langFindings).toHaveLength(1);
    expect(langFindings[0]!.field).toBe("description");
  });

  it("does not flag empty description / empty paragraphs", () => {
    const result = auditEventDraftData(
      payloadWith({ description: "", description_paragraphs: [] }),
    );
    expect(result.findings.some((f) => /non-English/.test(f.message))).toBe(false);
  });

  it("flags only the Dutch paragraph in a mixed [English, Dutch] paragraphs array", () => {
    const result = auditEventDraftData(
      payloadWith({
        description: ENGLISH_DESCRIPTION,
        description_paragraphs: [ENGLISH_PARAGRAPH, DUTCH_PARAGRAPH],
      }),
    );
    const langFindings = result.findings.filter((f) => /non-English/.test(f.message));
    expect(langFindings).toHaveLength(1);
    expect(langFindings[0]!.field).toBe("description_paragraphs[1]");
  });

  it("emits findings whose `charter_anchor` resolves to the translation section", () => {
    const result = auditEventDraftData(payloadWith({ description: DUTCH_DESCRIPTION }));
    const langFinding = result.findings.find((f) => /non-English/.test(f.message));
    expect(langFinding?.charter_anchor).toBe("translation");
    expect(langFinding?.rule_id).toBe("translation.description_not_english");
    expect(langFinding?.action).toContain("proper names");
  });

  // Item 3 — `lineup_text` joins the description slots in requiring English.
  it("flags Dutch lineup_text", () => {
    const result = auditEventDraftData(
      payloadWith({
        lineup_text:
          "Wodan Boys, gevolgd door Fellatio. Aanvang 21:30, deuren open vanaf 20:30.",
      }),
    );
    const f = result.findings.find(
      (x) => x.rule_id === "translation.lineup_not_english",
    );
    expect(f?.field).toBe("lineup_text");
  });

  it("does not flag English lineup_text quoting a Dutch album title", () => {
    const result = auditEventDraftData(
      payloadWith({
        lineup_text:
          "She closes the night with songs from her new album *Iemand Die Op Sarah Lijkt*.",
      }),
    );
    expect(
      result.findings.some(
        (x) => x.rule_id === "translation.lineup_not_english",
      ),
    ).toBe(false);
  });

  it("does not flag short English lineup_text below the franc threshold", () => {
    // detectNonEnglish returns "skip" below MIN_LEN (24 chars) — short
    // running orders should never falsely flag.
    const result = auditEventDraftData(payloadWith({ lineup_text: "DJ Sets" }));
    expect(
      result.findings.some(
        (x) => x.rule_id === "translation.lineup_not_english",
      ),
    ).toBe(false);
  });

  it("does not flag English lineup_text with a Dutch director's name", () => {
    // Most likely false-positive vector for legitimately English copy
    // referencing Dutch venues / directors / titles. franc handles this
    // for body slots; same protection must extend to lineup_text.
    const result = auditEventDraftData(
      payloadWith({
        lineup_text:
          "Eline Arbo's ITA Ensemble closes the night with a 70-minute set drawn from the company's 2025 repertoire.",
      }),
    );
    expect(
      result.findings.some(
        (x) => x.rule_id === "translation.lineup_not_english",
      ),
    ).toBe(false);
  });
});

describe("auditEmbedUrlLiveness / blocking vs warnings", () => {
  const originalFetch = globalThis.fetch;

  afterEach(() => {
    globalThis.fetch = originalFetch;
  });

  const withOneEmbed: EventDraftData = {
    ...FULL_PAYLOAD,
    embed_urls: [
      { url: "https://open.spotify.com/artist/0wbV1wgB1IpDFvPI8jUyak", platform: "spotify" },
    ],
    entities: [],
  };

  it("classifies 'not_found' probes as blocking findings", async () => {
    globalThis.fetch = (async () => new Response("Not Found", { status: 404 })) as typeof fetch;
    const result = await auditEmbedUrlLiveness(withOneEmbed);
    expect(result.findings.length).toBe(1);
    // The warnings channel was dropped — transient probe failures
    // are findings (block) too.
    expect(result.pass).toBe(false);
  });

  it("promotes transient network failures to blocking findings (no warn-only tier)", async () => {
    globalThis.fetch = (async () => {
      throw new Error("connect ECONNREFUSED 127.0.0.1:443");
    }) as typeof fetch;
    const result = await auditEmbedUrlLiveness(withOneEmbed);
    // A DNS hiccup retried once and still unreachable blocks — there is
    // no soft tier agents can reward-hack into routine ingest.
    expect(result.findings.length).toBe(1);
    // The warnings channel was dropped — transient probe failures
    // are findings (block) too.
    expect(result.pass).toBe(false);
    expect(/unreachable/i.test(result.findings[0]?.message ?? "")).toBe(true);
  });

  it("does not honour the test escape hatch outside NODE_ENV=test", async () => {
    // `LP_DISABLE_LIVENESS_PROBES=1` alone must not bypass the gate —
    // production environments would unset NODE_ENV (or set it to
    // "production"), which leaves the contract intact.
    const originalNodeEnv = process.env.NODE_ENV;
    const originalDisable = process.env.LP_DISABLE_LIVENESS_PROBES;
    process.env.NODE_ENV = "production";
    process.env.LP_DISABLE_LIVENESS_PROBES = "1";
    let probed = 0;
    globalThis.fetch = (async () => {
      probed += 1;
      return new Response("Not Found", { status: 404 });
    }) as typeof fetch;
    try {
      const result = await auditEmbedUrlLiveness(withOneEmbed);
      expect(probed).toBe(1);
      expect(result.findings.length).toBe(1);
    } finally {
      if (originalNodeEnv === undefined) delete process.env.NODE_ENV;
      else process.env.NODE_ENV = originalNodeEnv;
      if (originalDisable === undefined) delete process.env.LP_DISABLE_LIVENESS_PROBES;
      else process.env.LP_DISABLE_LIVENESS_PROBES = originalDisable;
    }
  });
});

describe("auditEmbedProviderCoverage", () => {
  function musicEvent(overrides: Partial<EventDraftData> = {}): EventDraftData {
    return payloadWith({
      is_music_event: true,
      embed_urls: [],
      entities: [],
      performers: [],
      ...overrides,
    });
  }

  it("blocks a music event with zero music-platform coverage", () => {
    const result = auditEventDraftData(musicEvent({ performers: ["A"] }));
    const coverageBlock = result.findings.find(
      (f) => /no music-platform link populated/i.test(f.message),
    );
    expect(coverageBlock).toBeDefined();
    expect(coverageBlock?.field).toBe("embed_urls");
  });

  it("passes a music event with one Bandcamp embed", () => {
    const result = auditEventDraftData(
      musicEvent({
        performers: ["A"],
        embed_urls: [
          {
            url: "https://bandcamp.com/EmbeddedPlayer/album=12345/size=large/",
            platform: "bandcamp",
          },
        ],
      }),
    );
    expect(
      result.findings.find((f) => /no music-platform link populated/i.test(f.message)),
    ).toBeUndefined();
  });

  it("passes a music event with one Spotify entity link only (no event-level embed)", () => {
    const result = auditEventDraftData(
      musicEvent({
        performers: ["Aizy"],
        entities: [
          {
            name: "Aizy",
            entity_type: "musician",
            description: "DJ",
            event_role: "headliner",
            links: [
              { type: "spotify", url: "https://open.spotify.com/artist/3GrpEKnBurYtKgc6zfqGI2" },
            ],
          },
        ],
      }),
    );
    expect(
      result.findings.find((f) => /no music-platform link populated/i.test(f.message)),
    ).toBeUndefined();
  });

  it("does not fire on a non-music event with empty coverage", () => {
    const result = auditEventDraftData(
      payloadWith({
        is_music_event: false,
        embed_urls: [],
        entities: [],
        performers: [],
      }),
    );
    expect(
      result.findings.find((f) => /no music-platform link populated/i.test(f.message)),
    ).toBeUndefined();
  });
});

describe("computeEmbedCoverage (envelope data)", () => {
  it("reports populated/empty per music platform in priority order", async () => {
    const { computeEmbedCoverage } = await import("./event-draft-audit");
    const coverage = computeEmbedCoverage(
      payloadWith({
        embed_urls: [
          { url: "https://bandcamp.com/EmbeddedPlayer/album=12345/size=large/", platform: "bandcamp" },
        ],
        entities: [
          {
            name: "Aizy",
            entity_type: "musician",
            event_role: "headliner",
            links: [
              { type: "spotify", url: "https://open.spotify.com/artist/3GrpEKnBurYtKgc6zfqGI2" },
            ],
          },
        ],
      }),
    );
    const platforms = coverage.map((c) => c.platform);
    expect(platforms).toEqual(["bandcamp", "spotify", "soundcloud", "youtube"]);
    const populated = Object.fromEntries(
      coverage.map((c) => [c.platform, c.populated] as const),
    );
    expect(populated.bandcamp).toBe(true);
    expect(populated.spotify).toBe(true);
    expect(populated.soundcloud).toBe(false);
    expect(populated.youtube).toBe(false);
  });
});

describe("Bandcamp in the audit", () => {
  it("satisfies embed_urls when given an EmbeddedPlayer URL", () => {
    const result = auditEventDraftData(
      payloadWith({
        embed_urls: [
          {
            url: "https://bandcamp.com/EmbeddedPlayer/album=12345/size=large/",
            platform: "bandcamp",
          },
        ],
      }),
    );
    const embedPresence = result.findings.find((f) => f.field === "embed_urls");
    expect(embedPresence).toBeUndefined();
  });

  it("rejects Bandcamp share URLs in embed_urls with a distinct remedy", () => {
    const result = auditEventDraftData(
      payloadWith({
        embed_urls: [
          { url: "https://alkerdeel.bandcamp.com/album/xyz", platform: "bandcamp" },
        ],
      }),
    );
    const hit = result.findings.find(
      (f) =>
        f.field === "embed_urls[0].url" &&
        /Share ?\/ ?Embed/i.test(f.action),
    );
    expect(hit).toBeDefined();
  });

  it("accepts a Bandcamp share URL on an entity link (entity-link context)", () => {
    const result = auditEventDraftData(
      payloadWith({
        embed_urls: [
          {
            url: "https://bandcamp.com/EmbeddedPlayer/album=12345/size=large/",
            platform: "bandcamp",
          },
        ],
        entities: [
          {
            name: "Alkerdeel",
            entity_type: "artist",
            event_role: "headliner",
            description: "Belgian blackened sludge.",
            links: [
              { type: "bandcamp", url: "https://alkerdeel.bandcamp.com/album/endling" },
            ],
          },
        ],
        performers: ["Alkerdeel"],
      }),
    );
    // No shape finding for the entity bandcamp link — share URL is canonical.
    const shapeHit = result.findings.find(
      (f) => f.field === "entities[0].links[0].url",
    );
    expect(shapeHit).toBeUndefined();
    // No music-link-coverage hit either — bandcamp counts as a music link.
    const coverageHit = result.findings.find(
      (f) => f.field === "entities[0].links",
    );
    expect(coverageHit).toBeUndefined();
  });

  it("music-embed audit message names Bandcamp first", () => {
    const result = auditEventDraftData(
      payloadWith({ embed_urls: [], is_music_event: true }),
    );
    const hit = result.findings.find((f) => f.field === "embed_urls");
    expect(hit).toBeDefined();
    expect(hit?.action).toContain("Bandcamp");
    // Priority order in the message lists Bandcamp before Spotify.
    expect(hit?.action.indexOf("Bandcamp")).toBeLessThan(
      hit?.action.indexOf("Spotify") ?? -1,
    );
  });

  // Entity-link URLs are landing pages, not embed-renderer surfaces.
  // Shape check stays on `embed_urls[]` only — non-canonical share /
  // artist / playlist URLs pass on entity links.
  it("accepts a Bandcamp artist-page URL on an entity link", () => {
    const result = auditEventDraftData(
      payloadWith({
        embed_urls: [
          {
            url: "https://bandcamp.com/EmbeddedPlayer/album=12345/size=large/",
            platform: "bandcamp",
          },
        ],
        entities: [
          {
            name: "Miniskirt",
            entity_type: "artist",
            event_role: "headliner",
            description: "Brisbane noise rock.",
            links: [
              // Artist-page URL — not embeddable, but a valid landing
              // page. Pre-0.18 lint rejected this.
              { type: "bandcamp", url: "https://miniskirt666.bandcamp.com/" },
            ],
          },
        ],
        performers: ["Miniskirt"],
      }),
    );
    expect(
      result.findings.find((f) => f.field === "entities[0].links[0].url"),
    ).toBeUndefined();
  });

  it("accepts a Spotify /embed/album/<id> URL on an entity link", () => {
    const result = auditEventDraftData(
      payloadWith({
        embed_urls: [
          {
            url: "https://bandcamp.com/EmbeddedPlayer/album=12345/size=large/",
            platform: "bandcamp",
          },
        ],
        entities: [
          {
            name: "Zack Lober Group",
            entity_type: "artist",
            event_role: "headliner",
            description: "Bassist-led jazz quartet.",
            links: [
              {
                type: "spotify",
                url: "https://open.spotify.com/embed/album/2IEKZcBQyuVhHxiDfvUvfb",
              },
            ],
          },
        ],
        performers: ["Zack Lober Group"],
      }),
    );
    expect(
      result.findings.find((f) => f.field === "entities[0].links[0].url"),
    ).toBeUndefined();
  });
});

// ---------------------------------------------------------------------------
// Contradiction detection
// ---------------------------------------------------------------------------

describe("contradiction detection", () => {
  // R-STATUS-03
  it("flags is_postponed && is_sold_out (R-STATUS-03)", () => {
    const result = auditEventDraftData(
      payloadWith({ is_postponed: true, is_sold_out: true }),
    );
    expect(result.findings.some((f) => f.field === "is_sold_out")).toBe(true);
  });

  // R-TIME-02
  it("flags overlapping datetime ranges (R-TIME-02)", () => {
    const result = auditEventDraftData(
      payloadWith({
        event_datetime_ranges: [
          { start: "2027-05-21T20:00:00+02:00", stop: "2027-05-21T23:00:00+02:00" },
          { start: "2027-05-21T22:00:00+02:00", stop: "2027-05-22T01:00:00+02:00" },
        ],
      }),
    );
    const hit = result.findings.find(
      (f) => f.field === "event_datetime_ranges" && /overlap/i.test(f.message),
    );
    expect(hit).toBeDefined();
    expect(hit?.message).toContain("[0]");
    expect(hit?.message).toContain("[1]");
  });

  it("does not flag disjoint datetime ranges", () => {
    const result = auditEventDraftData(
      payloadWith({
        event_datetime_ranges: [
          { start: "2027-05-21T20:00:00+02:00", stop: "2027-05-21T23:00:00+02:00" },
          { start: "2027-05-22T20:00:00+02:00", stop: "2027-05-22T23:00:00+02:00" },
        ],
      }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "event_datetime_ranges" && /overlap/i.test(f.message),
      ),
    ).toBe(false);
  });

  // R-TIME-05
  it("flags 3+ ranges on the same weekday <7 days apart as a recurring series (R-TIME-05)", () => {
    const result = auditEventDraftData(
      payloadWith({
        event_datetime_ranges: [
          // All three are Fridays one week apart
          { start: "2027-05-07T20:00:00+02:00" },
          { start: "2027-05-14T20:00:00+02:00" },
          { start: "2027-05-21T20:00:00+02:00" },
        ],
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field === "event_datetime_ranges" &&
          /recurring weekly series/i.test(f.message),
      ),
    ).toBe(true);
  });

  it("does not flag ranges with mixed weekdays as a recurring series", () => {
    const result = auditEventDraftData(
      payloadWith({
        event_datetime_ranges: [
          { start: "2027-05-07T20:00:00+02:00" }, // Fri
          { start: "2027-05-08T20:00:00+02:00" }, // Sat
          { start: "2027-05-14T20:00:00+02:00" }, // Fri
        ],
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field === "event_datetime_ranges" &&
          /recurring weekly series/i.test(f.message),
      ),
    ).toBe(false);
  });

  // R-PRICE-05
  it("flags free pricing carrying a ticketing_url (R-PRICE-05)", () => {
    const result = auditEventDraftData(
      payloadWith({
        pricing: { free: true, amount: null, currency: null },
        ticketing_url: "https://example.com/free-rsvp",
      }),
    );
    expect(result.findings.some((f) => f.field === "ticketing_url")).toBe(true);
  });

  // R-MUSIC-01
  it("flags non-music event carrying embed_urls (R-MUSIC-01)", () => {
    const result = auditEventDraftData(
      payloadWith({
        is_music_event: false,
        embed_urls: [
          { url: "https://open.spotify.com/artist/0wbV1wgB1IpDFvPI8jUyak", platform: "spotify" },
        ],
        performers: [],
        entities: [],
      }),
    );
    const hit = result.findings.find(
      (f) => f.field === "embed_urls" && /is_music_event: false/.test(f.message),
    );
    expect(hit).toBeDefined();
  });

  // R-MUSIC-03
  it("flags music event with no performers, entities, or embeds (R-MUSIC-03)", () => {
    const result = auditEventDraftData(
      payloadWith({
        is_music_event: true,
        performers: [],
        entities: [],
        embed_urls: [],
      }),
    );
    const hit = result.findings.find(
      (f) => f.field === "performers" && /Music event has no/i.test(f.message),
    );
    expect(hit).toBeDefined();
  });

  // R-ENTITY-01
  it("flags entities and performers fully disjoint by name (R-ENTITY-01)", () => {
    const result = auditEventDraftData(
      payloadWith({
        performers: ["Omar Souleyman"],
        entities: [
          {
            name: "Some Promoter",
            entity_type: "promoter",
            description: "A promoter",
            event_role: "promoter",
            links: [{ type: "instagram", url: "https://instagram.com/somepromoter" }],
          },
        ],
      }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "entities" && /share zero names/.test(f.message),
      ),
    ).toBe(true);
  });

  // Reconcile R-ENTITY-01 with the name-parity rule: a draft where
  // every performer is mirrored into `entities[].name` exactly (modulo
  // case + accents + `&`/`+` ↔ `and`) must NOT trip the disjoint
  // contradiction. Without shared normalization the two rules disagree.
  it("does not flag disjoint when name parity is satisfied (Toumani Diabaté ↔ Toumani Diabate)", () => {
    const result = auditEventDraftData(
      payloadWith({
        is_music_event: false,
        embed_urls: [],
        performers: ["Toumani Diabaté"],
        entities: [
          {
            name: "Toumani Diabate",
            entity_type: "musician",
            event_role: "headliner",
            description: "Kora player.",
            links: null,
          },
        ],
      }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "entities" && /share zero names/.test(f.message),
      ),
    ).toBe(false);
  });

  // R-ENTITY-02
  it("flags entity duplicates by (name, entity_type) (R-ENTITY-02)", () => {
    const result = auditEventDraftData(
      payloadWith({
        performers: ["Omar Souleyman"],
        entities: [
          {
            name: "Omar Souleyman",
            entity_type: "artist",
            description: "Syrian dabke musician",
            event_role: "headliner",
            links: [{ type: "spotify", url: "https://open.spotify.com/artist/0wbV1wgB1IpDFvPI8jUyak" }],
          },
          {
            name: "Omar Souleyman",
            entity_type: "artist",
            description: "Duplicate row",
            event_role: "headliner",
            links: [{ type: "instagram", url: "https://instagram.com/omarsouleyman" }],
          },
        ],
      }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "entities[1]" && /duplicates by .name, entity_type/.test(f.message),
      ),
    ).toBe(true);
  });

  // R-ENTITY-03
  it("flags duplicate performer names (R-ENTITY-03)", () => {
    const result = auditEventDraftData(
      payloadWith({ performers: ["Omar Souleyman", "Omar Souleyman"] }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "performers" && /are duplicates/.test(f.message),
      ),
    ).toBe(true);
  });

  // R-ENTITY-04
  it("flags entity name equal to venue_name (R-ENTITY-04)", () => {
    const result = auditEventDraftData(
      payloadWith({
        venue_name: "Melkweg",
        entities: [
          {
            name: "Melkweg",
            entity_type: "venue",
            description: "The venue itself.",
            event_role: "host",
            links: [{ type: "website", url: "https://melkweg.nl/" }],
          },
        ],
        performers: ["Melkweg"],
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field === "entities[0].name" &&
          /equals `venue_name`/.test(f.message),
      ),
    ).toBe(true);
  });

  // R-TITLE-01
  it("flags title equal to venue_name (R-TITLE-01)", () => {
    const result = auditEventDraftData(
      payloadWith({ title: "Melkweg", venue_name: "Melkweg" }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "title" && /equals `venue_name`/.test(f.message),
      ),
    ).toBe(true);
  });

  // R-TITLE-02
  it("flags title prefixing venue_name with em dash (R-TITLE-02)", () => {
    const result = auditEventDraftData(
      payloadWith({
        title: "Melkweg — Omar Souleyman",
        venue_name: "Melkweg",
      }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "title" && /prefixes the venue name/.test(f.message),
      ),
    ).toBe(true);
  });

  it("flags title prefixing venue_name with colon (R-TITLE-02)", () => {
    const result = auditEventDraftData(
      payloadWith({
        title: "Melkweg: Omar Souleyman",
        venue_name: "Melkweg",
      }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "title" && /prefixes the venue name/.test(f.message),
      ),
    ).toBe(true);
  });

  // R-DESC-01
  it("flags description containing venue_name verbatim (R-DESC-01)", () => {
    const result = auditEventDraftData(
      payloadWith({
        venue_name: "Melkweg",
        description: "Omar Souleyman returns to Melkweg with a full band.",
      }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "description" && /contains `venue_name`/.test(f.message),
      ),
    ).toBe(true);
  });

  // The 20-char floor (R-DESC-02) was replaced with a 60-char /
  // 10-word substantiveness floor enforced by `auditDescriptionSubstance`.
  it("flags description shorter than the char floor (60)", () => {
    const result = auditEventDraftData(payloadWith({ description: "Too short." }));
    expect(
      result.findings.some(
        (f) =>
          f.field === "description" &&
          /character/i.test(f.message) &&
          /min 60/i.test(f.message),
      ),
    ).toBe(true);
  });

  // R-DESC-03
  it("flags description byte-identical to description_paragraphs[0] (R-DESC-03)", () => {
    const hook = "The Syrian dabke phenomenon returns to Amsterdam.";
    const result = auditEventDraftData(
      payloadWith({
        description: hook,
        description_paragraphs: [hook, "Body para two."],
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field === "description" && /byte-identical to `description_paragraphs/.test(f.message),
      ),
    ).toBe(true);
  });

  // R-LINEUP-02
  it("flags lineup_text equal to title (R-LINEUP-02)", () => {
    const result = auditEventDraftData(
      payloadWith({ title: "Omar Souleyman", lineup_text: "Omar Souleyman" }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "lineup_text" && /equals `title`/.test(f.message),
      ),
    ).toBe(true);
  });

  // R-LINEUP-03 (logistics tokens)
  it("flags lineup_text with `doors` token (R-LINEUP-03)", () => {
    const result = auditEventDraftData(
      payloadWith({ lineup_text: "Doors 19:30, support 20:00, headliner 21:30." }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "lineup_text" && /logistics tokens/.test(f.message),
      ),
    ).toBe(true);
  });

  // R-LINEUP-03 (ISO timestamp)
  it("flags lineup_text with embedded ISO timestamp (R-LINEUP-03)", () => {
    const result = auditEventDraftData(
      payloadWith({
        lineup_text: "Set 1: Omar Souleyman 2027-05-21T21:30:00+02:00",
      }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "lineup_text" && /ISO timestamp/.test(f.message),
      ),
    ).toBe(true);
  });

  // Regression: the Dutch preposition "door" ("by"/"through") is a standalone
  // word with word boundaries and used to collide with the singular branch of
  // `\b(doors?|start|end)\b/i`. The plural-only regex must let it through.
  it("does not flag Dutch 'door' (preposition) in lineup_text", () => {
    const result = auditEventDraftData(
      payloadWith({ lineup_text: "Gepresenteerd door EKKO." }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "lineup_text" && /logistics tokens/.test(f.message),
      ),
    ).toBe(false);
  });

  it("does not flag Dutch 'gevolgd door' phrasing in lineup_text", () => {
    const result = auditEventDraftData(
      payloadWith({
        lineup_text: "Wodan Boys, gevolgd door Fellatio.",
      }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "lineup_text" && /logistics tokens/.test(f.message),
      ),
    ).toBe(false);
  });

  // Regression: FULL_PAYLOAD must continue to pass clean.
  it("FULL_PAYLOAD baseline still passes after contradiction rules", () => {
    const result = auditEventDraftData(FULL_PAYLOAD);
    expect(result.pass).toBe(true);
    expect(result.findings).toHaveLength(0);
  });
});

// ---------------------------------------------------------------------------
// Reward-hack-proof audit regressions.
//
// Each test below maps 1:1 to a concrete offender from a 167-event Haiku
// ingest that exposed every "any non-empty string passes" presence check.
// Re-running the ingest under the new audit must block every event below.
// ---------------------------------------------------------------------------

describe("auditDescriptionSubstance", () => {
  it("blocks `description: \"Erykah Badu.\"` (too short, too few words)", () => {
    const result = auditEventDraftData(
      payloadWith({
        title: "Erykah Badu",
        performers: ["Erykah Badu"],
        description: "Erykah Badu.",
      }),
    );
    const descFindings = result.findings.filter((f) => f.field === "description");
    expect(descFindings.some((f) => /min 60/.test(f.message))).toBe(true);
    expect(descFindings.some((f) => /min 10/.test(f.message))).toBe(true);
  });

  it("blocks single-performer-name description even when length passes", () => {
    const result = auditEventDraftData(
      payloadWith({
        performers: ["The Comet Is Coming"],
        // 60+ chars, 10+ words, but matches just the performer name lowercased
        description: "the comet is coming",
      }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "description" && /just the performer name/.test(f.message),
      ),
    ).toBe(true);
  });

  it("blocks `description` that echoes the title (`Lunch at Café Gilde at OT301.`)", () => {
    const result = auditEventDraftData(
      payloadWith({
        title: "Lunch at Café Gilde",
        performers: [],
        // Short and overlaps title heavily
        description: "Lunch at Café Gilde at OT301.",
      }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "description" && /echoes the title/.test(f.message),
      ),
    ).toBe(true);
  });
});

describe("auditContent + per-slot description shape", () => {
  it("blocks when description is missing even with strong body slots", () => {
    const result = auditEventDraftData(
      payloadWith({
        description: null,
        description_paragraphs: [
          "Para one. Two sentences. Three sentences. Four sentences.",
          "Para two. Two sentences. Three sentences. Four sentences.",
        ],
      }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "description" && /description\.intro.*hook/i.test(f.message),
      ),
    ).toBe(true);
  });

  it("blocks when both body slots are empty even with strong description", () => {
    const result = auditEventDraftData(
      payloadWith({
        description:
          "A genuinely substantive hook that hits the audit length floor for description copy on the event page.",
        description_paragraphs: [],
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /lineup_focus.*empty/i.test(f.message),
      ),
    ).toBe(true);
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs[1]" &&
          /experience_focus.*empty/i.test(f.message),
      ),
    ).toBe(true);
  });

  it("flags `experience_focus` empty when only one body slot is filled", () => {
    const result = auditEventDraftData(
      payloadWith({
        description_paragraphs: [
          "Single body slot. Two. Three. Four sentences.",
        ],
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs[1]" &&
          /experience_focus.*empty/i.test(f.message),
      ),
    ).toBe(true);
  });

  it("flags an over-populated `description_paragraphs` (more than 2 slots)", () => {
    const result = auditEventDraftData(
      payloadWith({
        description_paragraphs: [
          "Slot one. Two sentences. Three sentences. Four sentences.",
          "Slot two. Two sentences. Three sentences. Four sentences.",
          "Slot three sneaks in via --set. Should not happen.",
        ],
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs" &&
          /3 non-empty entries.*exactly 2/.test(f.message),
      ),
    ).toBe(true);
  });
});

// The data pipeline is invisible to readers; description prose must
// never mention scraping. Hard-block on the bare word in any slot.
describe("auditScrapingLeak", () => {
  it("blocks the word `scraping` in description.intro", () => {
    const result = auditEventDraftData(
      payloadWith({
        description:
          "Tickets are per person and there are 48 remaining at the time of scraping.",
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field === "description.intro" &&
          f.rule_id === "editorial.scraping_in_description",
      ),
    ).toBe(true);
  });

  it("blocks the word `scraping` in description.lineup_focus", () => {
    const result = auditEventDraftData(
      payloadWith({
        description_paragraphs: [
          "The lineup at the time of scraping reads as four acts on rotation through the night.",
          "Strong second-slot prose, on a different topic from the first slot.",
        ],
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field === "description.lineup_focus" &&
          f.rule_id === "editorial.scraping_in_description",
      ),
    ).toBe(true);
  });

  it("is case-insensitive (matches `Scraping`, `SCRAPING`)", () => {
    const result = auditEventDraftData(
      payloadWith({
        description:
          "A long enough hook to clear the substantiveness floor — Scraping the source page yielded forty-eight remaining tickets right now.",
      }),
    );
    expect(
      result.findings.some(
        (f) => f.rule_id === "editorial.scraping_in_description",
      ),
    ).toBe(true);
  });

  it("does not match substrings inside other words (does not flag `scraper`/`screen-scraping`)", () => {
    const result = auditEventDraftData(
      payloadWith({
        description:
          "The DJ pulls vinyl from a screenscraper sample library, then strings cut from a typewriter ribbon.",
      }),
    );
    expect(
      result.findings.some(
        (f) => f.rule_id === "editorial.scraping_in_description",
      ),
    ).toBe(false);
  });
});

describe("auditLineupPlaceholders", () => {
  it.each([
    ["TBA"],
    ["tba"],
    ["TBC"],
    ["TBD"],
    ["To be announced"],
    ["Coming soon"],
    ["Lineup TBA"],
    ["Artists TBA"],
  ])("blocks `lineup_text: \"%s\"`", (placeholder) => {
    const result = auditEventDraftData(payloadWith({ lineup_text: placeholder }));
    expect(
      result.findings.some(
        (f) => f.field === "lineup_text" && /placeholder/.test(f.message),
      ),
    ).toBe(true);
  });

  it("blocks `description` that is just `TBA`", () => {
    const result = auditEventDraftData(
      payloadWith({ description: "TBA" }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "description" && /placeholder/.test(f.message),
      ),
    ).toBe(true);
  });

  it("blocks paragraph that is just `Coming soon`", () => {
    const result = auditEventDraftData(
      payloadWith({
        description_paragraphs: [
          "Real opening paragraph. Two. Three. Four sentences.",
          "Coming soon",
        ],
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs[1]" &&
          /placeholder/.test(f.message),
      ),
    ).toBe(true);
  });
});

describe("auditLineupTemplateEcho", () => {
  it("blocks `lineup_text: \"Event at Melkweg (Max).\"` when venue_name is `Melkweg`", () => {
    const result = auditEventDraftData(
      payloadWith({
        venue_name: "Melkweg",
        lineup_text: "Event at Melkweg (Max).",
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field === "lineup_text" && /matches the template/.test(f.message),
      ),
    ).toBe(true);
  });

  it("blocks paragraph that matches `<title> at <venue_name>` template", () => {
    const result = auditEventDraftData(
      payloadWith({
        title: "Sona Jobarteh",
        venue_name: "TivoliVredenburg",
        description_paragraphs: [
          "Sona Jobarteh at TivoliVredenburg.",
          "Real second paragraph. Two. Three. Four sentences.",
        ],
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field === "description_paragraphs[0]" &&
          /matches the template/.test(f.message),
      ),
    ).toBe(true);
  });
});

describe("auditTagSubstance", () => {
  it("blocks `tags: [\"amsterdam\", \"concert\"]` when venue_city=Amsterdam, event_type=concert", () => {
    const result = auditEventDraftData(
      payloadWith({
        venue_city: "Amsterdam",
        event_type: "concert",
        tags: ["amsterdam", "concert"],
      }),
    );
    const tagFindings = result.findings.filter((f) => f.field === "tags");
    expect(
      tagFindings.some((f) => /min 3/i.test(f.message)),
    ).toBe(true);
    expect(
      tagFindings.some((f) =>
        /Every tag is either `venue_city`/.test(f.message),
      ),
    ).toBe(true);
  });

  it("blocks tags = [city, event_type, redundant-city] (every tag echoes)", () => {
    const result = auditEventDraftData(
      payloadWith({
        venue_city: "Amsterdam",
        event_type: "concert",
        tags: ["amsterdam", "concert", "amsterdam"],
      }),
    );
    expect(
      result.findings.some(
        (f) => f.field === "tags" && /Every tag is either/.test(f.message),
      ),
    ).toBe(true);
  });

  it("passes a 4-tag set with at least one non-city/non-type tag", () => {
    const result = auditEventDraftData(
      payloadWith({
        venue_city: "Amsterdam",
        event_type: "concert",
        tags: ["dabke", "techno", "energetic", "amsterdam"],
      }),
    );
    expect(result.findings.filter((f) => f.field === "tags")).toEqual([]);
  });
});

describe("auditParticipantEntityCoverage — exact name parity", () => {
  it("blocks even when `is_music_event: false` if performers lack matching entities", () => {
    const result = auditEventDraftData(
      payloadWith({
        is_music_event: false,
        embed_urls: [],
        performers: ["Speaker A", "Speaker B", "Speaker C"],
        entities: [],
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field === "entities" &&
          /Performers without a matching entity/.test(f.message),
      ),
    ).toBe(true);
  });

  it("flags performers when the entity drops a stage-name prefix (DJ Aizy ↔ Aizy)", () => {
    // Regression for the fuzzy-stage-name-prefix vocabulary that used
    // to silently match "DJ Aizy" against "Aizy". The audit now
    // requires the agent to mirror the performer string into
    // `entities[].name` verbatim (modulo case + accents + `&`/`+` ↔
    // `and`); cosmetic prefixes are part of the name, not noise.
    const result = auditEventDraftData(
      payloadWith({
        is_music_event: false,
        embed_urls: [],
        performers: ["DJ Aizy"],
        entities: [
          {
            name: "Aizy",
            entity_type: "musician",
            event_role: "headliner",
            description: "Resident DJ.",
            links: null,
          },
        ],
      }),
    );
    const hit = result.findings.find(
      (f) =>
        f.field === "entities" &&
        /Performers without a matching entity/.test(f.message),
    );
    expect(hit).toBeDefined();
    expect(hit?.message).toContain("DJ Aizy");
  });

  it("matches performers across accent folding (Toumani Diabaté ↔ Toumani Diabate)", () => {
    const result = auditEventDraftData(
      payloadWith({
        is_music_event: false,
        embed_urls: [],
        performers: ["Toumani Diabaté"],
        entities: [
          {
            name: "Toumani Diabate",
            entity_type: "musician",
            event_role: "headliner",
            description: "Kora player.",
            links: null,
          },
        ],
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field === "entities" &&
          /Performers without a matching entity/.test(f.message),
      ),
    ).toBe(false);
  });

  it("matches performers across `&`/`+` ↔ `and`", () => {
    const result = auditEventDraftData(
      payloadWith({
        is_music_event: false,
        embed_urls: [],
        performers: ["Simon & Garfunkel"],
        entities: [
          {
            name: "Simon and Garfunkel",
            entity_type: "musician",
            event_role: "headliner",
            description: "Folk duo.",
            links: null,
          },
        ],
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field === "entities" &&
          /Performers without a matching entity/.test(f.message),
      ),
    ).toBe(false);
  });

  it("blocks when entities are present but no name matches the performer", () => {
    const result = auditEventDraftData(
      payloadWith({
        is_music_event: false,
        embed_urls: [],
        performers: ["DJ Aizy"],
        entities: [
          {
            name: "Unrelated Promoter Collective",
            entity_type: "promoter",
            event_role: "presenter",
            description: "Promoter.",
            links: null,
          },
        ],
      }),
    );
    const hit = result.findings.find(
      (f) =>
        f.field === "entities" &&
        /Performers without a matching entity/.test(f.message),
    );
    expect(hit).toBeDefined();
    expect(hit?.message).toContain("DJ Aizy");
  });

  it("accepts an entity with `links: null` when the name matches", () => {
    const result = auditEventDraftData(
      payloadWith({
        is_music_event: false,
        embed_urls: [],
        performers: ["Aizy"],
        entities: [
          {
            name: "Aizy",
            entity_type: "musician",
            event_role: "headliner",
            description: "DJ.",
            links: null,
          },
        ],
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field === "entities" &&
          /Performers without a matching entity/.test(f.message),
      ),
    ).toBe(false);
  });

  it("surfaces missing_entities in finding.data for agent self-correction", () => {
    const result = auditEventDraftData(
      payloadWith({
        is_music_event: false,
        embed_urls: [],
        performers: ["Aizy", "Fabel"],
        entities: [],
      }),
    );
    const hit = result.findings.find(
      (f) =>
        f.field === "entities" &&
        /Performers without a matching entity/.test(f.message),
    );
    expect(hit).toBeDefined();
    expect(hit?.data?.missing_entities).toEqual(["Aizy", "Fabel"]);
  });
});

describe("auditMusicEvidenceConsistency", () => {
  it("blocks `is_music_event: false` paired with a Spotify link in entity", () => {
    const result = auditEventDraftData(
      payloadWith({
        is_music_event: false,
        embed_urls: [],
        performers: [],
        entities: [
          {
            name: "Artist Name",
            entity_type: "artist",
            event_role: "headliner",
            description: "Artist bio.",
            links: [
              {
                type: "spotify",
                url: "https://open.spotify.com/artist/0wbV1wgB1IpDFvPI8jUyak",
              },
            ],
          },
        ],
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field.startsWith("entities[") &&
          f.field.endsWith(".url") &&
          /music-platform URL/.test(f.message),
      ),
    ).toBe(true);
  });

  it("blocks `is_music_event: false` paired with a Bandcamp URL in description prose", () => {
    const result = auditEventDraftData(
      payloadWith({
        is_music_event: false,
        embed_urls: [],
        performers: [],
        entities: [],
        // Long enough to clear the substantiveness floor on its own.
        description:
          "An evening of folk standards drawn from a longstanding catalogue. See https://artist.bandcamp.com/album/standards for the source.",
      }),
    );
    expect(
      result.findings.some(
        (f) =>
          f.field === "description" &&
          /music-platform URL/.test(f.message),
      ),
    ).toBe(true);
  });

  // ---------------------------------------------------------------------
  // Charter ↔ runtime alignment: voice / paragraphs / pricing / tags /
  // venue-boilerplate. Each block pairs a positive (rule trips) with a
  // negative (clean prose passes) so under-enforcement and over-enforcement
  // both fire as test failures.
  // ---------------------------------------------------------------------

  // Item 1 — extended BANNED_VOICE_REGEX (only `like never before` is new;
  // construction phrases like "the best" / "exciting" / "unique
  // opportunity" moved into BANNED_CONSTRUCTIONS_REGEX → see item 3).
  it("flags `like never before` in description as banned voice", () => {
    const result = auditEventDraftData(payloadWith({
      description: "Live in Amsterdam — like never before, with a full live band.",
    }));
    expect(
      result.findings.some(
        (f) => f.field === "description" && /Marketing phrase/.test(f.message) && /like never before/i.test(f.message),
      ),
    ).toBe(true);
  });

  // Item 2 — separator regex no longer requires surrounding spaces.
  it("flags inline middle-dot without surrounding spaces", () => {
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [
        "Tonight·a Damascus-via-diaspora set with two longtime collaborators on percussion. The pacing is built for sweat, not contemplation.",
        FULL_PAYLOAD.description_paragraphs[1]!,
      ],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "description_paragraphs[0]" && /separator character/i.test(f.message),
      ),
    ).toBe(true);
  });

  it("flags em-dash without surrounding spaces in lineup_text", () => {
    const result = auditEventDraftData(payloadWith({
      lineup_text: "Doors—21:30, Omar Souleyman with full live band, plus a local opener.",
    }));
    expect(
      result.findings.some(
        (f) => f.field === "lineup_text" && /separator character/i.test(f.message),
      ),
    ).toBe(true);
  });

  it("does not flag URL slashes or `and/or` as separators", () => {
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [
        "See the source page at https://example.com/page for more context. The set runs roughly seventy minutes.",
        "The night opens with a short interlude and/or a local opener confirmed closer to the date. Bring earplugs.",
      ],
    }));
    expect(
      result.findings.filter(
        (f) =>
          (f.field === "description_paragraphs[0]" || f.field === "description_paragraphs[1]") &&
          /separator character/i.test(f.message),
      ),
    ).toHaveLength(0);
  });

  // Item 3 — voice.hedging
  it("flags hedging language `appears` in a paragraph", () => {
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [
        "The headliner appears to be Souleyman according to the profile shared at the door.",
        FULL_PAYLOAD.description_paragraphs[1]!,
      ],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "description_paragraphs[0]" && f.rule_id === "voice.hedging",
      ),
    ).toBe(true);
  });

  it("flags `seems` in description as voice.hedging", () => {
    const result = auditEventDraftData(payloadWith({
      description: "The set seems likely to draw on the cassette catalogue from Hasakah, with a live band.",
    }));
    expect(
      result.findings.some(
        (f) => f.field === "description" && f.rule_id === "voice.hedging",
      ),
    ).toBe(true);
  });

  // Item 3 — voice.banned_construction
  it("flags `the best` in description as banned construction", () => {
    const result = auditEventDraftData(payloadWith({
      description: "The best dabke set the diaspora has heard this season — live in Amsterdam with a full live band.",
    }));
    expect(
      result.findings.some(
        (f) => f.field === "description" && f.rule_id === "voice.banned_construction",
      ),
    ).toBe(true);
  });

  it("flags `unique opportunity` in a paragraph as banned construction", () => {
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [
        "A unique opportunity to catch the keyboard-and-saz duo in a smaller room before the festival run kicks off.",
        FULL_PAYLOAD.description_paragraphs[1]!,
      ],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "description_paragraphs[0]" && f.rule_id === "voice.banned_construction",
      ),
    ).toBe(true);
  });

  it("flags `epic` in a paragraph as banned construction", () => {
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [
        "An epic set leaning into the keyboard-and-saz duo format that drove his early international releases.",
        FULL_PAYLOAD.description_paragraphs[1]!,
      ],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "description_paragraphs[0]" && f.rule_id === "voice.banned_construction",
      ),
    ).toBe(true);
  });

  // Item 3 — voice.rhetorical_question
  it("flags `?` in description as rhetorical question", () => {
    const result = auditEventDraftData(payloadWith({
      description: "Ready for something special? Souleyman returns to Amsterdam with a full live band tonight.",
    }));
    expect(
      result.findings.some(
        (f) => f.field === "description" && f.rule_id === "voice.rhetorical_question",
      ),
    ).toBe(true);
  });

  it("does not flag `?` inside a quoted song title", () => {
    const result = auditEventDraftData(payloadWith({
      description: 'Tonight: "What\'s Going On" played in full by the full live band, plus dabke-leaning encores.',
    }));
    expect(
      result.findings.some(
        (f) => f.field === "description" && f.rule_id === "voice.rhetorical_question",
      ),
    ).toBe(false);
  });

  it("does not flag `?` inside a URL query string", () => {
    // Codex review on PR #153 caught this false-positive: a shared
    // Spotify / ticket link with `?si=…` or `?event=…` would trip the
    // rhetorical-question gate before URL stripping was added.
    const result = auditEventDraftData(payloadWith({
      description:
        "Souleyman returns to Amsterdam — listen to the touring set at https://open.spotify.com/artist/0wbV?si=abc12345.",
      description_paragraphs: [
        "Tickets via https://example.com/event?id=42 cover the full live band. The pacing is built for sweat, not contemplation.",
        FULL_PAYLOAD.description_paragraphs[1]!,
      ],
    }));
    expect(
      result.findings.filter((f) => f.rule_id === "voice.rhetorical_question"),
    ).toHaveLength(0);
  });

  it("does not flag `?` inside a bare-domain URL (no protocol)", () => {
    // Codex follow-up review on PR #153: agents often paste plain
    // domains like `open.spotify.com/artist/...?si=...` without a
    // protocol prefix. URL_REGEX must catch the bare-domain form too.
    const result = auditEventDraftData(payloadWith({
      description:
        "Souleyman returns to Amsterdam — touring set at open.spotify.com/artist/0wbV?si=abc12345 with new material.",
      description_paragraphs: [
        "See example.com/event?id=42 for the full programme. The pacing is built for sweat, not contemplation.",
        FULL_PAYLOAD.description_paragraphs[1]!,
      ],
    }));
    expect(
      result.findings.filter((f) => f.rule_id === "voice.rhetorical_question"),
    ).toHaveLength(0);
  });

  // Item 5 — pricing in prose
  it("flags pricing tokens in description.intro", () => {
    const result = auditEventDraftData(payloadWith({
      description: "Souleyman returns to Amsterdam — €18 at the door, with a full live band and new programme.",
    }));
    expect(
      result.findings.some(
        (f) => f.field === "description" && f.rule_id === "description.contains_pricing",
      ),
    ).toBe(true);
  });

  it("flags pricing tokens in a body paragraph", () => {
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [
        "Tickets at €18 cover the full live band and new programme. The pacing is built for sweat, not contemplation.",
        FULL_PAYLOAD.description_paragraphs[1]!,
      ],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "description_paragraphs[0]" && f.rule_id === "paragraphs.contains_pricing",
      ),
    ).toBe(true);
  });

  // Item 6 — tags.shape
  it("flags uppercase tag as tags.shape", () => {
    const result = auditEventDraftData(payloadWith({
      tags: ["Techno", "dabke", "energetic"],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "tags[0]" && f.rule_id === "tags.shape",
      ),
    ).toBe(true);
  });

  it("flags `#`-prefixed tag as tags.shape", () => {
    const result = auditEventDraftData(payloadWith({
      tags: ["dabke", "#live", "energetic"],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "tags[1]" && f.rule_id === "tags.shape",
      ),
    ).toBe(true);
  });

  it("does not flag clean lowercase tags as tags.shape", () => {
    const result = auditEventDraftData(payloadWith({
      tags: ["dabke", "techno", "energetic"],
    }));
    expect(
      result.findings.filter((f) => f.rule_id === "tags.shape"),
    ).toHaveLength(0);
  });

  // Item 7 — venue boilerplate
  it("flags venue boilerplate in a body paragraph", () => {
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [
        "Members of the discount card programme save 20% on tickets. Sign in to unlock the early-access window for this run.",
        FULL_PAYLOAD.description_paragraphs[1]!,
      ],
    }));
    expect(
      result.findings.some(
        (f) => f.field === "description_paragraphs[0]" && f.rule_id === "paragraphs.venue_boilerplate",
      ),
    ).toBe(true);
  });

  it("flags venue boilerplate in lineup_text", () => {
    const result = auditEventDraftData(payloadWith({
      lineup_text: "Omar Souleyman with full live band; reservation terms apply for seated tickets.",
    }));
    expect(
      result.findings.some(
        (f) => f.field === "lineup_text" && f.rule_id === "lineup.venue_boilerplate",
      ),
    ).toBe(true);
  });

  it("does not flag legitimate prose as venue boilerplate", () => {
    const result = auditEventDraftData(payloadWith({
      description_paragraphs: [
        "The band signs records after the show. Bring earplugs and a willingness to move.",
        FULL_PAYLOAD.description_paragraphs[1]!,
      ],
    }));
    expect(
      result.findings.filter((f) => f.rule_id === "paragraphs.venue_boilerplate"),
    ).toHaveLength(0);
  });

  // Item 8 — entity description requirement. After 0.18.0 demoted
  // `entities.underlinked` to warn, a name-only entity emits an
  // advisory rather than blocking; the rule still fires (and still
  // points at the `entities` charter section).
  it("emits a warn-tier entities.underlinked advisory for a name-only entity (no description, no links)", () => {
    const result = auditEventDraftData(payloadWith({
      performers: ["Aizy"],
      entities: [
        {
          name: "Aizy",
          entity_type: "musician",
          event_role: "headliner",
          links: null,
        },
      ],
    }));
    expect(
      result.findings.some((f) => f.rule_id === "entities.underlinked"),
    ).toBe(false);
    expect(
      result.advisories.some(
        (f) =>
          f.rule_id === "entities.underlinked" &&
          /no links and no description/.test(f.message),
      ),
    ).toBe(true);
  });
});

describe("formatAuditFindings — overlap rendering", () => {
  // Item 2: token-overlap findings ship a `data.overlap_tokens` set so
  // workers don't have to guess which tokens overlapped. The formatter
  // filters obvious English stop-words (display-only — JSON keeps the
  // full set) and caps the rendered list at 10 with `+N more`.

  it("renders the overlap line with stop-words filtered and the ratio shown", () => {
    const f = finding(
      "paragraphs.duplicates_lineup",
      "description_paragraphs[0]",
      "Paragraph shares 60% of its tokens with `lineup_text`.",
      "Move logistics to lineup_text.",
      {
        overlap_tokens: ["the", "doors", "and", "start", "room", "club"],
        overlap_ratio: 0.6,
      },
    );
    const out = formatAuditFindings([f]);
    expect(out).toMatch(/overlap \(60%\): club, doors, room, start/);
    // Stop-words must not appear on the overlap line.
    expect(out).not.toMatch(/overlap \([^)]+\):.*\bthe\b/);
    expect(out).not.toMatch(/overlap \([^)]+\):.*\band\b/);
  });

  it("caps the rendered overlap list at 10 tokens with a `+N more` tail", () => {
    const tokens = [
      "alpha", "beta", "gamma", "delta", "epsilon",
      "zeta", "eta", "theta", "iota", "kappa",
      "lambda", "mu", "nu",
    ];
    const f = finding(
      "paragraphs.duplicates_lineup",
      "description_paragraphs[0]",
      "Paragraph shares 90% of its tokens with `lineup_text`.",
      "Move logistics to lineup_text.",
      { overlap_tokens: tokens, overlap_ratio: 0.9 },
    );
    const out = formatAuditFindings([f]);
    expect(out).toMatch(/\(\+3 more\)/);
    expect(out).not.toMatch(/\bnu\b/);
    expect(out).toMatch(/\balpha\b/);
  });

  it("omits the overlap line when no overlap_tokens are present", () => {
    const f = finding(
      "lineup.echoes_title",
      "lineup_text",
      "`lineup_text` echoes the title.",
      "Replace with a running order.",
    );
    const out = formatAuditFindings([f]);
    expect(out).not.toMatch(/^\s*overlap/m);
  });
});
