/**
 * Catalog feed schemas (`GET /catalog.json` and `GET /:city.json`).
 *
 * Shared contract between the backend catalog routes, the frontend
 * data-catalog pages, MCP `localpulse.cities.list`, and `localpulse cities`.
 */
import { z } from "zod";

import { EventSummarySchema } from "./summary";

export const CatalogCitySchema = z.object({
  city: z.string(),
  slug: z.string(),
  country: z.string(),
  venue_count: z.number().int().nonnegative(),
  today_count: z.number().int().nonnegative(),
  tomorrow_count: z.number().int().nonnegative(),
  next_week_count: z.number().int().nonnegative(),
  upcoming_count: z.number().int().nonnegative(),
  json_url: z.string(),
  ics_url: z.string(),
});

export type CatalogCity = z.infer<typeof CatalogCitySchema>;

export const CatalogResponseSchema = z.object({
  total_events: z.number().int().nonnegative(),
  total_cities: z.number().int().nonnegative(),
  mcp_url: z.string(),
  cities: z.array(CatalogCitySchema),
});

export type CatalogResponse = z.infer<typeof CatalogResponseSchema>;

export const CityCatalogFeedSchema = z.object({
  city: z.string(),
  slug: z.string(),
  country: z.string(),
  venue_count: z.number().int().nonnegative(),
  total_upcoming: z.number().int().nonnegative(),
  json_url: z.string(),
  ics_url: z.string(),
  events: z.array(EventSummarySchema),
});

export type CityCatalogFeed = z.infer<typeof CityCatalogFeedSchema>;

/** Only what a catalog row renders or filters on (`GET /:city.json?view=list`). */
export const CatalogListEventSchema = EventSummarySchema.pick({
  poster_id: true,
  title: true,
  event_datetime: true,
  event_datetimes: true,
  runs: true,
  start_time_unknown: true,
  venue_name: true,
  venue_city: true,
  pricing: true,
  tags: true,
  event_type: true,
  poster_url: true,
});

export type CatalogListEvent = z.infer<typeof CatalogListEventSchema>;

export const CityCatalogListSchema = CityCatalogFeedSchema.extend({
  events: z.array(CatalogListEventSchema),
});

export type CityCatalogList = z.infer<typeof CityCatalogListSchema>;
