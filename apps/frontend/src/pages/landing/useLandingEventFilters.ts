import { createMemo, type Accessor } from 'solid-js';
import type { EventSummary } from '@/types/event';
import { PAST_EVENTS_TAB, type EventTypeTab, type FilterTab } from '@/components/EventFilterTabs';
import { filterPastEvents, formatEventType, isEventPast } from '@/utils/event';
import { resolveSourceEvents } from './sourceEvents';

interface UseLandingEventFiltersOptions {
  baselineEvents: Accessor<EventSummary[]>;
  searchActive: Accessor<boolean>;
  searchResults: Accessor<EventSummary[]>;
  cityContextSlug: Accessor<string | null>;
  searchCity: Accessor<string | null>;
  activeTab: Accessor<FilterTab>;
  likedPosterIds: Accessor<Set<string>>;
  maxEventTypeTabs: number;
}

function buildEventTypeTabs(events: EventSummary[], limit: number): EventTypeTab[] {
  const counts = new Map<string, number>();
  for (const event of events) {
    if (event.event_type) {
      counts.set(event.event_type, (counts.get(event.event_type) || 0) + 1);
    }
  }

  return [...counts.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, limit)
    .map(([type]) => ({
      type,
      label: formatEventType(type) ?? type,
    }));
}

export function useLandingEventFilters(options: UseLandingEventFiltersOptions) {
  const sourceEvents = createMemo(() =>
    resolveSourceEvents({
      baselineEvents: options.baselineEvents(),
      searchActive: options.searchActive(),
      searchResults: options.searchResults(),
      cityContextSlug: options.cityContextSlug(),
      searchCity: options.searchCity(),
    })
  );

  const nonPastEvents = createMemo(() =>
    sourceEvents().filter((event) => !isEventPast(event))
  );

  const pastEvents = createMemo(() => filterPastEvents(sourceEvents()));

  const topEventTypeTabs = createMemo((): EventTypeTab[] =>
    buildEventTypeTabs(nonPastEvents(), options.maxEventTypeTabs)
  );

  const visibleEvents = createMemo(() => {
    const tab = options.activeTab();

    if (tab === PAST_EVENTS_TAB) {
      return pastEvents();
    }

    if (tab === 'likes') {
      const likedIds = options.likedPosterIds();
      return nonPastEvents().filter((event) => likedIds.has(event.poster_id));
    }

    if (tab !== 'all') {
      return nonPastEvents().filter((event) => event.event_type === tab);
    }

    return nonPastEvents();
  });

  return {
    sourceEvents,
    nonPastEvents,
    pastEvents,
    topEventTypeTabs,
    visibleEvents,
  };
}
