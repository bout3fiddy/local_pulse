import type { EventSummary } from '@/types/event';
import { filterEventsByCitySlug } from '@/utils/cityContext';

interface ResolveSourceEventsInput {
  baselineEvents: EventSummary[];
  searchActive: boolean;
  searchResults: EventSummary[];
  cityContextSlug: string | null;
  searchCity: string | null;
}

export function resolveSourceEvents(input: ResolveSourceEventsInput): EventSummary[] {
  const baseEvents = input.searchActive ? input.searchResults : input.baselineEvents;
  if (!input.cityContextSlug) return baseEvents;

  // Explicit search city selection should override browse-level city context.
  if (input.searchActive && input.searchCity) {
    return baseEvents;
  }

  return filterEventsByCitySlug(baseEvents, input.cityContextSlug);
}
