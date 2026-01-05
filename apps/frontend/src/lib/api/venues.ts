import { api } from './client';
import { buildAuthHeaders } from './auth';
import { getAccessToken } from '@/stores/auth';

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

function requireAccessToken(): string {
  const token = getAccessToken();
  if (!token) {
    throw new Error('Not authenticated');
  }
  return token;
}

export async function fetchVenueSuggestions(query: string): Promise<VenueSuggestion[]> {
  const token = requireAccessToken();
  const response = await api.get<VenueAutocompleteResponse>('/venues/autocomplete', {
    headers: buildAuthHeaders(token),
    params: { query },
  });

  return response.suggestions;
}
