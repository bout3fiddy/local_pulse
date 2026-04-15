import { fetchVenueSuggestions, type VenueSuggestion } from "@/lib/api";
import type { AutocompleteSuggestion } from "@/components/ui";

export function buildVenueSuggestion(s: VenueSuggestion): AutocompleteSuggestion {
  const name = s.name?.trim() ?? "";
  const address = s.address?.trim() ?? "";
  const title = name || address || s.label;
  const subtitle = name && address ? address : undefined;
  return {
    value: name || address || s.label,
    title,
    subtitle,
    placeId: s.place_id ?? undefined,
    mapsUrl: s.google_maps_uri ?? undefined,
  };
}

export async function fetchVenueAutocompleteSuggestions(query: string): Promise<AutocompleteSuggestion[]> {
  try {
    const results = await fetchVenueSuggestions(query);
    return results.map(buildVenueSuggestion);
  } catch {
    return [];
  }
}
