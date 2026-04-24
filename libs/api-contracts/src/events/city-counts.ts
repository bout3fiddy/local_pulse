/**
 * `GET /api/events/city-counts` — per-city totals for the landing city
 * selector.
 *
 * Powers the chip row above the poster grid. The landing page used to
 * aggregate these numbers from whatever `/api/events` happened to return
 * (default limit=50), which under-reported cities whose events sit past
 * the nearest-future cutoff. This endpoint returns the authoritative
 * count across every published, non-past event.
 *
 * Counts apply the same visibility filters as the list endpoint:
 *   - `posters.status = 'compiled'`
 *   - `posters.published = TRUE`
 *   - `posters.search_blob IS NOT NULL`
 *   - at least one upcoming datetime (same "next_event_datetime" lateral
 *     join the list query uses).
 */
import { z } from "zod";

export const CityCountSchema = z.object({
  city: z.string(),
  slug: z.string(),
  count: z.number().int().nonnegative(),
});

export type CityCount = z.infer<typeof CityCountSchema>;

export const CityCountsResponseSchema = z.object({
  cities: z.array(CityCountSchema),
});

export type CityCountsResponse = z.infer<typeof CityCountsResponseSchema>;
