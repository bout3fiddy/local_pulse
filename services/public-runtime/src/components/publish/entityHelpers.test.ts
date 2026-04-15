import { describe, expect, it } from "vitest";
import type { EventEntityDraft } from "@/pages/publish/eventDraftTypes";
import {
  SOCIAL_LINK_ORDER,
  buildEntityDraft,
  entityLinkLabel,
  getEntityLinks,
} from "./entityHelpers";

function entityWithLinks(
  links: Array<{ type: string; url: string }> | null,
): EventEntityDraft {
  return {
    name: "DJ Test",
    entity_type: "artist",
    description: null,
    event_role: null,
    links,
  };
}

describe("getEntityLinks", () => {
  it("returns an empty array when links is null", () => {
    expect(getEntityLinks(entityWithLinks(null))).toEqual([]);
  });

  it("returns an empty array when links is an empty array", () => {
    expect(getEntityLinks(entityWithLinks([]))).toEqual([]);
  });

  it("preserves URL, type, and known-platform label for a single instagram link", () => {
    const result = getEntityLinks(
      entityWithLinks([
        { type: "instagram", url: "https://instagram.com/dj_test" },
      ]),
    );
    expect(result).toHaveLength(1);
    expect(result[0]).toMatchObject({
      type: "instagram",
      url: "https://instagram.com/dj_test",
      label: "Instagram",
      known: true,
    });
  });

  it("orders known link types by SOCIAL_LINK_ORDER regardless of input order", () => {
    const input = [
      { type: "facebook", url: "https://fb.com/x" },
      { type: "instagram", url: "https://ig.com/x" },
      { type: "spotify", url: "https://spotify.com/x" },
    ];
    const result = getEntityLinks(entityWithLinks(input));
    const types = result.map((r) => r.type);
    expect(types).toEqual(["instagram", "spotify", "facebook"]);
    const igIdx = SOCIAL_LINK_ORDER.indexOf("instagram");
    const spIdx = SOCIAL_LINK_ORDER.indexOf("spotify");
    const fbIdx = SOCIAL_LINK_ORDER.indexOf("facebook");
    expect(igIdx).toBeLessThan(spIdx);
    expect(spIdx).toBeLessThan(fbIdx);
  });

  it("appends unknown types after all known types", () => {
    const result = getEntityLinks(
      entityWithLinks([
        { type: "press_kit", url: "https://example.com/press.pdf" },
        { type: "instagram", url: "https://instagram.com/dj_test" },
      ]),
    );
    const types = result.map((r) => r.type);
    expect(types[0]).toBe("instagram");
    expect(types[1]).toBe("press_kit");
  });

  it("marks unknown types as not known and humanizes their label", () => {
    const result = getEntityLinks(
      entityWithLinks([
        { type: "press_kit", url: "https://example.com/press.pdf" },
      ]),
    );
    expect(result).toHaveLength(1);
    expect(result[0].known).toBe(false);
    expect(result[0].label).toBe("Press Kit");
  });

  it("filters out entries whose URL is blocked by safeUrl (e.g. javascript:)", () => {
    const result = getEntityLinks(
      entityWithLinks([
        { type: "instagram", url: "javascript:alert(1)" },
        { type: "website", url: "https://example.com" },
      ]),
    );
    expect(result).toHaveLength(1);
    expect(result[0].type).toBe("website");
  });

  it("filters out entries with empty or whitespace-only type", () => {
    const result = getEntityLinks(
      entityWithLinks([
        { type: "", url: "https://example.com" },
        { type: "   ", url: "https://example.com" },
        { type: "instagram", url: "https://instagram.com/x" },
      ]),
    );
    expect(result).toHaveLength(1);
    expect(result[0].type).toBe("instagram");
  });
});

describe("buildEntityDraft", () => {
  it("persists event_role verbatim — no lowercasing, underscoring, or slugification", () => {
    // AGENTS.md: entity_type / event_role are strictly free-form. Normalizing
    // them (e.g. "Guest DJ" -> "guest_dj") makes the round-trip lossy.
    const draft = buildEntityDraft({
      name: "DJ Test",
      entityType: "artist",
      eventRole: "Guest DJ",
      description: "",
      links: [],
    });
    expect(draft.event_role).toBe("Guest DJ");
  });

  it("preserves mixed-case entity_type verbatim (only trims)", () => {
    const draft = buildEntityDraft({
      name: "DJ Test",
      entityType: "  Headliner  ",
      eventRole: "",
      description: "",
      links: [],
    });
    expect(draft.entity_type).toBe("Headliner");
  });

  it("returns null event_role when empty/whitespace only", () => {
    const draft = buildEntityDraft({
      name: "DJ Test",
      entityType: "artist",
      eventRole: "   ",
      description: "",
      links: [],
    });
    expect(draft.event_role).toBeNull();
  });
});

describe("entityLinkLabel", () => {
  it("returns platform label for known types", () => {
    expect(entityLinkLabel("instagram")).toBe("Instagram");
    expect(entityLinkLabel("spotify")).toBe("Spotify");
  });

  it("humanizes unknown types with underscores", () => {
    expect(entityLinkLabel("press_kit")).toBe("Press Kit");
  });

  it("returns 'Link' for empty string", () => {
    expect(entityLinkLabel("")).toBe("Link");
  });
});
