import type { EventSummary } from '@localpulse/api-contracts';
import { filterEventsByCitySlug } from '@/utils/cityContext';

interface ResolveSourceEventsInput {
  baselineEvents: EventSummary[];
  searchActive: boolean;
  searchResults: EventSummary[];
  cityContextSlug: string | null;
  searchCity: string | null;
}

export function resolveSourceEvents(input: ResolveSourceEventsInput): EventSummary[] {
  if (input.searchActive) {
    return input.searchResults;
  }
  if (!input.cityContextSlug) return input.baselineEvents;
  return filterEventsByCitySlug(input.baselineEvents, input.cityContextSlug);
}
