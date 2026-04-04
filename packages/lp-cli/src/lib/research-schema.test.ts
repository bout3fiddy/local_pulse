import { describe, expect, it } from "bun:test";

import {
  generateResearchSkeleton,
  mapResearchToUploadFields,
  stitchResearchContext,
  validateResearchPayload,
} from "./research-schema";

describe("validateResearchPayload", () => {
  it("accepts a full payload with all fields", () => {
    const payload = validateResearchPayload({
      featured: [
        {
          name: "DJ Nobu",
          type: "DJ",
          genre: "techno",
          socials: ["https://instagram.com/djnobu"],
          context: "Berlin-based Japanese DJ",
        },
        { name: "Objekt", genre: "electro" },
      ],
      organizer: {
        name: "Dekmantel",
        socials: ["https://instagram.com/dekmantel"],
        context: "Amsterdam collective, running events since 2007",
      },
      venue: {
        name: "Shelter",
        city: "Amsterdam",
        google_place_id: "ChIJ123",
        context: "Underground club, 350 capacity",
      },
      event: {
        title: "Reaktor Night",
        date: "2026-03-14T22:00",
        type: "club night",
        price: "€15-25",
        urls: ["https://ra.co/events/123"],
        ticket_url: "https://tickets.example.com",
        context: "Part of ADE week",
      },
      context: "Two rooms",
    });
    expect(payload.featured).toHaveLength(2);
    expect(payload.featured![0].type).toBe("DJ");
    expect(payload.venue?.context).toBe("Underground club, 350 capacity");
    expect(payload.event?.type).toBe("club night");
  });

  it("accepts an empty object", () => {
    expect(validateResearchPayload({})).toEqual({});
  });

  it("accepts a payload with only featured", () => {
    const payload = validateResearchPayload({
      featured: [{ name: "Objekt" }],
    });
    expect(payload.featured).toHaveLength(1);
  });

  it("rejects a payload where featured is not an array", () => {
    expect(() => validateResearchPayload({ featured: "DJ Nobu" })).toThrow("Invalid research payload");
  });

  it("rejects a performer missing name", () => {
    expect(() => validateResearchPayload({ featured: [{ genre: "techno" }] })).toThrow("Invalid research payload");
  });

  it("migrates legacy 'performers' key to 'featured'", () => {
    const payload = validateResearchPayload({
      performers: [{ name: "DJ Nobu", type: "DJ" }],
    });
    expect(payload.featured).toHaveLength(1);
    expect(payload.featured![0].name).toBe("DJ Nobu");
  });
});

describe("stitchResearchContext", () => {
  it("produces formatted output preserving entity context", () => {
    const result = stitchResearchContext({
      featured: [
        {
          name: "DJ Nobu",
          type: "DJ",
          genre: "techno",
          socials: ["https://instagram.com/djnobu"],
          context: "Berlin-based, known for long hypnotic sets",
        },
        { name: "Objekt" },
      ],
      organizer: {
        name: "Dekmantel",
        socials: ["https://instagram.com/dekmantel"],
        context: "Amsterdam collective since 2007",
      },
      venue: {
        name: "Shelter",
        city: "Amsterdam",
        context: "Underground club, 350 capacity, one room",
      },
      event: {
        type: "club night",
        price: "€15-25",
        context: "Part of ADE week. Doors at 22:00.",
      },
      context: "Cash only at door",
    });

    expect(result).toContain("## Featured");
    expect(result).toContain("- DJ Nobu (DJ, techno)");
    expect(result).toContain("Berlin-based, known for long hypnotic sets");
    expect(result).toContain("Profiles: https://instagram.com/djnobu");
    expect(result).toContain("- Objekt");
    expect(result).toContain("## Organizer");
    expect(result).toContain("Amsterdam collective since 2007");
    expect(result).toContain("## Venue");
    expect(result).toContain("Underground club, 350 capacity, one room");
    expect(result).toContain("## Event");
    expect(result).toContain("Type: club night");
    expect(result).toContain("Price: €15-25");
    expect(result).toContain("Part of ADE week. Doors at 22:00.");
    expect(result).toContain("## Additional context");
    expect(result).toContain("Cash only at door");
  });

  it("returns empty string for empty payload", () => {
    expect(stitchResearchContext({})).toBe("");
  });

  it("omits sections without data", () => {
    const result = stitchResearchContext({
      featured: [{ name: "Objekt" }],
    });
    expect(result).toContain("## Featured");
    expect(result).not.toContain("## Organizer");
    expect(result).not.toContain("## Venue");
    expect(result).not.toContain("## Event");
  });
});

describe("mapResearchToUploadFields", () => {
  it("extracts direct fields", () => {
    const mapped = mapResearchToUploadFields({
      venue: { name: "Shelter", city: "Amsterdam", google_place_id: "ChIJ123" },
      event: {
        title: "Reaktor Night",
        date: "2026-03-14T22:00",
        urls: ["https://ra.co/events/123"],
        ticket_url: "https://tickets.example.com",
      },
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

  it("includes all entity sections with example data", () => {
    const skeleton = generateResearchSkeleton();
    expect(skeleton.featured![0].name).toBeTruthy();
    expect(skeleton.featured![0].type).toBeTruthy();
    expect(skeleton.featured![0].context).toBeTruthy();
    expect(skeleton.organizer!.context).toBeTruthy();
    expect(skeleton.venue!.context).toBeTruthy();
    expect(skeleton.event!.type).toBeTruthy();
    expect(skeleton.event!.context).toBeTruthy();
  });
});
