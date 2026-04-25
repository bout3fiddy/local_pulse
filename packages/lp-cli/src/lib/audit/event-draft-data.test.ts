import { describe, expect, it } from "bun:test";

import { validateEventDraftData } from "@localpulse/api-contracts";

const MINIMAL_VALID = {
  title: "Omar Souleyman",
  venue_name: "Melkweg",
  event_datetime_ranges: [{ start: "2027-05-21T20:00:00+02:00" }],
};

describe("validateEventDraftData — valid payloads", () => {
  it("accepts a minimal valid payload", () => {
    const result = validateEventDraftData(MINIMAL_VALID);
    expect(result.ok).toBe(true);
    expect(result.findings).toEqual([]);
    expect(result.data?.title).toBe("Omar Souleyman");
  });

  // Music strictness is opt-in (asserted on the draft, not the
  // invocation): omitting `is_music_event` parses to `false` and
  // skips the music-specific audit gates.
  it("defaults is_music_event to false when omitted", () => {
    const result = validateEventDraftData(MINIMAL_VALID);
    expect(result.ok).toBe(true);
    if (result.ok) {
      expect(result.data.is_music_event).toBe(false);
    }
  });

  it("accepts a full payload with every known field", () => {
    const full = {
      ...MINIMAL_VALID,
      venue_city: "Amsterdam",
      event_type: "concert",
      tags: ["dabke", "techno"],
      description: "The dabketechno phenomenon returns.",
      description_paragraphs: ["First para.", "Second para."],
      performers: ["Omar Souleyman"],
      lineup_text: "Featuring Omar Souleyman.",
      pricing: { free: false, amount: 18, currency: "EUR" },
      embed_urls: [
        // WP-07: the CLI validator now delegates to `EmbedUrlSchema`,
        // which shape-checks the URL (22-char Spotify ID). The old
        // hand-written validator only checked non-empty + platform enum,
        // so `/artist/x` slipped through locally but failed server-side.
        { url: "https://open.spotify.com/artist/4tZwfgrHOc3mvqYlEYSvVi", platform: "spotify" },
      ],
      ticketing_url: "https://example.com/tickets",
      entities: [
        {
          name: "Omar Souleyman",
          entity_type: "artist",
          event_role: "headliner",
        },
      ],
      is_cancelled: false,
      is_sold_out: false,
      is_postponed: false,
    };
    const result = validateEventDraftData(full);
    expect(result.ok).toBe(true);
    expect(result.findings).toEqual([]);
  });
});

describe("validateEventDraftData — unknown root fields", () => {
  it("flags a single unknown top-level field", () => {
    const payload = { ...MINIMAL_VALID, prices: 25 };
    const result = validateEventDraftData(payload);
    expect(result.ok).toBe(false);
    expect(result.findings).toHaveLength(1);
    expect(result.findings[0].field).toBe("prices");
    expect(result.findings[0].message).toContain("Unknown field 'prices'");
    expect(result.findings[0].message).toContain("Accepted fields:");
  });

  it("flags multiple unknown top-level fields — one finding each", () => {
    const payload = {
      ...MINIMAL_VALID,
      prices: 25,
      venue_url: "https://example.com",
      foobar: true,
    };
    const result = validateEventDraftData(payload);
    expect(result.ok).toBe(false);
    const fields = result.findings.map((f) => f.field);
    expect(fields).toContain("prices");
    expect(fields).toContain("venue_url");
    expect(fields).toContain("foobar");
  });

  it("does NOT suggest a corrected field name (structural check only)", () => {
    // Guardrail: no "did you mean" hints, no semantic vocabulary mapping.
    const payload = { ...MINIMAL_VALID, prices: 25 };
    const result = validateEventDraftData(payload);
    expect(result.findings[0].message).not.toContain("Did you mean");
    expect(result.findings[0].message).not.toContain("did you mean");
  });

  it("lists the accepted fields in the error message", () => {
    const payload = { ...MINIMAL_VALID, foobar: 1 };
    const result = validateEventDraftData(payload);
    const msg = result.findings[0].message;
    expect(msg).toContain("title");
    expect(msg).toContain("venue_name");
    expect(msg).toContain("event_datetime_ranges");
    expect(msg).toContain("entities");
    expect(msg).toContain("pricing");
  });

  it("reports unknown fields alongside other validation errors", () => {
    const payload = { foobar: 1 }; // missing title, venue_name, ranges
    const result = validateEventDraftData(payload);
    expect(result.ok).toBe(false);
    const fields = result.findings.map((f) => f.field);
    expect(fields).toContain("foobar");
    expect(fields).toContain("title");
    expect(fields).toContain("venue_name");
    expect(fields).toContain("event_datetime_ranges");
  });
});

describe("validateEventDraftData — unknown entity fields", () => {
  it("flags unknown entity field with accepted-fields list", () => {
    const payload = {
      ...MINIMAL_VALID,
      entities: [
        { name: "X", entity_type: "artist", role: "headliner" },
      ],
    };
    const result = validateEventDraftData(payload);
    expect(result.ok).toBe(false);
    const roleFinding = result.findings.find((f) => f.field === "entities[0].role");
    expect(roleFinding).toBeDefined();
    expect(roleFinding?.message).toContain("unknown entity field 'role'");
    expect(roleFinding?.message).toContain("Accepted fields:");
  });

  it("does NOT suggest 'event_role' for a 'role' typo (structural check only)", () => {
    // Guardrail: no hardcoded vocabulary hints for entity fields either.
    const payload = {
      ...MINIMAL_VALID,
      entities: [{ name: "X", entity_type: "artist", role: "headliner" }],
    };
    const result = validateEventDraftData(payload);
    const roleFinding = result.findings.find((f) => f.field === "entities[0].role");
    expect(roleFinding?.message).not.toContain("Did you mean");
    expect(roleFinding?.message).not.toContain("did you mean");
  });
});

describe("validateEventDraftData — non-object input", () => {
  it("rejects a non-object root", () => {
    const result = validateEventDraftData("not an object");
    expect(result.ok).toBe(false);
    expect(result.findings[0].field).toBe("(root)");
  });

  it("rejects null", () => {
    const result = validateEventDraftData(null);
    expect(result.ok).toBe(false);
  });

  it("rejects an array", () => {
    const result = validateEventDraftData([]);
    expect(result.ok).toBe(false);
  });

  it("rejects non-boolean is_music_event (regression)", () => {
    // Same boolean-type guard the CLI applies to is_cancelled /
    // is_sold_out / is_postponed. Added because skipping the check
    // let strings/numbers slip through local validation only to fail
    // later in the backend Zod pass.
    const withString = validateEventDraftData({ ...MINIMAL_VALID, is_music_event: "true" });
    expect(withString.ok).toBe(false);
    if (!withString.ok) {
      expect(withString.findings.some((f) => f.field === "is_music_event")).toBe(true);
    }

    const withNumber = validateEventDraftData({ ...MINIMAL_VALID, is_music_event: 1 });
    expect(withNumber.ok).toBe(false);

    // Real booleans continue to validate.
    const withTrue = validateEventDraftData({ ...MINIMAL_VALID, is_music_event: true });
    expect(withTrue.ok).toBe(true);
    const withFalse = validateEventDraftData({ ...MINIMAL_VALID, is_music_event: false });
    expect(withFalse.ok).toBe(true);
  });
});
