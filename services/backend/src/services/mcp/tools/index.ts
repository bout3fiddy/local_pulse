/**
 * MCP tool registry — three read-only catalog tools exposed via `tools/list`
 * and `tools/call`:
 *   - `localpulse.cities.list`
 *   - `localpulse.events.list`
 *   - `localpulse.events.get_detail`
 */
import type { ZodTypeAny } from "zod";

import {
  MCP_TOOL_LIST,
  TOOL_CITIES_LIST,
  TOOL_EVENTS_LIST,
  TOOL_EVENT_DETAIL,
  type McpToolAnnotations,
  type McpToolName,
} from "@localpulse/api-contracts";

import {
  handleCitiesList,
  toolText as citiesListText,
  type CitiesListResult,
} from "./cities-list";
import {
  handleEventDetail,
  toolText as eventDetailText,
  type EventDetailResult,
} from "./event-detail";
import {
  handleEventsList,
  toolText as eventsListText,
  type EventsListResult,
} from "./events-list";

export { TOOL_CITIES_LIST, TOOL_EVENTS_LIST, TOOL_EVENT_DETAIL };

export type ToolResult = CitiesListResult | EventsListResult | EventDetailResult;

export interface ToolDefinition<
  TInput = unknown,
  TResult extends ToolResult = ToolResult,
> {
  readonly name: string;
  readonly title: string;
  readonly annotations: McpToolAnnotations;
  readonly description: string;
  readonly inputSchema: ZodTypeAny;
  readonly outputSchema: ZodTypeAny;
  readonly handler: (input: TInput) => Promise<TResult>;
  readonly renderText: (result: TResult) => string;
}

type ToolHandler = ToolDefinition["handler"];
type ToolRenderer = ToolDefinition["renderText"];

const HANDLERS: Record<McpToolName, ToolHandler> = {
  [TOOL_CITIES_LIST]: handleCitiesList as ToolHandler,
  [TOOL_EVENTS_LIST]: handleEventsList as ToolHandler,
  [TOOL_EVENT_DETAIL]: handleEventDetail as ToolHandler,
};

const RENDERERS: Record<McpToolName, ToolRenderer> = {
  [TOOL_CITIES_LIST]: citiesListText as ToolRenderer,
  [TOOL_EVENTS_LIST]: eventsListText as ToolRenderer,
  [TOOL_EVENT_DETAIL]: eventDetailText as ToolRenderer,
};

export const TOOLS: readonly ToolDefinition[] = MCP_TOOL_LIST.map((spec) => ({
  name: spec.name,
  title: spec.title,
  annotations: spec.annotations,
  description: spec.description,
  inputSchema: spec.argsSchema,
  outputSchema: spec.outputSchema,
  handler: HANDLERS[spec.name],
  renderText: RENDERERS[spec.name],
}));

export function findTool(name: string): ToolDefinition | undefined {
  return TOOLS.find((t) => t.name === name);
}
