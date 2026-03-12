import { describe, expect, it } from "bun:test";

import {
  generateResearchSkeleton,
  mapResearchToUploadFields,
  stitchResearchContext,
  validateResearchPayload,
} from "./research-schema";

describe("validateResearchPayload", () => {
  it("accepts a full payload", () => {
    const payload = validateResearchPayload({
      performers: [
        { name: "DJ Nobu", genre: "techno", socials: ["https://instagram.com/djnobu"] },
        { name: "Objekt", genre: "electro" },
      ],
      organizer: { name: "Boiler Room", socials: ["https://instagram.com/boilerroom"] },
      venue: { name: "Shelter", city: "Amsterdam", google_place_id: "ChIJ123" },
      event: { title: "Reaktor Night", date: "2026-03-14T22:00", price: "€15-25", urls: ["https://ra.co/events/123"], ticket_url: "https://tickets.example.com" },
      context: "Two rooms",
    });
    expect(payload.performers).toHaveLength(2);
    expect(payload.organizer?.name).toBe("Boiler Room");
  });

  it("accepts an empty object", () => {
    expect(validateResearchPayload({})).toEqual({});
  });

  it("accepts a payload with only performers", () => {
    const payload = validateResearchPayload({
      performers: [{ name: "Objekt" }],
    });
    expect(payload.performers).toHaveLength(1);
  });

  it("rejects a payload where performers is not an array", () => {
    expect(() => validateResearchPayload({ performers: "DJ Nobu" })).toThrow("Invalid research payload");
  });

  it("rejects a performer missing name", () => {
    expect(() => validateResearchPayload({ performers: [{ genre: "techno" }] })).toThrow("Invalid research payload");
  });
});

describe("stitchResearchContext", () => {
  it("produces formatted output for a full payload", () => {
    const result = stitchResearchContext({
      performers: [
        { name: "DJ Nobu", genre: "techno", socials: ["https://instagram.com/djnobu"] },
        { name: "Objekt" },
      ],
      organizer: { name: "Boiler Room", socials: ["https://instagram.com/boilerroom"] },
      event: { price: "€15-25" },
      context: "Two rooms, main opens at 22:00",
    });

    expect(result).toContain("## Performers");
    expect(result).toContain("- DJ Nobu [genre: techno] [socials: https://instagram.com/djnobu]");
    expect(result).toContain("- Objekt");
    expect(result).toContain("## Organizer");
    expect(result).toContain("- Boiler Room [socials: https://instagram.com/boilerroom]");
    expect(result).toContain("## Price\n€15-25");
    expect(result).toContain("## Context\nTwo rooms, main opens at 22:00");
  });

  it("returns empty string for empty payload", () => {
    expect(stitchResearchContext({})).toBe("");
  });

  it("omits sections without data", () => {
    const result = stitchResearchContext({
      performers: [{ name: "Objekt" }],
    });
    expect(result).toContain("## Performers");
    expect(result).not.toContain("## Organizer");
    expect(result).not.toContain("## Price");
    expect(result).not.toContain("## Context");
  });
});

describe("mapResearchToUploadFields", () => {
  it("extracts direct fields", () => {
    const mapped = mapResearchToUploadFields({
      venue: { name: "Shelter", city: "Amsterdam", google_place_id: "ChIJ123" },
      event: { title: "Reaktor Night", date: "2026-03-14T22:00", urls: ["https://ra.co/events/123"], ticket_url: "https://tickets.example.com" },
    });
    expect(mapped).toEqual({
      title: "Reaktor Night",
      datetime: "2026-03-14T22:00",
      city: "Amsterdam",
      venue: "Shelter",
      venuePlaceId: "ChIJ123",
      urls: ["https://ra.co/events/123"],
      ticketUrl: "https://tickets.example.com",
    });
  });

  it("returns undefineds for empty payload", () => {
    const mapped = mapResearchToUploadFields({});
    expect(mapped.title).toBeUndefined();
    expect(mapped.city).toBeUndefined();
    expect(mapped.urls).toBeUndefined();
  });
});

describe("generateResearchSkeleton", () => {
  it("produces a payload that passes validation", () => {
    const skeleton = generateResearchSkeleton();
    expect(() => validateResearchPayload(skeleton)).not.toThrow();
  });

  it("includes all entity sections", () => {
    const skeleton = generateResearchSkeleton();
    expect(skeleton.performers).toBeDefined();
    expect(skeleton.organizer).toBeDefined();
    expect(skeleton.venue).toBeDefined();
    expect(skeleton.event).toBeDefined();
    expect(skeleton.context).toBeDefined();
  });
});
