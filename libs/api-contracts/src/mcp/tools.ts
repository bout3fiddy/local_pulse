/**
 * Per-tool argument + output schemas and enum/limit constants for the
 * read-only Local Pulse MCP catalog server.
 */
import { z } from "zod";

import { MCP_TIME_INTENTS } from "../search/intents";
import { LIST_LIMIT_DEFAULT, LIST_LIMIT_MAX } from "../search/limits";
import { PricingSummarySchema } from "../shared/pricing";

export const EVENTS_LIST_TIME_INTENT_VALUES = MCP_TIME_INTENTS;
export const EVENTS_LIST_LIMIT = {
  MIN: 1,
  MAX: LIST_LIMIT_MAX,
  DEFAULT: LIST_LIMIT_DEFAULT,
} as const;
export const CARD_PREVIEWS_CAP = 3;
export const MEDIA_PREVIEWS_CAP = 20;

// ---------------------------------------------------------------------------
// 1. localpulse.cities.list
// ---------------------------------------------------------------------------

export const CitiesListArgsSchema = z.object({}).strict();
export type CitiesListArgs = z.infer<typeof CitiesListArgsSchema>;

export const McpCityItemSchema = z.object({
  city: z.string(),
  slug: z.string(),
  country: z.string(),
  venue_count: z.number().int().nonnegative(),
  upcoming_count: z.number().int().nonnegative(),
  json_url: z.string(),
  ics_url: z.string(),
});

export type McpCityItem = z.infer<typeof McpCityItemSchema>;

export const CitiesListResultSchema = z.object({
  cities: z.array(McpCityItemSchema),
  total_events: z.number().int().nonnegative(),
});

export type CitiesListResult = z.infer<typeof CitiesListResultSchema>;

// ---------------------------------------------------------------------------
// 2. localpulse.events.list
// ---------------------------------------------------------------------------

export const EventsListArgsSchema = z
  .object({
    city: z
      .string()
      .min(1)
      .max(120)
      .nullable()
      .optional()
      .describe("City name or slug (e.g. utrecht, amsterdam). Call localpulse.cities.list to see all cities."),
    date_from: z
      .string()
      .max(64)
      .nullable()
      .optional()
      .describe("Inclusive window start as ISO-8601 date or datetime (e.g. 2027-01-01)."),
    date_to: z
      .string()
      .max(64)
      .nullable()
      .optional()
      .describe("Inclusive window end as ISO-8601 date or datetime (e.g. 2027-01-31)."),
    time_intent: z
      .enum(EVENTS_LIST_TIME_INTENT_VALUES)
      .nullable()
      .optional()
      .describe("Relative time shortcut (e.g. today, this_weekend, upcoming)."),
    timezone: z
      .string()
      .max(64)
      .nullable()
      .optional()
      .describe("IANA timezone (e.g. Europe/Amsterdam); required only when time_intent is set."),
    kind: z
      .string()
      .min(1)
      .max(64)
      .nullable()
      .optional()
      .describe("Broad event type only (e.g. concert, exhibition, club, workshop) — NOT a genre, artist, or keyword filter. Omit kind and filter results locally for genres like jazz or techno."),
    free: z
      .boolean()
      .nullable()
      .optional()
      .describe("Set true to return only free events."),
    limit: z
      .number()
      .int()
      .min(EVENTS_LIST_LIMIT.MIN)
      .max(EVENTS_LIST_LIMIT.MAX)
      .default(EVENTS_LIST_LIMIT.DEFAULT)
      .describe("Page size (default 50, max 1000). Keep pages moderate (50-100) to avoid client truncation."),
    offset: z
      .number()
      .int()
      .min(0)
      .default(0)
      .describe("Pagination offset; pass next_offset from the previous response to continue."),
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

export type EventsListArgs = z.infer<typeof EventsListArgsSchema>;

// ---------------------------------------------------------------------------
// 3. localpulse.events.get_detail
// ---------------------------------------------------------------------------

export const EVENT_DETAIL_SECTIONS = [
  "event",
  "entities",
  "media",
  "links",
] as const;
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

// ---------------------------------------------------------------------------
// Output schemas — advertised via `tools/list.outputSchema`.
// ---------------------------------------------------------------------------

export const McpPricingSchema = z.object({
  free: z.boolean(),
  amount: z.number().nullable(),
  min: z.number().nullable(),
  max: z.number().nullable(),
  currency: z.string().nullable(),
  price_unknown: z.boolean().default(false),
});

export const McpCardSchema = z.object({
  poster_id: z.string(),
  title: z.string(),
  event_datetime: z.string().nullable(),
  start_time_unknown: z.boolean().default(false),
  venue_name: z.string().nullable(),
  venue_city: z.string().nullable(),
  tags: z.array(z.string()),
  pricing: McpPricingSchema.nullable(),
  ticketing_url: z.string().nullable(),
  previews: z.array(z.string()),
  has_more_previews: z.boolean(),
  frontend_url: z.string(),
});

export type McpCard = z.infer<typeof McpCardSchema>;

export const EventsListResultSchema = z.object({
  results: z.array(McpCardSchema),
  offset: z.number().int().nonnegative(),
  limit: z.number().int().positive(),
  next_offset: z.number().int().nonnegative().nullable(),
});

export type EventsListResult = z.infer<typeof EventsListResultSchema>;

export const McpEventVenueSchema = z.object({
  name: z.string().nullable(),
  city: z.string().nullable(),
});

export const McpEventSectionSchema = z.object({
  poster_id: z.string(),
  title: z.string(),
  description: z.string().nullable(),
  event_datetime: z.string().nullable(),
  start_time_unknown: z.boolean().default(false),
  end_datetime: z.string().nullable(),
  tags: z.array(z.string()),
  venue: McpEventVenueSchema.nullable(),
  pricing: McpPricingSchema.nullable(),
});

export type McpEventSection = z.infer<typeof McpEventSectionSchema>;

export const McpEntitySchema = z.object({
  entity_id: z.number().int(),
  name: z.string(),
  role: z.string().nullable(),
});

export const McpEntitiesSectionSchema = z.array(McpEntitySchema);

export type McpEntitiesSection = z.infer<typeof McpEntitiesSectionSchema>;

export const McpMediaSectionSchema = z.object({
  poster_image_url: z.string().nullable(),
  previews: z.array(z.string()),
  has_more_previews: z.boolean(),
});

export type McpMediaSection = z.infer<typeof McpMediaSectionSchema>;

export const McpLinksSectionSchema = z.object({
  frontend_url: z.string(),
  ticketing_url: z.string().nullable(),
});

export type McpLinksSection = z.infer<typeof McpLinksSectionSchema>;

export const EventDetailResultSchema = z.object({
  poster_id: z.string(),
  frontend_url: z.string(),
  sections: z.object({
    event: McpEventSectionSchema.optional(),
    entities: McpEntitiesSectionSchema.optional(),
    media: McpMediaSectionSchema.optional(),
    links: McpLinksSectionSchema.optional(),
  }),
  available_sections: z.array(z.enum(EVENT_DETAIL_SECTIONS)),
});

export type EventDetailResult = z.infer<typeof EventDetailResultSchema>;

export { PricingSummarySchema };
