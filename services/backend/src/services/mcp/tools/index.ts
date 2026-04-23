/**
 * MCP tool registry — two read-only tools exposed via `tools/list`
 * and `tools/call`. The wire-contract tool names, descriptions, and Zod
 * schemas live in `@localpulse/api-contracts/mcp/registry` (dotted names:
 * `localpulse.search.events`, `localpulse.events.get_detail`). External
 * agents pin those strings — the registry is where they're defined.
 *
 * This module only overlays the backend-side implementation: handler +
 * renderText per entry. The metadata (including advertised `outputSchema`)
 * flows through unchanged so external consumers (devdocs, skill bodies,
 * server-card) can reconstruct the same tool descriptions without
 * re-declaring them.
 */
import type { ZodTypeAny } from "zod";

import {
  MCP_TOOL_LIST,
  TOOL_EVENT_DETAIL,
  TOOL_SEARCH_EVENTS,
  type McpToolName,
} from "@localpulse/api-contracts";

import {
  handleEventDetail,
  toolText as eventDetailText,
  type EventDetailResult,
} from "./event-detail";
import {
  handleSearchEvents,
  toolText as searchEventsText,
  type SearchEventsResult,
} from "./search-events";

// Re-export the wire-contract tool-name constants so local backend callers
// can reach them via this module (the server-card + skill-content routes
// import them, the tests pin them). The registry in `@localpulse/api-
// contracts` remains the single source of truth — these re-exports are
// pass-throughs.
export { TOOL_SEARCH_EVENTS, TOOL_EVENT_DETAIL };

export type ToolResult = SearchEventsResult | EventDetailResult;

export interface ToolDefinition<TInput = unknown, TResult extends ToolResult = ToolResult> {
  readonly name: string;
  readonly description: string;
  readonly inputSchema: ZodTypeAny;
  readonly outputSchema: ZodTypeAny;
  readonly handler: (input: TInput) => Promise<TResult>;
  readonly renderText: (result: TResult) => string;
}

type ToolHandler = ToolDefinition["handler"];
type ToolRenderer = ToolDefinition["renderText"];

const HANDLERS: Record<McpToolName, ToolHandler> = {
  [TOOL_SEARCH_EVENTS]: handleSearchEvents as ToolHandler,
  [TOOL_EVENT_DETAIL]: handleEventDetail as ToolHandler,
};

const RENDERERS: Record<McpToolName, ToolRenderer> = {
  [TOOL_SEARCH_EVENTS]: searchEventsText as ToolRenderer,
  [TOOL_EVENT_DETAIL]: eventDetailText as ToolRenderer,
};

export const TOOLS: readonly ToolDefinition[] = MCP_TOOL_LIST.map((spec) => ({
  name: spec.name,
  description: spec.description,
  inputSchema: spec.argsSchema,
  outputSchema: spec.outputSchema,
  handler: HANDLERS[spec.name],
  renderText: RENDERERS[spec.name],
}));

export function findTool(name: string): ToolDefinition | undefined {
  return TOOLS.find((t) => t.name === name);
}
