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
