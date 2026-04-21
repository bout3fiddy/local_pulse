/**
 * MCP tool registry — single source of truth for wire names, schemas,
 * descriptions, sections, limits, sample payloads, and argument-doc rows.
 *
 * Three tools are advertised:
 *   - `localpulse.search.events`     — compact card search.
 *   - `localpulse.events.get_summary`— single-event summary projection.
 *   - `localpulse.events.get_detail` — sectioned detail with bounded payloads.
 *
 * Tool names are **dotted** (e.g. `localpulse.search.events`) and part of the
 * public MCP wire contract. External agents pin these literals — do not
 * rename.
 *
 * Consumers:
 *   - Backend `services/mcp/tools/index.ts` — reads `name` + `argsSchema` +
 *     `description` here, overlays handler + renderText locally.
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
  EVENT_DETAIL_SECTIONS,
  EventDetailArgsSchema,
  EventSummaryArgsSchema,
  SEARCH_CURSOR,
  SEARCH_LIMIT,
  SEARCH_TIME_INTENT_VALUES,
  SearchEventsArgsSchema,
} from "./tools";

// Canonical dotted wire names. External agents pin these literals.
export const TOOL_SEARCH_EVENTS = "localpulse.search.events" as const;
export const TOOL_EVENT_SUMMARY = "localpulse.events.get_summary" as const;
export const TOOL_EVENT_DETAIL = "localpulse.events.get_detail" as const;

export const MCP_TOOL_NAMES = [
  TOOL_SEARCH_EVENTS,
  TOOL_EVENT_SUMMARY,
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
 * `localpulse.events.get_detail`.
 */
export interface McpToolSpec {
  readonly name: McpToolName;
  readonly description: string;
  readonly argsSchema: ZodTypeAny;
  readonly sections?: readonly string[];
  readonly limits: readonly McpToolLimit[];
  readonly sampleResponse: string;
  readonly argsDoc: readonly string[];
  readonly notes: readonly string[];
}

// `time_intent` is intentionally narrower on MCP than on the REST surface
// (today | weekend only — see DECISIONS.md). Render from the schema enum so
// docs cannot re-advertise the dropped `upcoming` value.
const TIME_INTENT_LIST = SEARCH_TIME_INTENT_VALUES.join("|");

// Render the event-detail section enum into a `|`-joined string so docs
// exactly mirror what the schema accepts. `performers|venue|pulse_script`
// (dropped sections) cannot sneak in this way.
const DETAIL_SECTION_LIST = EVENT_DETAIL_SECTIONS.join("|");

const SEARCH_EVENTS_SPEC: McpToolSpec = {
  name: TOOL_SEARCH_EVENTS,
  description:
    "Search public events and return compact cards with frontend URLs.",
  argsSchema: SearchEventsArgsSchema,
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
  ],
  argsDoc: [
    "query: string (max 200)",
    "city: optional string",
    `time_intent: optional ${TIME_INTENT_LIST}`,
    "timezone: optional IANA timezone (required when time_intent is used)",
    `limit: ${SEARCH_LIMIT.MIN}-${SEARCH_LIMIT.MAX}`,
    `cursor: ${SEARCH_CURSOR.MIN}-${SEARCH_CURSOR.MAX}`,
  ],
  notes: ["If cursor >= max window, results are empty by design."],
  sampleResponse: `{
  "events": [
    {
      "poster_id": "7b9c2f10-…",
      "title": "Transient — label night",
      "venue": "De School",
      "city": "Amsterdam",
      "starts_at": "2026-04-26T22:00:00+02:00",
      "url": "https://localpulse.nl/event/transient-label-night-…"
    }
  ],
  "cursor": 5,
  "has_more": true
}`,
};

const EVENT_SUMMARY_SPEC: McpToolSpec = {
  name: TOOL_EVENT_SUMMARY,
  description: "Fetch a compact summary for a single event by poster id.",
  argsSchema: EventSummaryArgsSchema,
  limits: [],
  argsDoc: ["poster_id: required string"],
  notes: ["Returns 404 if the event is not publicly visible."],
  sampleResponse: `{
  "poster_id": "7b9c2f10-…",
  "title": "Transient — label night",
  "venue": "De School",
  "city": "Amsterdam",
  "starts_at": "2026-04-26T22:00:00+02:00",
  "ends_at": "2026-04-27T06:00:00+02:00",
  "tags": ["techno", "electro"],
  "url": "https://localpulse.nl/event/transient-label-night-…"
}`,
};

const EVENT_DETAIL_SPEC: McpToolSpec = {
  name: TOOL_EVENT_DETAIL,
  description: "Fetch sectioned event detail with bounded payloads.",
  argsSchema: EventDetailArgsSchema,
  sections: EVENT_DETAIL_SECTIONS,
  limits: [
    {
      parameter: `${TOOL_EVENT_DETAIL}.sections`,
      bound: `${1}-${EVENT_DETAIL_SECTIONS.length}`,
      notes: "Use section filters to keep payloads bounded.",
    },
  ],
  argsDoc: [
    "poster_id: required string",
    `sections: optional array of ${DETAIL_SECTION_LIST}`,
  ],
  notes: [
    "Use sections to control payload size and only fetch what you need.",
  ],
  sampleResponse: `{
  "event": {
    "poster_id": "7b9c2f10-…",
    "title": "Transient — label night",
    "description": "A four-room label night …",
    "starts_at": "2026-04-26T22:00:00+02:00",
    "pricing": { "free": false, "amount": 18, "currency": "EUR" }
  },
  "links": {
    "frontend_url": "https://localpulse.nl/event/transient-label-night-…",
    "event_page_url": "https://…"
  }
}`,
};

/**
 * Registry map keyed by wire name. Consumers that want a stable iteration
 * order should use `MCP_TOOL_LIST` below — key order is not guaranteed.
 */
export const MCP_TOOLS = {
  [TOOL_SEARCH_EVENTS]: SEARCH_EVENTS_SPEC,
  [TOOL_EVENT_SUMMARY]: EVENT_SUMMARY_SPEC,
  [TOOL_EVENT_DETAIL]: EVENT_DETAIL_SPEC,
} as const satisfies Readonly<Record<McpToolName, McpToolSpec>>;

/** Registry iteration order used by the devdocs and `tools/list`. */
export const MCP_TOOL_LIST: readonly McpToolSpec[] = [
  SEARCH_EVENTS_SPEC,
  EVENT_SUMMARY_SPEC,
  EVENT_DETAIL_SPEC,
];
