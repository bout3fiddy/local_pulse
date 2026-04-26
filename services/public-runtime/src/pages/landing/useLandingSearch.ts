import { createEffect, createMemo, createResource, createSignal, on } from 'solid-js';
import type { Accessor } from 'solid-js';
import type { EventSummary } from '@localpulse/api-contracts';
import { PAST_EVENTS_TAB, WEEKEND_TAB, type EventTypeTab, type FilterTab } from '@/components/EventFilterTabs';
import { filterPastEvents, formatEventType, isEventPast, isEventWeekend } from '@/utils/event';
import {
  SEARCH_ERROR_MESSAGE,
  SEARCH_RESULTS_ANIMATION_DURATION_MS,
} from './searchConstants';
import { resolveSourceEvents } from './sourceEvents';
import {
  buildSearchRequestKey,
  hasQuickFilters,
  hasSearchableQuery,
  isSearchRequestValid,
  normalizeSearchQuery,
  resolveEffectiveSearchCity,
  runSearchRequest,
  type SearchRequestKey,
  type SearchTimeIntent,
} from './searchCriteria';

// Re-export so existing callers that import `SearchTimeIntent` from this
// module keep working; the canonical home is `./searchCriteria`.
export type { SearchTimeIntent };

interface UseLandingSearchOptions {
  cityOptions?: Accessor<string[]>;
  cityContextCity?: Accessor<string | null>;
}

interface UseLandingEventFiltersOptions {
  baselineEvents: Accessor<EventSummary[]>;
  cityContextSlug: Accessor<string | null>;
  activeTab: Accessor<FilterTab>;
  likedPosterIds: Accessor<Set<string>>;
  maxEventTypeTabs: number;
  /**
   * Past-only feed for the Past tab. Required in production callers
   * (the backend's `/api/events` is upcoming + undated only, so a
   * client-side filter on `sourceEvents` would always be empty).
   * Kept optional to avoid forcing every test fixture to wire it.
   */
  pastEvents?: Accessor<EventSummary[]>;
}

export interface LandingSearchState {
  searchActive: () => boolean;
  searchQuery: () => string;
  searchSubmittedQuery: () => string;
  searchResults: () => EventSummary[];
  searchLoading: () => boolean;
  searchAnimating: () => boolean;
  searchError: () => string | null;
  searchReady: () => boolean;
  searchTimeIntent: () => SearchTimeIntent | null;
  handleSearchTimeIntentChange: (intent: SearchTimeIntent | null) => void;
  searchCity: () => string | null;
  searchCityOptions: () => string[];
  handleSearchCityChange: (city: string | null) => void;
  handleSearchInput: (value: string) => void;
  handleSearchClear: () => void;
  handleSearchSubmit: () => void;
  handleSearchRetry: () => void;
}

export interface LandingEventFiltersState {
  sourceEvents: () => EventSummary[];
  nonPastEvents: () => EventSummary[];
  pastEvents: () => EventSummary[];
  topEventTypeTabs: () => EventTypeTab[];
  visibleEvents: () => EventSummary[];
}

export function useLandingSearch(options: UseLandingSearchOptions): LandingSearchState {
  const [searchActive, setSearchActive] = createSignal(false);
  const [searchQuery, setSearchQuery] = createSignal('');
  // The last query that was actually submitted and used to fetch the current result set.
  // This decouples the editable input value from the "active" query so results/count don't
  // temporarily mismatch while the user is typing a new search.
  const [searchSubmittedQuery, setSearchSubmittedQuery] = createSignal('');
  const [searchResults, setSearchResults] = createSignal<EventSummary[]>([]);
  const [searchLoading, setSearchLoading] = createSignal(false);
  const [searchAnimating, setSearchAnimating] = createSignal(false);
  const [searchError, setSearchError] = createSignal<string | null>(null);
  const [searchTimeIntent, setSearchTimeIntent] = createSignal<SearchTimeIntent | null>(null);
  const [searchCity, setSearchCity] = createSignal<string | null>(null);
  const [searchRetryNonce, setSearchRetryNonce] = createSignal(0);
  const [searchKey, setSearchKey] = createSignal<SearchRequestKey | null>(null);
  let searchAnimationTimeout: ReturnType<typeof setTimeout> | null = null;

  const clearSearchAnimation = (): void => {
    if (searchAnimationTimeout) {
      clearTimeout(searchAnimationTimeout);
      searchAnimationTimeout = null;
    }
  };

  const startSearchAnimation = (): void => {
    clearSearchAnimation();
    setSearchAnimating(true);
    searchAnimationTimeout = setTimeout(() => {
      setSearchAnimating(false);
      searchAnimationTimeout = null;
    }, SEARCH_RESULTS_ANIMATION_DURATION_MS);
  };

  const normalizedSearchQuery = createMemo(() => normalizeSearchQuery(searchQuery()));
  const searchCityOptions = createMemo(() => options.cityOptions?.() ?? []);
  const hasQuickFilterSelection = createMemo(() =>
    hasQuickFilters(searchTimeIntent(), searchCity())
  );
  const searchReady = createMemo(() =>
    hasSearchableQuery(normalizedSearchQuery()) || hasQuickFilterSelection()
  );

  const resolveCityForSearch = (explicitCity: string | null): string | null => {
    return resolveEffectiveSearchCity(explicitCity, options.cityContextCity?.() ?? null);
  };

  const clearActiveSearchResults = (): void => {
    setSearchSubmittedQuery('');
    setSearchResults([]);
    setSearchError(null);
    setSearchLoading(false);
    setSearchActive(false);
    setSearchAnimating(false);
    setSearchKey(null);
    clearSearchAnimation();
  };

  const resetSearchState = (): void => {
    setSearchQuery('');
    setSearchTimeIntent(null);
    setSearchCity(null);
    clearActiveSearchResults();
  };

  const triggerSearch = (query: string): void => {
    setSearchSubmittedQuery(query);
    setSearchLoading(true);
    setSearchError(null);
    clearSearchAnimation();
    setSearchAnimating(false);
    setSearchKey((previousKey) =>
      buildSearchRequestKey({
        query,
        previousNonce: previousKey?.nonce ?? 0,
        timeIntent: searchTimeIntent(),
        city: resolveCityForSearch(searchCity()),
        timezone: searchTimeIntent()
          ? (typeof Intl !== 'undefined'
              ? Intl.DateTimeFormat().resolvedOptions().timeZone || null
              : null)
          : null,
      })
    );
  };

  const [searchResultsResource] = createResource(
    () => searchKey(),
    async (key) => {
      if (!key) return null;
      return await runSearchRequest(key);
    },
    { initialValue: null }
  );

  createEffect(() => {
    const key = searchKey();
    if (!key) return;
    const result = searchResultsResource();
    if (searchResultsResource.loading) return;

    if (result?.error) {
      setSearchError(SEARCH_ERROR_MESSAGE);
      setSearchLoading(false);
      return;
    }

    if (!result || result.nonce !== key.nonce) return;
    setSearchResults(result.results);
    startSearchAnimation();
    setSearchLoading(false);
  });

  const handleSearchInput = (value: string) => {
    setSearchQuery(value);
    setSearchError(null);
  };

  const handleSearchClear = () => {
    resetSearchState();
  };

  const handleSearchRetry = () => {
    setSearchRetryNonce((prev) => prev + 1);
  };

  const handleSearchTimeIntentChange = (intent: SearchTimeIntent | null) => {
    setSearchTimeIntent(intent);
    if (!searchActive()) return;
    const submittedQuery = normalizeSearchQuery(searchSubmittedQuery());
    if (!isSearchRequestValid(submittedQuery, intent, resolveCityForSearch(searchCity()))) {
      clearActiveSearchResults();
      return;
    }
    triggerSearch(submittedQuery);
  };

  const handleSearchCityChange = (city: string | null) => {
    setSearchCity(city);
    if (!searchActive()) return;
    const submittedQuery = normalizeSearchQuery(searchSubmittedQuery());
    if (!isSearchRequestValid(submittedQuery, searchTimeIntent(), resolveCityForSearch(city))) {
      clearActiveSearchResults();
      return;
    }
    triggerSearch(submittedQuery);
  };

  const handleSearchSubmit = () => {
    if (!searchReady()) return;
    const query = normalizedSearchQuery();
    setSearchActive(true);
    triggerSearch(query);
  };

  const handleSearchRetryInternal = (): void => {
    const query = normalizedSearchQuery();
    if (!searchReady()) return;
    triggerSearch(query);
  };

  createEffect(() => {
    const retrySignal = searchRetryNonce();
    if (!retrySignal) return;
    if (!searchActive()) return;
    handleSearchRetryInternal();
  });

  createEffect(
    on(
      () => options.cityContextCity?.() ?? null,
      () => {
        if (!searchActive()) return;
        if (searchCity()) return;
        const submittedQuery = normalizeSearchQuery(searchSubmittedQuery());
        if (
          !isSearchRequestValid(
            submittedQuery,
            searchTimeIntent(),
            resolveCityForSearch(null)
          )
        ) {
          clearActiveSearchResults();
          return;
        }
        triggerSearch(submittedQuery);
      },
      { defer: true }
    )
  );

  return {
    searchActive,
    searchQuery,
    searchSubmittedQuery,
    searchResults,
    searchLoading,
    searchAnimating,
    searchError,
    searchReady,
    searchTimeIntent,
    handleSearchTimeIntentChange,
    searchCity,
    searchCityOptions,
    handleSearchCityChange,
    handleSearchInput,
    handleSearchClear,
    handleSearchSubmit,
    handleSearchRetry,
  };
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

export function useLandingEventFilters(
  search: LandingSearchState,
  options: UseLandingEventFiltersOptions
): LandingEventFiltersState {
  const sourceEvents = createMemo(() =>
    resolveSourceEvents({
      baselineEvents: options.baselineEvents(),
      searchActive: search.searchActive(),
      searchResults: search.searchResults(),
      cityContextSlug: options.cityContextSlug(),
      searchCity: search.searchCity(),
    })
  );

  const nonPastEvents = createMemo(() =>
    sourceEvents().filter((event) => !isEventPast(event))
  );

  // Past tab: derive from search results when a search is active
  // (those still mix past + future), otherwise read the dedicated
  // /api/events/past resource the caller wires in.
  const pastEvents = createMemo(() => {
    if (search.searchActive()) return filterPastEvents(sourceEvents());
    return options.pastEvents?.() ?? filterPastEvents(sourceEvents());
  });

  const topEventTypeTabs = createMemo((): EventTypeTab[] =>
    buildEventTypeTabs(nonPastEvents(), options.maxEventTypeTabs)
  );

  const visibleEvents = createMemo(() => {
    const tab = options.activeTab();
    let nextVisibleEvents: EventSummary[];

    if (tab === PAST_EVENTS_TAB) {
      nextVisibleEvents = pastEvents();
    } else if (tab === WEEKEND_TAB) {
      nextVisibleEvents = nonPastEvents().filter((event) => isEventWeekend(event));
    } else if (tab === 'likes') {
      const likedIds = options.likedPosterIds();
      nextVisibleEvents = nonPastEvents().filter((event) => likedIds.has(event.poster_id));
    } else if (tab.startsWith('city:')) {
      // City filter applied at API level; show all non-past results
      nextVisibleEvents = nonPastEvents();
    } else if (tab !== 'all') {
      nextVisibleEvents = nonPastEvents().filter((event) => event.event_type === tab);
    } else {
      nextVisibleEvents = nonPastEvents();
    }

    return nextVisibleEvents;
  });

  return {
    sourceEvents,
    nonPastEvents,
    pastEvents,
    topEventTypeTabs,
    visibleEvents,
  };
}
