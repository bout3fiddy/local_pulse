/**
 * MCP tool registry — single source of truth for wire names, schemas,
 * descriptions, sections, limits, sample payloads, output schemas, and
 * argument-doc rows.
 *
 * Two tools are advertised:
 *   - `localpulse.search.events`     — compact card search.
 *   - `localpulse.events.get_detail` — sectioned detail with bounded payloads.
 *
 * Tool names are **dotted** (e.g. `localpulse.search.events`) and part of the
 * public MCP wire contract. External agents pin these literals — do not
 * rename.
 *
 * Consumers:
 *   - Backend `services/mcp/tools/index.ts` — reads `name` + `argsSchema` +
 *     `description` + `outputSchema` here, overlays handler + renderText locally.
 *   - Frontend `content/devdocs/mcpContent.ts` — derives `TOOL_DOCS`,
 *     `LIMIT_ROWS`, and the rendered section list from the same registry.
 *   - Backend `routes/seo/well-known/skill-content.ts` — imports tool names
 *     from here so the `/.well-known/agent-skills/*` bodies agree with the
 *     wire.
 *
 * Because every devdocs field derives from one registry entry, drift between
 * docs and schema is a ZodSchema edit away from being caught by
 * `mcp-registry.test.ts` (cross-file) and `mcpContent.test.ts` (frontend).
 */
import type { ZodTypeAny } from "zod";

import {
  CARD_PREVIEWS_CAP,
  EVENT_DETAIL_SECTIONS,
  EventDetailArgsSchema,
  EventDetailResultSchema,
  MEDIA_PREVIEWS_CAP,
  SEARCH_CURSOR,
  SEARCH_LIMIT,
  SEARCH_TIME_INTENT_VALUES,
  SearchEventsArgsSchema,
  SearchEventsResultSchema,
} from "./tools";

// Canonical dotted wire names. External agents pin these literals.
export const TOOL_SEARCH_EVENTS = "localpulse.search.events" as const;
export const TOOL_EVENT_DETAIL = "localpulse.events.get_detail" as const;

export const MCP_TOOL_NAMES = [
  TOOL_SEARCH_EVENTS,
  TOOL_EVENT_DETAIL,
] as const;
export type McpToolName = (typeof MCP_TOOL_NAMES)[number];

/** One row in the devdocs "Limits" table. */
export interface McpToolLimit {
  readonly parameter: string;
  readonly bound: string;
  readonly notes: string;
}

/**
 * Registry entry per tool.
 *
 * `argsDoc` + `notes` feed the devdocs argument lines; `sampleResponse` is
 * the JSON shown under the tool card. `sections` is present only on
 * `localpulse.events.get_detail`. `outputSchema` advertises the response
 * contract via `tools/list` so agents parse shape without prose.
 */
export interface McpToolSpec {
  readonly name: McpToolName;
  readonly description: string;
  readonly argsSchema: ZodTypeAny;
  readonly outputSchema: ZodTypeAny;
  readonly sections?: readonly string[];
  readonly limits: readonly McpToolLimit[];
  readonly sampleResponse: string;
  readonly argsDoc: readonly string[];
  readonly notes: readonly string[];
}

// Rendered doc strings pull directly from the schema enums so the MCP
// tool argsDoc cannot re-advertise values the runtime rejects.
const TIME_INTENT_LIST = SEARCH_TIME_INTENT_VALUES.join("|");
const DETAIL_SECTION_LIST = EVENT_DETAIL_SECTIONS.join("|");

const SEARCH_EVENTS_SPEC: McpToolSpec = {
  name: TOOL_SEARCH_EVENTS,
  description:
    "Browse-first search: returns paginated compact cards (title, datetime, venue, city, tags, pricing, ticketing URL, up to 3 preview URLs, frontend_url) — enough to decide without calling `localpulse.events.get_detail`. Call `get_detail` only when you need the long description, end_datetime, performer/label entities, or the full 20 media embeds. Use `time_intent=today|weekend` with `timezone` for time-scoped browsing; omit `query` to browse the city feed.",
  argsSchema: SearchEventsArgsSchema,
  outputSchema: SearchEventsResultSchema,
  limits: [
    {
      parameter: `${TOOL_SEARCH_EVENTS}.limit`,
      bound: `${SEARCH_LIMIT.MIN}-${SEARCH_LIMIT.MAX}`,
      notes: "Maximum result count per request.",
    },
    {
      parameter: `${TOOL_SEARCH_EVENTS}.cursor`,
      bound: `${SEARCH_CURSOR.MIN}-${SEARCH_CURSOR.MAX}`,
      notes: `Requests beyond ${SEARCH_CURSOR.MAX} return an empty page.`,
    },
    {
      parameter: `${TOOL_SEARCH_EVENTS}.timezone`,
      bound: "Required when time_intent is set",
      notes: "Use an IANA timezone (for example Europe/Amsterdam).",
    },
    {
      parameter: `${TOOL_SEARCH_EVENTS}.previews`,
      bound: `0-${CARD_PREVIEWS_CAP}`,
      notes: `Card previews are capped at ${CARD_PREVIEWS_CAP}; has_more_previews signals truncation.`,
    },
  ],
  argsDoc: [
    "query: string (max 200)",
    "city: optional string",
    `time_intent: optional ${TIME_INTENT_LIST}`,
    "timezone: optional IANA timezone (required when time_intent is used)",
    `limit: ${SEARCH_LIMIT.MIN}-${SEARCH_LIMIT.MAX}`,
    `cursor: ${SEARCH_CURSOR.MIN}-${SEARCH_CURSOR.MAX}`,
  ],
  notes: [
    "If cursor >= max window, results are empty by design.",
    "previews are canonical URLs (not oEmbed endpoints); call get_detail.media for the full list.",
  ],
  sampleResponse: `{
  "results": [
    {
      "poster_id": "7b9c2f10-…",
      "title": "Transient — label night",
      "event_datetime": "2026-04-26T22:00:00+02:00",
      "venue_name": "De School",
      "venue_city": "Amsterdam",
      "tags": ["techno", "electro"],
      "pricing": { "free": false, "amount": 18, "min": null, "max": null, "currency": "EUR" },
      "ticketing_url": "https://shop.example.com/transient",
      "previews": [
        "https://artistx.bandcamp.com/album/foo",
        "https://soundcloud.com/artisty/set"
      ],
      "has_more_previews": false,
      "frontend_url": "https://localpulse.nl/event/transient-label-night-…"
    }
  ],
  "cursor": 0,
  "next_cursor": 5
}`,
};

const EVENT_DETAIL_SPEC: McpToolSpec = {
  name: TOOL_EVENT_DETAIL,
  description: `Fetch one event's full structured detail by poster_id — the fields a search card does not carry: long \`description\`, \`end_datetime\`, performer/label \`entities\`, and all media embeds. Sections are MCP-owned projections: \`event\` (description, datetimes, tags, venue, pricing), \`entities\` (performers/labels with roles), \`media\` (poster image + up to ${MEDIA_PREVIEWS_CAP} preview URLs; has_more_previews signals truncation), \`links\` (frontend + ticketing URLs). Default sections are \`event\` and \`links\`; request others only when needed to keep payloads bounded.`,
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
    `media.previews is capped at ${MEDIA_PREVIEWS_CAP}; has_more_previews signals truncation (search.events cards cap at ${CARD_PREVIEWS_CAP}).`,
  ],
  sampleResponse: `{
  "poster_id": "7b9c2f10-…",
  "frontend_url": "https://localpulse.nl/event/transient-label-night-…",
  "sections": {
    "event": {
      "poster_id": "7b9c2f10-…",
      "title": "Transient — label night",
      "description": "A four-room label night …",
      "event_datetime": "2026-04-26T22:00:00+02:00",
      "end_datetime": "2026-04-27T06:00:00+02:00",
      "tags": ["techno", "electro"],
      "venue": { "name": "De School", "city": "Amsterdam" },
      "pricing": { "free": false, "amount": 18, "min": null, "max": null, "currency": "EUR" }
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
      "frontend_url": "https://localpulse.nl/event/transient-label-night-…",
      "ticketing_url": "https://shop.example.com/transient"
    }
  },
  "available_sections": ["event", "entities", "media", "links"]
}`,
};

/**
 * Registry map keyed by wire name. Consumers that want a stable iteration
 * order should use `MCP_TOOL_LIST` below — key order is not guaranteed.
 */
export const MCP_TOOLS = {
  [TOOL_SEARCH_EVENTS]: SEARCH_EVENTS_SPEC,
  [TOOL_EVENT_DETAIL]: EVENT_DETAIL_SPEC,
} as const satisfies Readonly<Record<McpToolName, McpToolSpec>>;

/** Registry iteration order used by the devdocs and `tools/list`. */
export const MCP_TOOL_LIST: readonly McpToolSpec[] = [
  SEARCH_EVENTS_SPEC,
  EVENT_DETAIL_SPEC,
];
