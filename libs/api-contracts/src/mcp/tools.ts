/**
 * Per-tool argument + output schemas and enum/limit constants.
 *
 * Wire-contract tool names, descriptions, sample payloads, and devdocs
 * metadata live in `./registry.ts` (the `MCP_TOOLS` map). This module
 * exports only the Zod schemas + the enum/limit constants they close over,
 * so the registry and any consumer that needs raw validation share one
 * source.
 */
import { z } from "zod";

import { MCP_TIME_INTENTS } from "../search/intents";
import { PricingSummarySchema } from "../shared/pricing";

// `strict()` enforces no extra keys; the backend trims whitespace on
// receipt.

// MCP uses the narrower pair (today|weekend) — see errors.ts note. The
// `SEARCH_TIME_INTENT_VALUES` export is kept as a stable name for wire-
// contract docs (skill bodies, server card); it now derives from the
// `TIME_INTENTS` registry in `search/intents.ts` so adding/removing an
// intent in the registry drives this export too.
export const SEARCH_TIME_INTENT_VALUES = MCP_TIME_INTENTS;
export const SEARCH_LIMIT = { MIN: 1, MAX: 25, DEFAULT: 10 } as const;
export const SEARCH_CURSOR = { MIN: 0, MAX: 200, DEFAULT: 0 } as const;
export const CARD_PREVIEWS_CAP = 3;
export const MEDIA_PREVIEWS_CAP = 20;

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
//
// Every field matters: Schmid's "every piece of text is context" applies to
// shape too. Handlers project through these; they never return raw DB rows.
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

export const SearchEventsResultSchema = z.object({
  results: z.array(McpCardSchema),
  cursor: z.number().int(),
  next_cursor: z.number().int().nullable(),
});

export type SearchEventsResult = z.infer<typeof SearchEventsResultSchema>;

export const McpEventVenueSchema = z.object({
  name: z.string().nullable(),
  city: z.string().nullable(),
});

export const McpEventSectionSchema = z.object({
  poster_id: z.string(),
  title: z.string(),
  description: z.string().nullable(),
  event_datetime: z.string().nullable(),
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

// `PricingSummarySchema` re-exported for the registry's sample-shape
// helpers to match the upstream Pricing type exactly.
export { PricingSummarySchema };
