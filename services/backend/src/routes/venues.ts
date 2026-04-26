/**
 * Venue autocomplete routes.
 *
 * - `authRequired` (Bearer JWT or CLI token).
 * - Validates `?query=` length via Zod.
 * - Under `VENUE_AUTOCOMPLETE_MIN_QUERY_LENGTH` returns `{ suggestions: [] }`
 *   without hitting Google.
 * - Google Places failures surface as `{ detail: "Failed to fetch venue
 *   suggestions" }` with HTTP 500.
 */

import type { Hono } from "hono";
import { z } from "zod";

import type { AppEnv } from "../app/createApp";
import { authRequired } from "../middleware/auth";
import { validateQuery } from "../middleware/validate";
import { fetchVenueSuggestions } from "../services/venues";
import { raiseHttpError, simpleError } from "../shared/error-responses";
import {
  VENUE_AUTOCOMPLETE_MAX_RESULTS,
  VENUE_AUTOCOMPLETE_MIN_QUERY_LENGTH,
} from "../shared/venue-constants";

const MAX_LOCATION_HINT_LENGTH = 255;

const VenueAutocompleteQuerySchema = z.object({
  query: z.string().min(1).max(MAX_LOCATION_HINT_LENGTH),
});

type VenueQuery = z.infer<typeof VenueAutocompleteQuerySchema>;

export function registerVenueRoutes(app: Hono<AppEnv>): void {
  app.get(
    "/api/venues/autocomplete",
    authRequired(),
    validateQuery(VenueAutocompleteQuerySchema),
    async (c) => {
      const { query } = c.get("validatedQuery") as VenueQuery;
      const cleaned = query.trim();
      if (cleaned.length < VENUE_AUTOCOMPLETE_MIN_QUERY_LENGTH) {
        return c.json({ suggestions: [] });
      }

      try {
        const suggestions = await fetchVenueSuggestions({
          query: cleaned,
          maxResults: VENUE_AUTOCOMPLETE_MAX_RESULTS,
        });
        return c.json({ suggestions });
      } catch (err) {
        console.error("Venue autocomplete failed:", err);
        raiseHttpError(
          500,
          simpleError(
            "Could not fetch venue suggestions (Google Places API call failed or upstream timed out). Retry safe in 30s; if persistent, this is an upstream/credentials incident.",
          ),
        );
      }
    },
  );
}
