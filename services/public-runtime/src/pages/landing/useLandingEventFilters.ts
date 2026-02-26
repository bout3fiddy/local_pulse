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
  featuredPosterIds?: Accessor<Set<string>>;
  excludeFeaturedPosterIds?: Accessor<boolean>;
  maxEventTypeTabs: number;
}

const EMPTY_POSTER_ID_SET = new Set<string>();
const PAGINATION_VISIBILITY_THRESHOLD = 20;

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
    let nextVisibleEvents: EventSummary[];

    if (tab === PAST_EVENTS_TAB) {
      nextVisibleEvents = pastEvents();
    } else if (tab === 'likes') {
      const likedIds = options.likedPosterIds();
      nextVisibleEvents = nonPastEvents().filter((event) => likedIds.has(event.poster_id));
    } else if (tab !== 'all') {
      nextVisibleEvents = nonPastEvents().filter((event) => event.event_type === tab);
    } else {
      nextVisibleEvents = nonPastEvents();
    }

    if (!options.excludeFeaturedPosterIds?.()) {
      return nextVisibleEvents;
    }

    const featuredPosterIds = options.featuredPosterIds?.() ?? EMPTY_POSTER_ID_SET;
    if (featuredPosterIds.size === 0) {
      return nextVisibleEvents;
    }

    const dedupedEvents = nextVisibleEvents.filter(
      (event) => !featuredPosterIds.has(event.poster_id)
    );

    // Never allow featured dedupe to erase a filtered tab/city slice completely.
    // In those cases, showing featured events in the grid is preferable to a false empty state.
    if (nextVisibleEvents.length > 0 && dedupedEvents.length === 0) {
      return nextVisibleEvents;
    }

    // Keep pagination visible when the original list paginates and deduping would collapse it
    // into a single page at common viewport capacities.
    if (
      nextVisibleEvents.length > PAGINATION_VISIBILITY_THRESHOLD &&
      dedupedEvents.length <= PAGINATION_VISIBILITY_THRESHOLD
    ) {
      return nextVisibleEvents;
    }

    return dedupedEvents;
  });

  return {
    sourceEvents,
    nonPastEvents,
    pastEvents,
    topEventTypeTabs,
    visibleEvents,
  };
}
