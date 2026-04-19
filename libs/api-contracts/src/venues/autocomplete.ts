/**
 * Venue autocomplete — `GET /api/venues/autocomplete?query=...`.
 */
import { z } from "zod";

export const VenueSuggestionSchema = z.object({
  name: z.string().nullable(),
  address: z.string(),
  label: z.string(),
  place_id: z.string().nullable(),
  google_maps_uri: z.string().nullable(),
  provider: z.string().nullable(),
});

export type VenueSuggestion = z.infer<typeof VenueSuggestionSchema>;

export const VenueAutocompleteResponseSchema = z.object({
  suggestions: z.array(VenueSuggestionSchema),
});

export type VenueAutocompleteResponse = z.infer<typeof VenueAutocompleteResponseSchema>;
