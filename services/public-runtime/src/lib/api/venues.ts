import {
  API_PATHS,
  type VenueAutocompleteResponse,
  type VenueSuggestion,
} from '@localpulse/api-contracts';
import { api } from './client';
import { requireAuthHeaders } from './session';

export type { VenueSuggestion };

export async function fetchVenueSuggestions(query: string): Promise<VenueSuggestion[]> {
  const response = await api.get<VenueAutocompleteResponse>(API_PATHS.venues.autocomplete, {
    headers: requireAuthHeaders(),
    params: { query },
  });

  return response.suggestions;
}
