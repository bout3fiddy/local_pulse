/**
 * MCP tool registry — single source of truth for wire names, schemas,
 * descriptions, sections, limits, sample payloads, output schemas, and
 * argument-doc rows.
 *
 * Three read-only catalog tools are advertised:
 *   - `localpulse.cities.list`       — list cities with upcoming event counts & feed URLs.
 *   - `localpulse.events.list`       — structured event listing (up to 1000 per call, unbounded offset).
 *   - `localpulse.events.get_detail` — sectioned detail for one event by poster_id.
 */
import type { ZodTypeAny } from "zod";

import {
  CARD_PREVIEWS_CAP,
  CitiesListArgsSchema,
  CitiesListResultSchema,
  EVENT_DETAIL_SECTIONS,
  EVENTS_LIST_LIMIT,
  EVENTS_LIST_TIME_INTENT_VALUES,
  EventDetailArgsSchema,
  EventDetailResultSchema,
  EventsListArgsSchema,
  EventsListResultSchema,
  MEDIA_PREVIEWS_CAP,
} from "./tools";

export const TOOL_CITIES_LIST = "localpulse.cities.list" as const;
export const TOOL_EVENTS_LIST = "localpulse.events.list" as const;
export const TOOL_EVENT_DETAIL = "localpulse.events.get_detail" as const;

export const MCP_TOOL_NAMES = [
  TOOL_CITIES_LIST,
  TOOL_EVENTS_LIST,
  TOOL_EVENT_DETAIL,
] as const;
export type McpToolName = (typeof MCP_TOOL_NAMES)[number];

/** One row in the devdocs "Limits" table. */
export interface McpToolLimit {
  readonly parameter: string;
  readonly bound: string;
  readonly notes: string;
}

/** MCP `ToolAnnotations`: directories reject tools that leave these out. */
export interface McpToolAnnotations {
  readonly readOnlyHint: boolean;
  readonly destructiveHint: boolean;
  readonly openWorldHint: boolean;
}

// Every tool only reads the Local Pulse catalog, a closed set of our own data.
const READ_ONLY_CATALOG: McpToolAnnotations = {
  readOnlyHint: true,
  destructiveHint: false,
  openWorldHint: false,
};

export interface McpToolSpec {
  readonly name: McpToolName;
  readonly title: string;
  readonly annotations: McpToolAnnotations;
  readonly description: string;
  readonly argsSchema: ZodTypeAny;
  readonly outputSchema: ZodTypeAny;
  readonly sections?: readonly string[];
  readonly limits: readonly McpToolLimit[];
  readonly sampleResponse: string;
  readonly argsDoc: readonly string[];
  readonly notes: readonly string[];
}

const TIME_INTENT_LIST = EVENTS_LIST_TIME_INTENT_VALUES.join("|");
const DETAIL_SECTION_LIST = EVENT_DETAIL_SECTIONS.join("|");

const CITIES_LIST_SPEC: McpToolSpec = {
  name: TOOL_CITIES_LIST,
  title: "List cities",
  annotations: READ_ONLY_CATALOG,
  description:
    "List all cities in the Local Pulse catalog with upcoming event counts, venue counts, and direct JSON / iCalendar feed URLs.",
  argsSchema: CitiesListArgsSchema,
  outputSchema: CitiesListResultSchema,
  limits: [],
  argsDoc: [],
  notes: [
    "Returns cities sorted by upcoming_count descending.",
    "Use `slug` or `city` as the `city` filter in `localpulse.events.list`, or fetch `json_url` / `ics_url` directly.",
  ],
  sampleResponse: `{
  "cities": [
    {
      "city": "Amsterdam",
      "slug": "amsterdam",
      "country": "Netherlands",
      "venue_count": 42,
      "upcoming_count": 215,
      "json_url": "/amsterdam.json",
      "ics_url": "/amsterdam.ics"
    }
  ],
  "total_events": 412
}`,
};

const EVENTS_LIST_SPEC: McpToolSpec = {
  name: TOOL_EVENTS_LIST,
  title: "List events",
  annotations: READ_ONLY_CATALOG,
  description:
    "List upcoming structured events filtered by city, date window, time_intent, free, or broad kind. Do not pass genres, artists, or keywords in kind — fetch the city/date window (default 50/page, paginate with offset) or the edge-cached https://localpulse.nl/{city}.json feed and filter locally. Returns compact cards (title, datetime, venue, city, tags, pricing, ticketing URL, up to 3 preview URLs, frontend_url) sorted by start time ascending.",
  argsSchema: EventsListArgsSchema,
  outputSchema: EventsListResultSchema,
  limits: [
    {
      parameter: `${TOOL_EVENTS_LIST}.limit`,
      bound: `${EVENTS_LIST_LIMIT.MIN}-${EVENTS_LIST_LIMIT.MAX}`,
      notes: `Default ${EVENTS_LIST_LIMIT.DEFAULT}; up to ${EVENTS_LIST_LIMIT.MAX} events in one call.`,
    },
    {
      parameter: `${TOOL_EVENTS_LIST}.offset`,
      bound: "0+",
      notes: "Unbounded SQL offset; pass `next_offset` from the prior page to continue.",
    },
    {
      parameter: `${TOOL_EVENTS_LIST}.timezone`,
      bound: "Required when time_intent is set",
      notes: "IANA timezone (for example Europe/Amsterdam).",
    },
    {
      parameter: `${TOOL_EVENTS_LIST}.previews`,
      bound: `0-${CARD_PREVIEWS_CAP}`,
      notes: `Card previews are capped at ${CARD_PREVIEWS_CAP}; has_more_previews signals truncation.`,
    },
  ],
  argsDoc: [
    "city: optional string",
    "date_from: optional ISO date/datetime",
    "date_to: optional ISO date/datetime",
    `time_intent: optional ${TIME_INTENT_LIST}`,
    "timezone: optional IANA timezone (requires time_intent)",
    "kind: optional event_type string (e.g. concert, club, exhibition)",
    "free: optional boolean (true for free events)",
    `limit: ${EVENTS_LIST_LIMIT.MIN}-${EVENTS_LIST_LIMIT.MAX} (default ${EVENTS_LIST_LIMIT.DEFAULT})`,
    "offset: >= 0 (default 0, unbounded)",
  ],
  notes: [
    "Pass `next_offset` into the next request until it returns null.",
    "previews are canonical URLs (not oEmbed endpoints); call get_detail.media for the full list.",
  ],
  sampleResponse: `{
  "results": [
    {
      "poster_id": "7b9c2f10-…",
      "title": "Transient — label night",
      "event_datetime": "2026-04-26T22:00:00+02:00",
      "start_time_unknown": false,
      "venue_name": "De School",
      "venue_city": "Amsterdam",
      "tags": ["techno", "electro"],
      "pricing": { "free": false, "amount": 18, "min": null, "max": null, "currency": "EUR", "price_unknown": false },
      "ticketing_url": "https://shop.example.com/transient",
      "previews": [
        "https://artistx.bandcamp.com/album/foo",
        "https://soundcloud.com/artisty/set"
      ],
      "has_more_previews": false,
      "frontend_url": "https://localpulse.nl/events/amsterdam/e/transient-label-night-…"
    }
  ],
  "offset": 0,
  "limit": 50,
  "next_offset": 50
}`,
};

const EVENT_DETAIL_SPEC: McpToolSpec = {
  name: TOOL_EVENT_DETAIL,
  title: "Get event details",
  annotations: READ_ONLY_CATALOG,
  description: `Fetch one event's full structured detail by poster_id — the fields an event list card does not carry: long \`description\`, \`end_datetime\`, performer/label \`entities\`, and all media embeds. Sections are MCP-owned projections: \`event\` (description, datetimes, tags, venue, pricing), \`entities\` (performers/labels with roles), \`media\` (poster image + up to ${MEDIA_PREVIEWS_CAP} preview URLs; has_more_previews signals truncation), \`links\` (frontend + ticketing URLs). Default sections are \`event\` and \`links\`; request others only when needed to keep payloads bounded.`,
  argsSchema: EventDetailArgsSchema,
  outputSchema: EventDetailResultSchema,
  sections: EVENT_DETAIL_SECTIONS,
  limits: [
    {
      parameter: `${TOOL_EVENT_DETAIL}.sections`,
      bound: `${1}-${EVENT_DETAIL_SECTIONS.length}`,
      notes: "Use section filters to keep payloads bounded.",
    },
    {
      parameter: `${TOOL_EVENT_DETAIL}.media.previews`,
      bound: `0-${MEDIA_PREVIEWS_CAP}`,
      notes: `Detail media previews are capped at ${MEDIA_PREVIEWS_CAP}; has_more_previews signals truncation.`,
    },
  ],
  argsDoc: [
    "poster_id: required string",
    `sections: optional array of ${DETAIL_SECTION_LIST}`,
  ],
  notes: [
    "Use sections to control payload size and only fetch what you need.",
    `media.previews is capped at ${MEDIA_PREVIEWS_CAP}; has_more_previews signals truncation (events.list cards cap at ${CARD_PREVIEWS_CAP}).`,
  ],
  sampleResponse: `{
  "poster_id": "7b9c2f10-…",
  "frontend_url": "https://localpulse.nl/events/amsterdam/e/transient-label-night-…",
  "sections": {
    "event": {
      "poster_id": "7b9c2f10-…",
      "title": "Transient — label night",
      "description": "A four-room label night …",
      "event_datetime": "2026-04-26T22:00:00+02:00",
      "start_time_unknown": false,
      "end_datetime": "2026-04-27T06:00:00+02:00",
      "tags": ["techno", "electro"],
      "venue": { "name": "De School", "city": "Amsterdam" },
      "pricing": { "free": false, "amount": 18, "min": null, "max": null, "currency": "EUR", "price_unknown": false }
    },
    "media": {
      "poster_image_url": "https://images.localpulse.nl/posters/7b9c2f10-….jpg",
      "previews": [
        "https://artistx.bandcamp.com/album/foo",
        "https://soundcloud.com/artisty/set"
      ],
      "has_more_previews": false
    },
    "links": {
      "frontend_url": "https://localpulse.nl/events/amsterdam/e/transient-label-night-…",
      "ticketing_url": "https://shop.example.com/transient"
    }
  },
  "available_sections": ["event", "entities", "media", "links"]
}`,
};

export const MCP_TOOLS = {
  [TOOL_CITIES_LIST]: CITIES_LIST_SPEC,
  [TOOL_EVENTS_LIST]: EVENTS_LIST_SPEC,
  [TOOL_EVENT_DETAIL]: EVENT_DETAIL_SPEC,
} as const satisfies Readonly<Record<McpToolName, McpToolSpec>>;

/** Registry iteration order used by devdocs and `tools/list`. */
export const MCP_TOOL_LIST: readonly McpToolSpec[] = [
  CITIES_LIST_SPEC,
  EVENTS_LIST_SPEC,
  EVENT_DETAIL_SPEC,
];
