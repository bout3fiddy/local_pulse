/**
 * Per-tool argument schemas — mirrors
 * `src/local_pulse/mcp/tools/schemas.py`.
 *
 * Each tool name is exported as a constant so callers (WP-11 dispatcher,
 * frontend devdocs) share one spelling.
 */
import { z } from "zod";

export const TOOL_SEARCH_EVENTS = "search_events" as const;
export const TOOL_EVENT_SUMMARY = "event_summary" as const;
export const TOOL_EVENT_DETAIL = "event_detail" as const;

export const MCP_TOOL_NAMES = [
  TOOL_SEARCH_EVENTS,
  TOOL_EVENT_SUMMARY,
  TOOL_EVENT_DETAIL,
] as const;
export type McpToolName = (typeof MCP_TOOL_NAMES)[number];

// Mirror: `BaseToolArgs` has `extra="forbid"` + str-strip-whitespace.
// `strict()` enforces the forbid; the trim happens at backend validation
// time where Pydantic applies its config.

export const SearchEventsArgsSchema = z
  .object({
    query: z.string().max(200).default(""),
    city: z.string().min(1).max(120).nullable().optional(),
    // MCP uses the narrower pair (today|weekend) — see errors.ts note.
    time_intent: z.enum(["today", "weekend"]).nullable().optional(),
    timezone: z.string().max(64).nullable().optional(),
    limit: z.number().int().min(1).max(25).default(10),
    cursor: z.number().int().min(0).max(200).default(0),
  })
  .strict()
  .superRefine((value, ctx) => {
    if (value.timezone && !value.time_intent) {
      ctx.addIssue({
        code: z.ZodIssueCode.custom,
        path: ["timezone"],
        message: "timezone requires time_intent",
      });
    }
  });

export type SearchEventsArgs = z.infer<typeof SearchEventsArgsSchema>;

export const EventSummaryArgsSchema = z
  .object({
    poster_id: z.string().min(8).max(64),
  })
  .strict();

export type EventSummaryArgs = z.infer<typeof EventSummaryArgsSchema>;

export const EVENT_DETAIL_SECTIONS = ["event", "poster", "media", "links"] as const;
export type EventDetailSection = (typeof EVENT_DETAIL_SECTIONS)[number];

export const EventDetailArgsSchema = z
  .object({
    poster_id: z.string().min(8).max(64),
    sections: z
      .array(z.enum(EVENT_DETAIL_SECTIONS))
      .default(["event", "links"]),
  })
  .strict();

export type EventDetailArgs = z.infer<typeof EventDetailArgsSchema>;
