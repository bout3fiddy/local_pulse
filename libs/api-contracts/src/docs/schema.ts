import type { EditableField, SchemaSection } from "./types";

export const SCHEMA_SECTIONS: SchemaSection[] = [
  {
    name: "Core (required)",
    fields: [
      "title — event name (1-200 chars)",
      "venue_name — venue name (1-200 chars)",
      "event_datetime_ranges[] — at least one {start, stop?} with ISO 8601 datetimes",
    ],
  },
  {
    name: "Discovery",
    fields: [
      "venue_city — city where the venue is located",
      "event_type — concert, club night, festival, exhibition, market, etc.",
      "tags[] — free-text tags for discoverability (e.g., techno, jazz, food)",
    ],
  },
  {
    name: "Content",
    fields: [
      "description — short event summary (max 1000 chars)",
      "description_paragraphs[] — detailed body text (up to 10 paragraphs)",
      "performers[] — artist/performer names",
      "lineup_text — formatted lineup text",
    ],
  },
  {
    name: "Pricing & tickets",
    fields: [
      "pricing — {free: boolean, amount?: number, currency?: string}",
      "ticketing_url — direct link to buy tickets",
    ],
  },
  {
    name: "Entities",
    fields: [
      "entities[] — structured artist/person data with name, entity_type, description, event_role, links[] ({type, url})",
    ],
  },
  {
    name: "Embeds & status",
    fields: [
      'embed_urls[] — up to 3 embeds with {url, platform} where platform is "spotify", "soundcloud", or "youtube"',
      "is_cancelled, is_sold_out, is_postponed — boolean status flags",
    ],
  },
];

export const EDITABLE_EVENT_FIELDS: EditableField[] = [
  { field: "title", type: "string", constraint: "1-500 chars" },
  { field: "description", type: "string", constraint: "max 5000 chars" },
  { field: "event_datetime", type: "ISO 8601", constraint: "with timezone" },
  { field: "event_datetimes", type: "string[]", constraint: "start + optional end" },
  { field: "location", type: "string", constraint: "max 500 chars" },
  { field: "ticketing_url", type: "string", constraint: "max 2000 chars" },
  { field: "pricing", type: "object", constraint: "{type, min, max, currency, details}" },
  { field: "is_cancelled", type: "boolean", constraint: "" },
  { field: "is_sold_out", type: "boolean", constraint: "" },
  { field: "is_postponed", type: "boolean", constraint: "" },
  { field: "tags", type: "string[]", constraint: "" },
  { field: "event_type", type: "string", constraint: "max 100 chars" },
  { field: "venue_city", type: "string", constraint: "max 200 chars" },
  { field: "lineup_text", type: "string", constraint: "max 5000 chars" },
  { field: "embed_urls", type: "object[]", constraint: "[{url, platform, context?}]" },
  {
    field: "entities",
    type: "object[]",
    constraint:
      "CLI-settable on drafts (via PATCH /api/drafts/{id}) and on published events (via PUT /api/events/{id}/entities — atomic bulk replace). Per-entity POST/PATCH/DELETE remain available for granular edits.",
  },
];
