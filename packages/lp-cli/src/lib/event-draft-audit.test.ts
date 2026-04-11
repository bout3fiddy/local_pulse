import { describe, expect, it } from "bun:test";

import { auditEventDraftData } from "./event-draft-audit";
import type { EventDraftData } from "./event-draft-data";

const FULL_PAYLOAD: EventDraftData = {
  title: "Omar Souleyman",
  venue_name: "Melkweg",
  venue_city: "Amsterdam",
  event_type: "concert",
  tags: ["dabke", "techno", "energetic"],
  description: "The dabketechno phenomenon returns.",
  description_paragraphs: ["Body para one.", "Body para two."],
  performers: ["Omar Souleyman"],
  lineup_text: "Featuring Omar Souleyman.",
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
      links: [{ type: "instagram", url: "https://instagram.com/omarsouleyman" }],
    },
  ],
  is_cancelled: false,
  is_sold_out: false,
  is_postponed: false,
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

  it("passes when description is present but paragraphs are empty", () => {
    const result = auditEventDraftData(payloadWith({
      description: "A short description.",
      description_paragraphs: [],
    }));
    expect(result.findings.some((f) => f.field === "description")).toBe(false);
  });

  it("passes when description_paragraphs are present but description is null", () => {
    const result = auditEventDraftData(payloadWith({
      description: null,
      description_paragraphs: ["Some content."],
    }));
    expect(result.findings.some((f) => f.field === "description")).toBe(false);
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
  it("warns when entity has no description", () => {
    const result = auditEventDraftData(payloadWith({
      entities: [{ name: "DJ Test", entity_type: "artist" }],
    }));
    expect(result.findings.some((f) => f.field === "entities[0].description")).toBe(true);
  });

  it("warns when entity has no event_role", () => {
    const result = auditEventDraftData(payloadWith({
      entities: [{ name: "DJ Test", entity_type: "artist" }],
    }));
    expect(result.findings.some((f) => f.field === "entities[0].event_role")).toBe(true);
  });

  it("warns when entity has no links", () => {
    const result = auditEventDraftData(payloadWith({
      entities: [{ name: "DJ Test", entity_type: "artist" }],
    }));
    expect(result.findings.some((f) => f.field === "entities[0].links")).toBe(true);
  });

  it("does not warn when entity has at least one link", () => {
    const result = auditEventDraftData(payloadWith({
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
});
