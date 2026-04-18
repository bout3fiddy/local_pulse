/**
 * MCP tool registry — three read-only tools exposed via `tools/list`
 * and `tools/call`. The tool names are dotted (`localpulse.search.events`,
 * `localpulse.events.get_summary`, `localpulse.events.get_detail`) and
 * are part of the public MCP wire contract — external agents pin these
 * strings, do not rename.
 *
 * Each entry carries:
 *   - `inputSchema`: a Zod schema (validated against at `tools/call`).
 *   - `handler`    : typed handler returning the tool-specific
 *                    structured result.
 *   - `renderText` : projects the result into `content[0].text` per tool.
 */
import type { ZodTypeAny } from "zod";

import {
  EventDetailArgsSchema,
  EventSummaryArgsSchema,
  SearchEventsArgsSchema,
} from "@localpulse/api-contracts";

import {
  handleEventDetail,
  toolText as eventDetailText,
  type EventDetailResult,
} from "./event-detail";
import {
  handleEventSummary,
  toolText as eventSummaryText,
  type EventSummaryResult,
} from "./event-summary";
import {
  handleSearchEvents,
  toolText as searchEventsText,
  type SearchEventsResult,
} from "./search-events";

// Wire-contract tool names are dotted; the `api-contracts/mcp/tools.ts`
// constants are undotted (used by devdocs copy). Keep the dotted names
// here, locally, since they're what MCP clients pin against.
export const TOOL_SEARCH_EVENTS = "localpulse.search.events" as const;
export const TOOL_EVENT_SUMMARY = "localpulse.events.get_summary" as const;
export const TOOL_EVENT_DETAIL = "localpulse.events.get_detail" as const;

export type ToolResult =
  | SearchEventsResult
  | EventSummaryResult
  | EventDetailResult;

export interface ToolDefinition<TInput = unknown, TResult extends ToolResult = ToolResult> {
  readonly name: string;
  readonly description: string;
  readonly inputSchema: ZodTypeAny;
  readonly handler: (input: TInput) => Promise<TResult>;
  readonly renderText: (result: TResult) => string;
}

export const TOOLS: readonly ToolDefinition[] = [
  {
    name: TOOL_SEARCH_EVENTS,
    description:
      "Search public events and return compact cards with frontend URLs.",
    inputSchema: SearchEventsArgsSchema,
    handler: handleSearchEvents as ToolDefinition["handler"],
    renderText: searchEventsText as ToolDefinition["renderText"],
  },
  {
    name: TOOL_EVENT_SUMMARY,
    description: "Fetch a compact summary for a single event by poster id.",
    inputSchema: EventSummaryArgsSchema,
    handler: handleEventSummary as ToolDefinition["handler"],
    renderText: eventSummaryText as ToolDefinition["renderText"],
  },
  {
    name: TOOL_EVENT_DETAIL,
    description: "Fetch sectioned event detail with bounded payloads.",
    inputSchema: EventDetailArgsSchema,
    handler: handleEventDetail as ToolDefinition["handler"],
    renderText: eventDetailText as ToolDefinition["renderText"],
  },
];

export function findTool(name: string): ToolDefinition | undefined {
  return TOOLS.find((t) => t.name === name);
}
