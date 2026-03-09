import { createEffect, createMemo, createResource, createSignal, on } from 'solid-js';
import type { Accessor } from 'solid-js';
import { searchEvents } from '@/lib/api';
import type { EventSummary } from '@/types/event';
import type { SearchTimeIntent } from '@/components/SearchIntentChips';
import { PAST_EVENTS_TAB, type EventTypeTab, type FilterTab } from '@/components/EventFilterTabs';
import { filterPastEvents, formatEventType, isEventPast } from '@/utils/event';
import {
  SEARCH_ERROR_MESSAGE,
  SEARCH_QUERY_MIN_LENGTH,
  SEARCH_RESULTS_ANIMATION_DURATION_MS,
  SEARCH_RESULTS_LIMIT,
} from './searchConstants';
import { resolveSourceEvents } from './sourceEvents';
import { submitSearchTelemetry } from '@/lib/telemetry';
import type { ConsentPreferences } from '@/lib/consent';
import { getSearchFieldId } from '@/components/search/constants';

interface UseLandingSearchOptions {
  consent: Accessor<ConsentPreferences | null>;
  cityOptions?: Accessor<string[]>;
  cityContextCity?: Accessor<string | null>;
}

interface UseLandingEventFiltersOptions {
  baselineEvents: Accessor<EventSummary[]>;
  cityContextSlug: Accessor<string | null>;
  activeTab: Accessor<FilterTab>;
  likedPosterIds: Accessor<Set<string>>;
  featuredPosterIds?: Accessor<Set<string>>;
  excludeFeaturedPosterIds?: Accessor<boolean>;
  maxEventTypeTabs: number;
}

export interface LandingSearchState {
  searchFocus: () => boolean;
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
  handleSearchOpen: () => void;
  handleSearchClose: () => void;
  handleSearchInput: (value: string) => void;
  handleSearchClear: () => void;
  handleSearchSubmit: () => void;
  handleSearchRetry: () => void;
  setSearchFocus: (open: boolean) => void;
}

export interface LandingEventFiltersState {
  sourceEvents: () => EventSummary[];
  nonPastEvents: () => EventSummary[];
  pastEvents: () => EventSummary[];
  topEventTypeTabs: () => EventTypeTab[];
  visibleEvents: () => EventSummary[];
}

interface SearchRequestKey {
  query: string;
  nonce: number;
  timeIntent: SearchTimeIntent | null;
  city: string | null;
  timezone: string | null;
}

interface SearchResourceResult {
  query: string;
  results: EventSummary[];
  nonce: number;
  error: Error | null;
}

function normalizeSearchQuery(query: string): string {
  return query.trim();
}

function hasSearchableQuery(query: string): boolean {
  return normalizeSearchQuery(query).length >= SEARCH_QUERY_MIN_LENGTH;
}

function hasQuickFilters(timeIntent: SearchTimeIntent | null, city: string | null): boolean {
  return Boolean(timeIntent || city);
}

function isSearchRequestValid(
  query: string,
  timeIntent: SearchTimeIntent | null,
  city: string | null
): boolean {
  if (hasSearchableQuery(query)) return true;
  return Boolean(timeIntent || (city && normalizeSearchQuery(city)));
}

function resolveEffectiveSearchCity(
  explicitCity: string | null,
  cityContextCity: string | null
): string | null {
  const normalizedExplicitCity = normalizeSearchQuery(explicitCity ?? '');
  if (normalizedExplicitCity) return normalizedExplicitCity;
  const normalizedContextCity = normalizeSearchQuery(cityContextCity ?? '');
  return normalizedContextCity || null;
}

function buildSearchRequestKey(params: {
  query: string;
  previousNonce: number;
  timeIntent: SearchTimeIntent | null;
  city: string | null;
  timezone: string | null;
}): SearchRequestKey {
  return {
    query: params.query,
    nonce: params.previousNonce + 1,
    timeIntent: params.timeIntent,
    city: params.city,
    timezone: params.timezone,
  };
}

async function runSearchRequest(key: SearchRequestKey): Promise<SearchResourceResult> {
  try {
    const response = await searchEvents({
      query: key.query,
      limit: SEARCH_RESULTS_LIMIT,
      time_intent: key.timeIntent ?? undefined,
      city: key.city ?? undefined,
      timezone: key.timezone ?? undefined,
    });
    return { query: key.query, results: response.events ?? [], nonce: key.nonce, error: null };
  } catch (err) {
    return {
      query: key.query,
      results: [],
      nonce: key.nonce,
      error: err instanceof Error ? err : new Error(SEARCH_ERROR_MESSAGE),
    };
  }
}

function focusSearchInput(): void {
  if (typeof document === 'undefined') {
    return;
  }

  const input = document.getElementById(getSearchFieldId('modal'));
  if (input instanceof HTMLInputElement) {
    input.focus();
  }
}

function focusSearchInputSoon(): void {
  if (typeof queueMicrotask === 'function') {
    queueMicrotask(() => focusSearchInput());
    return;
  }
  setTimeout(() => focusSearchInput(), 0);
}

export function useLandingSearch(options: UseLandingSearchOptions): LandingSearchState {
  const [searchFocus, setSearchFocus] = createSignal(false);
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
      const message = result.error instanceof Error ? result.error.message : SEARCH_ERROR_MESSAGE;
      setSearchError(SEARCH_ERROR_MESSAGE);
      setSearchLoading(false);
      if (hasSearchableQuery(key.query)) {
        void submitSearchTelemetry(
          {
            query: key.query,
            resultsCount: 0,
            status: 'error',
            errorMessage: message,
          },
          options.consent()
        );
      }
      return;
    }

    if (!result || result.nonce !== key.nonce) return;
    setSearchResults(result.results);
    startSearchAnimation();
    setSearchLoading(false);
    if (hasSearchableQuery(result.query)) {
      void submitSearchTelemetry(
        {
          query: result.query,
          resultsCount: result.results.length,
          status: 'success',
        },
        options.consent()
      );
    }
  });

  const handleSearchOpen = () => {
    setSearchFocus(true);
  };

  const handleSearchClose = () => {
    setSearchFocus(false);
  };

  const handleSearchInput = (value: string) => {
    setSearchQuery(value);
    setSearchError(null);
  };

  const handleSearchClear = () => {
    resetSearchState();
    if (searchFocus()) {
      focusSearchInput();
    }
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
    setSearchFocus(false);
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

  createEffect(() => {
    if (!searchFocus()) return;
    focusSearchInputSoon();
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
    searchFocus,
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
    handleSearchOpen,
    handleSearchClose,
    handleSearchInput,
    handleSearchClear,
    handleSearchSubmit,
    handleSearchRetry,
    setSearchFocus,
  };
}

// --- Event filters (inlined from useLandingEventFilters) ---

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
