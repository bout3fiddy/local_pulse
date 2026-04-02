import { describe, expect, it } from "bun:test";

import { auditResearchPayload, formatAuditFindings } from "./research-audit";
import { generateResearchSkeleton } from "./research-schema";

describe("auditResearchPayload", () => {
  it("passes a complete payload", () => {
    const payload = {
      ...generateResearchSkeleton(),
      venue: {
        name: "Shelter Amsterdam",
        city: "Amsterdam",
        google_place_id: "ChIJ123abc",
        context: "Underground club beneath A'DAM Tower",
      },
      event: {
        ...generateResearchSkeleton().event,
        urls: [
          "https://ra.co/events/1234567",
          "https://www.dekmantel.com/events/shelter-nobu",
        ],
      },
    };
    const result = auditResearchPayload(payload);
    expect(result.pass).toBe(true);
    expect(result.findings).toHaveLength(0);
  });

  it("flags an empty payload with findings for every section", () => {
    const result = auditResearchPayload({});
    expect(result.pass).toBe(false);
    const fields = result.findings.map((f) => f.field);
    expect(fields).toContain("featured");
    expect(fields).toContain("organizer");
    expect(fields).toContain("venue");
    expect(fields).toContain("event");
  });

  it("short-circuits: missing section emits one finding, not per-field", () => {
    const result = auditResearchPayload({});
    const venueFindings = result.findings.filter((f) => f.field.startsWith("venue"));
    expect(venueFindings).toHaveLength(1);
    expect(venueFindings[0].field).toBe("venue");
  });

  // --- featured ---

  it("flags empty featured array", () => {
    const result = auditResearchPayload({ featured: [] });
    const f = result.findings.find((f) => f.field === "featured");
    expect(f).toBeDefined();
    expect(f!.action).toContain("featured[]");
  });

  it("flags featured person missing type, socials, and context", () => {
    const result = auditResearchPayload({
      featured: [{ name: "Sherin Kalam" }],
    });
    const fields = result.findings.map((f) => f.field);
    expect(fields).toContain("featured[0].type");
    expect(fields).toContain("featured[0].socials");
    expect(fields).toContain("featured[0].context");
  });

  it("does not flag featured person with complete data", () => {
    const result = auditResearchPayload({
      featured: [
        {
          name: "DJ Nobu",
          type: "DJ",
          socials: ["https://instagram.com/djnobu"],
          context: "Berlin-based Japanese DJ",
        },
      ],
    });
    const featuredFindings = result.findings.filter((f) => f.field.startsWith("featured"));
    expect(featuredFindings).toHaveLength(0);
  });

  it("templates person name into action text", () => {
    const result = auditResearchPayload({
      featured: [{ name: "Sherin Kalam" }],
    });
    const socials = result.findings.find((f) => f.field === "featured[0].socials");
    expect(socials!.action).toContain("Sherin Kalam");
  });

  // --- organizer ---

  it("flags missing organizer", () => {
    const result = auditResearchPayload({});
    expect(result.findings.find((f) => f.field === "organizer")).toBeDefined();
  });

  it("flags organizer without socials", () => {
    const result = auditResearchPayload({
      organizer: { name: "Wanakam" },
    });
    const f = result.findings.find((f) => f.field === "organizer.socials");
    expect(f).toBeDefined();
    expect(f!.action).toContain("Wanakam");
  });

  it("does not flag organizer with socials", () => {
    const result = auditResearchPayload({
      organizer: {
        name: "Wanakam",
        socials: ["https://instagram.com/wanakam"],
      },
    });
    const orgFindings = result.findings.filter((f) => f.field.startsWith("organizer"));
    expect(orgFindings).toHaveLength(0);
  });

  // --- venue ---

  it("flags venue without city", () => {
    const result = auditResearchPayload({
      venue: { name: "Shelter" },
    });
    expect(result.findings.find((f) => f.field === "venue.city")).toBeDefined();
  });

  it("flags venue without google_place_id", () => {
    const result = auditResearchPayload({
      venue: { name: "Shelter", city: "Amsterdam" },
    });
    const f = result.findings.find((f) => f.field === "venue.google_place_id");
    expect(f).toBeDefined();
    expect(f!.action).toContain("Shelter Amsterdam");
  });

  it("flags venue with empty-string google_place_id", () => {
    const result = auditResearchPayload({
      venue: { name: "Shelter", city: "Amsterdam", google_place_id: "" },
    });
    expect(result.findings.find((f) => f.field === "venue.google_place_id")).toBeDefined();
  });

  // --- event ---

  it("flags event with no title", () => {
    const result = auditResearchPayload({ event: {} });
    expect(result.findings.find((f) => f.field === "event.title")).toBeDefined();
  });

  it("flags event with no date", () => {
    const result = auditResearchPayload({ event: {} });
    expect(result.findings.find((f) => f.field === "event.date")).toBeDefined();
  });

  it("flags event with no type", () => {
    const result = auditResearchPayload({ event: {} });
    expect(result.findings.find((f) => f.field === "event.type")).toBeDefined();
  });

  it("flags event with no urls", () => {
    const result = auditResearchPayload({ event: {} });
    expect(result.findings.find((f) => f.field === "event.urls")).toBeDefined();
  });

  it("flags event with only 1 url", () => {
    const result = auditResearchPayload({
      event: { urls: ["https://example.com"] },
    });
    const f = result.findings.find((f) => f.field === "event.urls");
    expect(f).toBeDefined();
    expect(f!.message).toContain("Only 1");
  });

  it("does not flag event with 2+ urls", () => {
    const result = auditResearchPayload({
      event: { urls: ["https://example.com", "https://ra.co/events/123"] },
    });
    expect(result.findings.find((f) => f.field === "event.urls")).toBeUndefined();
  });

  it("flags missing ticket_url when price is not free", () => {
    const result = auditResearchPayload({
      event: { price: "€15" },
    });
    expect(result.findings.find((f) => f.field === "event.ticket_url")).toBeDefined();
  });

  it("does not flag missing ticket_url when price is Free", () => {
    const result = auditResearchPayload({
      event: { price: "Free" },
    });
    expect(result.findings.find((f) => f.field === "event.ticket_url")).toBeUndefined();
  });

  it("does not flag missing ticket_url when price is free (case-insensitive)", () => {
    const result = auditResearchPayload({
      event: { price: "free" },
    });
    expect(result.findings.find((f) => f.field === "event.ticket_url")).toBeUndefined();
  });

  it("flags missing ticket_url when no price is set", () => {
    const result = auditResearchPayload({
      event: {},
    });
    expect(result.findings.find((f) => f.field === "event.ticket_url")).toBeDefined();
  });
});

describe("formatAuditFindings", () => {
  it("formats findings as human-readable text", () => {
    const output = formatAuditFindings([
      {
        field: "featured",
        message: "No featured people provided.",
        action: "Add entries to featured[].",
        severity: "error",
      },
      {
        field: "venue.google_place_id",
        message: "No google_place_id for venue 'Shelter'.",
        action: "Search Google Maps.",
        severity: "error",
      },
    ]);
    expect(output).toContain("2 issues found");
    expect(output).toContain("featured");
    expect(output).toContain("No featured people provided.");
    expect(output).toContain("-> Add entries to featured[].");
    expect(output).toContain("venue.google_place_id");
    expect(output).toContain("Fix these issues and retry.");
  });

  it("uses singular 'issue' for 1 finding", () => {
    const output = formatAuditFindings([
      {
        field: "event.title",
        message: "No event title.",
        action: "Set event.title.",
        severity: "error",
      },
    ]);
    expect(output).toContain("1 issue found");
  });
});
