import { createEffect, createMemo, createResource, createSignal, on } from 'solid-js';
import type { Accessor } from 'solid-js';
import { searchEvents } from '@/lib/api';
import type { EventSummary } from '@/types/event';
import type { SearchTimeIntent } from '@/components/SearchIntentChips';
import {
  SEARCH_ERROR_MESSAGE,
  SEARCH_QUERY_MIN_LENGTH,
  SEARCH_RESULTS_ANIMATION_DURATION_MS,
  SEARCH_RESULTS_LIMIT,
} from './searchConstants';
import { submitSearchTelemetry } from '@/lib/telemetry';
import type { ConsentPreferences } from '@/lib/consent';
import { getSearchFieldId } from '@/components/search/constants';

interface UseLandingSearchOptions {
  consent: Accessor<ConsentPreferences | null>;
  cityOptions?: Accessor<string[]>;
  cityContextCity?: Accessor<string | null>;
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
  const [searchKey, setSearchKey] = createSignal<{
    query: string;
    nonce: number;
    timeIntent: SearchTimeIntent | null;
    city: string | null;
    timezone: string | null;
  } | null>(null);
  let searchAnimationTimeout: ReturnType<typeof setTimeout> | null = null;
  const focusSearchInput = () => {
    if (typeof document === 'undefined') {
      return;
    }

    const input = document.getElementById(getSearchFieldId('modal'));
    if (input instanceof HTMLInputElement) {
      input.focus();
    }
  };

  const resetSearchState = () => {
    setSearchQuery('');
    setSearchSubmittedQuery('');
    setSearchResults([]);
    setSearchError(null);
    setSearchLoading(false);
    setSearchActive(false);
    setSearchAnimating(false);
    setSearchTimeIntent(null);
    setSearchCity(null);
    setSearchKey(null);
    if (searchAnimationTimeout) {
      clearTimeout(searchAnimationTimeout);
      searchAnimationTimeout = null;
    }
  };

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

  const normalizedSearchQuery = createMemo(() => searchQuery().trim());
  const searchCityOptions = createMemo(() => options.cityOptions?.() ?? []);
  const hasQuickFilters = createMemo(() => Boolean(searchTimeIntent() || searchCity()));
  const searchReady = createMemo(() => {
    if (normalizedSearchQuery().length >= SEARCH_QUERY_MIN_LENGTH) return true;
    return hasQuickFilters();
  });
  const resolveClientTimezone = () => {
    if (typeof Intl === 'undefined') return null;
    return Intl.DateTimeFormat().resolvedOptions().timeZone || null;
  };
  const resolveEffectiveSearchCity = (explicitCity: string | null): string | null => {
    const normalizedExplicitCity = explicitCity?.trim() ?? '';
    if (normalizedExplicitCity) return normalizedExplicitCity;
    const normalizedContextCity = options.cityContextCity?.()?.trim() ?? '';
    return normalizedContextCity || null;
  };
  const focusOnOpen = () => {
    if (!searchFocus()) return;
    if (typeof queueMicrotask === 'function') {
      queueMicrotask(() => focusSearchInput());
      return;
    }
    setTimeout(() => focusSearchInput(), 0);
  };

  const triggerSearch = (query: string) => {
    setSearchSubmittedQuery(query);
    setSearchLoading(true);
    setSearchError(null);
    if (searchAnimationTimeout) {
      clearTimeout(searchAnimationTimeout);
      searchAnimationTimeout = null;
    }
    setSearchAnimating(false);
    setSearchKey((prev) => ({
      query,
      nonce: (prev?.nonce ?? 0) + 1,
      timeIntent: searchTimeIntent(),
      city: resolveEffectiveSearchCity(searchCity()),
      timezone: searchTimeIntent() ? resolveClientTimezone() : null,
    }));
  };

  const isValidSearchRequest = (
    query: string,
    timeIntent: SearchTimeIntent | null,
    city: string | null
  ) => {
    const normalizedQuery = query.trim();
    if (normalizedQuery.length >= SEARCH_QUERY_MIN_LENGTH) return true;
    return Boolean(timeIntent || (city && city.trim()));
  };

  const clearActiveSearchResults = () => {
    setSearchSubmittedQuery('');
    setSearchResults([]);
    setSearchError(null);
    setSearchLoading(false);
    setSearchActive(false);
    setSearchAnimating(false);
    setSearchKey(null);
    if (searchAnimationTimeout) {
      clearTimeout(searchAnimationTimeout);
      searchAnimationTimeout = null;
    }
  };

  const [searchResultsResource] = createResource(
    () => searchKey(),
    async (key) => {
      if (!key) return null;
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
      if (key.query.trim().length >= SEARCH_QUERY_MIN_LENGTH) {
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
    setSearchAnimating(true);
    searchAnimationTimeout = setTimeout(() => {
      setSearchAnimating(false);
      searchAnimationTimeout = null;
    }, SEARCH_RESULTS_ANIMATION_DURATION_MS);
    setSearchLoading(false);
    if (result.query.trim().length >= SEARCH_QUERY_MIN_LENGTH) {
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

  const handleSearchTimeIntentChange = (intent: SearchTimeIntent | null) => {
    setSearchTimeIntent(intent);
    if (!searchActive()) return;
    const submittedQuery = searchSubmittedQuery().trim();
    if (!isValidSearchRequest(submittedQuery, intent, resolveEffectiveSearchCity(searchCity()))) {
      clearActiveSearchResults();
      return;
    }
    triggerSearch(submittedQuery);
  };

  const handleSearchCityChange = (city: string | null) => {
    setSearchCity(city);
    if (!searchActive()) return;
    const submittedQuery = searchSubmittedQuery().trim();
    if (!isValidSearchRequest(submittedQuery, searchTimeIntent(), resolveEffectiveSearchCity(city))) {
      clearActiveSearchResults();
      return;
    }
    triggerSearch(submittedQuery);
  };

  const handleSearchSubmit = async () => {
    if (!searchReady()) return;
    const query = normalizedSearchQuery();
    setSearchActive(true);
    setSearchFocus(false);
    triggerSearch(query);
  };

  const handleSearchRetryInternal = () => {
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
    focusOnOpen();
  });

  createEffect(
    on(
      () => options.cityContextCity?.() ?? null,
      () => {
        if (!searchActive()) return;
        if (searchCity()) return;
        const submittedQuery = searchSubmittedQuery().trim();
        if (
          !isValidSearchRequest(
            submittedQuery,
            searchTimeIntent(),
            resolveEffectiveSearchCity(null)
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
