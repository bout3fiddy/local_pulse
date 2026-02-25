import { api } from './client';
import { requireAuthHeaders } from './session';

export interface VenueSuggestion {
  name: string | null;
  address: string;
  label: string;
  place_id: string | null;
  google_maps_uri: string | null;
  provider: string | null;
}

interface VenueAutocompleteResponse {
  suggestions: VenueSuggestion[];
}

export async function fetchVenueSuggestions(query: string): Promise<VenueSuggestion[]> {
  const response = await api.get<VenueAutocompleteResponse>('/venues/autocomplete', {
    headers: requireAuthHeaders(),
    params: { query },
  });

  return response.suggestions;
}
