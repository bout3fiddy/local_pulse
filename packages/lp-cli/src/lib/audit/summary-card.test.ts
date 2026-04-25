import { describe, expect, it } from "bun:test";
import { buildSummaryCard, formatSummaryCard } from "./summary-card";
import type { EventDraftData } from "@localpulse/api-contracts";

function baseDraft(overrides: Partial<EventDraftData> = {}): EventDraftData {
  return {
    title: "Test Event",
    venue_name: "Test Venue",
    venue_city: "Amsterdam",
    event_type: "concert",
    tags: ["rock"],
    description: "A concise hook describing the event.",
    description_paragraphs: [],
    performers: [],
    lineup_text: null,
    ticketing_url: null,
    embed_urls: [],
    entities: [],
    is_cancelled: false,
    is_sold_out: false,
    is_postponed: false,
    event_datetime_ranges: [
      { start: "2026-05-21T20:00:00Z", stop: "2026-05-21T23:00:00Z" },
    ],
    ...overrides,
  } as EventDraftData;
}

describe("formatSummaryCard — entity line", () => {
  it("omits the '(N/N have links)' suffix when entity count is 0", () => {
    // Regression: bugbot flagged "Entities:   0 (0/0 have links)" as reading
    // oddly. The parenthetical ratio is only meaningful when there are
    // entities to describe.
    const card = buildSummaryCard(baseDraft({ entities: [] }), []);
    const rendered = formatSummaryCard(card);
    expect(rendered).toContain("Entities:   0\n");
    expect(rendered).not.toContain("0/0 have links");
  });

  it("keeps the '(with/total have links)' suffix when entities exist", () => {
    const card = buildSummaryCard(
      baseDraft({
        entities: [
          { name: "Headliner", entity_type: "performer", event_role: "headliner", links: [{ type: "instagram", url: "https://example.com" }] },
          { name: "Support", entity_type: "performer", event_role: "support" },
        ],
      }),
      [],
    );
    const rendered = formatSummaryCard(card);
    expect(rendered).toContain("Entities:   2 (1/2 have links)");
  });
});
