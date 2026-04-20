import { describe, expect, it } from "bun:test";

import {
  normalizeEntities,
  normalizeEntity,
  normalizeEventDraftData,
  emptyEventDraftData,
  type EntityDraft,
} from "../src/drafts/event-draft-data";

describe("normalizeEntity", () => {
  it("trims name, entity_type, event_role, description", () => {
    const out = normalizeEntity({
      name: "  Iguana Death Cult  ",
      entity_type: "  performer  ",
      event_role: "  headliner  ",
      description: "  Rotterdam five-piece  ",
      links: [{ type: "spotify", url: "https://open.spotify.com/artist/x" }],
    });
    expect(out.name).toBe("Iguana Death Cult");
    expect(out.entity_type).toBe("performer");
    expect(out.event_role).toBe("headliner");
    expect(out.description).toBe("Rotterdam five-piece");
  });

  it("null-coerces empty event_role and description", () => {
    const out = normalizeEntity({
      name: "Iguana Death Cult",
      entity_type: "performer",
      event_role: "   ",
      description: "",
    });
    expect(out.event_role).toBeNull();
    expect(out.description).toBeNull();
  });

  it("null-coerces undefined event_role and description", () => {
    const out = normalizeEntity({
      name: "Iguana Death Cult",
      entity_type: "performer",
    });
    expect(out.event_role).toBeNull();
    expect(out.description).toBeNull();
  });

  it("trims link fields and drops entries where either side is empty", () => {
    const out = normalizeEntity({
      name: "Iguana Death Cult",
      entity_type: "performer",
      links: [
        { type: "  spotify  ", url: "  https://open.spotify.com/artist/x  " },
        { type: "", url: "" },
        { type: "instagram", url: "" },
        { type: "", url: "https://example.com" },
      ],
    });
    expect(out.links).toEqual([
      { type: "spotify", url: "https://open.spotify.com/artist/x" },
    ]);
  });

  it("nulls an empty links array", () => {
    const out = normalizeEntity({
      name: "Iguana Death Cult",
      entity_type: "performer",
      links: [],
    });
    expect(out.links).toBeNull();
  });

  it("nulls a missing links field", () => {
    const out = normalizeEntity({
      name: "Iguana Death Cult",
      entity_type: "performer",
    });
    expect(out.links).toBeNull();
  });

  it("is a no-op on an already-normalized entity", () => {
    const clean: EntityDraft = {
      name: "Iguana Death Cult",
      entity_type: "performer",
      event_role: "headliner",
      description: "Rotterdam five-piece",
      links: [{ type: "spotify", url: "https://open.spotify.com/artist/x" }],
    };
    expect(normalizeEntity(clean)).toEqual(clean);
  });
});

describe("normalizeEntities", () => {
  it("maps normalizeEntity across the array", () => {
    const out = normalizeEntities([
      { name: "  A  ", entity_type: "performer" },
      { name: "B", entity_type: "  venue  ", description: "  hall  " },
    ]);
    expect(out).toEqual([
      {
        name: "A",
        entity_type: "performer",
        event_role: null,
        description: null,
        links: null,
      },
      {
        name: "B",
        entity_type: "venue",
        event_role: null,
        description: "hall",
        links: null,
      },
    ]);
  });

  it("returns an empty array on an empty input", () => {
    expect(normalizeEntities([])).toEqual([]);
  });
});

describe("normalizeEventDraftData (entities integration)", () => {
  it("normalizes entities on the full draft", () => {
    const out = normalizeEventDraftData({
      ...emptyEventDraftData(),
      title: "Show",
      venue_name: "Venue",
      entities: [
        {
          name: "  Iguana Death Cult  ",
          entity_type: "performer",
          event_role: "",
          description: "",
          links: [
            { type: "spotify", url: "https://open.spotify.com/artist/x" },
            { type: "", url: "" },
          ],
        },
      ],
    });
    expect(out.entities).toEqual([
      {
        name: "Iguana Death Cult",
        entity_type: "performer",
        event_role: null,
        description: null,
        links: [
          { type: "spotify", url: "https://open.spotify.com/artist/x" },
        ],
      },
    ]);
  });
});
