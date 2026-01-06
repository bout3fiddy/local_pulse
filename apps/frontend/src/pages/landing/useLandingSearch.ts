import { createEffect, createMemo, createSignal } from 'solid-js';
import type { Accessor } from 'solid-js';
import { searchEvents } from '@/lib/api';
import type { EventSummary } from '@/types/event';
import {
  SEARCH_INPUT_ID,
  SEARCH_ERROR_MESSAGE,
  SEARCH_QUERY_MIN_LENGTH,
  SEARCH_RESULTS_ANIMATION_DURATION_MS,
  SEARCH_RESULTS_LIMIT,
} from './searchConstants';
import { submitSearchTelemetry } from '@/lib/telemetry';
import type { ConsentPreferences } from '@/lib/consent';

interface UseLandingSearchOptions {
  consent: Accessor<ConsentPreferences | null>;
}

export interface LandingSearchState {
  searchFocus: () => boolean;
  searchActive: () => boolean;
  searchQuery: () => string;
  searchResults: () => EventSummary[];
  searchLoading: () => boolean;
  searchAnimating: () => boolean;
  searchError: () => string | null;
  searchReady: () => boolean;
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
  const [searchResults, setSearchResults] = createSignal<EventSummary[]>([]);
  const [searchLoading, setSearchLoading] = createSignal(false);
  const [searchAnimating, setSearchAnimating] = createSignal(false);
  const [searchError, setSearchError] = createSignal<string | null>(null);
  const [searchRetryNonce, setSearchRetryNonce] = createSignal(0);
  let searchAnimationTimeout: ReturnType<typeof setTimeout> | null = null;

  let searchRequestId = 0;
  const focusSearchInput = () => {
    if (typeof document === 'undefined') {
      return;
    }

    const input = document.getElementById(SEARCH_INPUT_ID);
    if (input instanceof HTMLInputElement) {
      input.focus();
    }
  };

  const resetSearchState = () => {
    searchRequestId += 1;
    setSearchQuery('');
    setSearchResults([]);
    setSearchError(null);
    setSearchLoading(false);
    setSearchActive(false);
    setSearchAnimating(false);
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
  const searchReady = createMemo(
    () => normalizedSearchQuery().length >= SEARCH_QUERY_MIN_LENGTH
  );
  const focusOnOpen = () => {
    if (!searchFocus()) return;
    if (typeof queueMicrotask === 'function') {
      queueMicrotask(() => focusSearchInput());
      return;
    }
    setTimeout(() => focusSearchInput(), 0);
  };

  const performSearch = async (query: string) => {
    searchRequestId += 1;
    const requestId = searchRequestId;
    setSearchLoading(true);
    setSearchError(null);
    if (searchAnimationTimeout) {
      clearTimeout(searchAnimationTimeout);
      searchAnimationTimeout = null;
    }

    try {
      const response = await searchEvents({ query, limit: SEARCH_RESULTS_LIMIT });
      if (requestId !== searchRequestId) return;
      const results = response.events ?? [];
      setSearchResults(results);
      setSearchAnimating(true);
      searchAnimationTimeout = setTimeout(() => {
        setSearchAnimating(false);
        searchAnimationTimeout = null;
      }, SEARCH_RESULTS_ANIMATION_DURATION_MS);
      void submitSearchTelemetry(
        {
          query,
          resultsCount: results.length,
          status: 'success',
        },
        options.consent()
      );
    } catch (err) {
      if (requestId !== searchRequestId) return;

      const message = err instanceof Error ? err.message : SEARCH_ERROR_MESSAGE;
      setSearchError(SEARCH_ERROR_MESSAGE);
      void submitSearchTelemetry(
        {
          query,
          resultsCount: 0,
          status: 'error',
          errorMessage: message,
        },
        options.consent()
      );
    } finally {
      if (requestId === searchRequestId) {
        setSearchLoading(false);
      }
    }
  };

  const handleSearchSubmit = async () => {
    if (!searchReady()) return;
    const query = normalizedSearchQuery();
    setSearchActive(true);
    setSearchFocus(false);

    void performSearch(query);
  };

  const handleSearchRetryInternal = () => {
    const query = normalizedSearchQuery();
    if (!searchReady()) return;
    void performSearch(query);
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

  return {
    searchFocus,
    searchActive,
    searchQuery,
    searchResults,
    searchLoading,
    searchAnimating,
    searchError,
    searchReady,
    handleSearchOpen,
    handleSearchClose,
    handleSearchInput,
    handleSearchClear,
    handleSearchSubmit,
    handleSearchRetry,
    setSearchFocus,
  };
}
