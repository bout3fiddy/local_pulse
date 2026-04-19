/**
 * Per-tool argument schemas.
 *
 * Each tool name is exported as a constant so callers (the dispatcher,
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

// `strict()` enforces no extra keys; the backend trims whitespace on
// receipt.

// MCP uses the narrower pair (today|weekend) — see errors.ts note.
// Exported so wire-contract docs (skill bodies, server card) render from
// the same source the schema is built from.
export const SEARCH_TIME_INTENT_VALUES = ["today", "weekend"] as const;
export const SEARCH_LIMIT = { MIN: 1, MAX: 25, DEFAULT: 10 } as const;
export const SEARCH_CURSOR = { MIN: 0, MAX: 200, DEFAULT: 0 } as const;

export const SearchEventsArgsSchema = z
  .object({
    query: z.string().max(200).default(""),
    city: z.string().min(1).max(120).nullable().optional(),
    time_intent: z.enum(SEARCH_TIME_INTENT_VALUES).nullable().optional(),
    timezone: z.string().max(64).nullable().optional(),
    limit: z
      .number()
      .int()
      .min(SEARCH_LIMIT.MIN)
      .max(SEARCH_LIMIT.MAX)
      .default(SEARCH_LIMIT.DEFAULT),
    cursor: z
      .number()
      .int()
      .min(SEARCH_CURSOR.MIN)
      .max(SEARCH_CURSOR.MAX)
      .default(SEARCH_CURSOR.DEFAULT),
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
