import { createEffect, createMemo, createResource, createSignal } from 'solid-js';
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
  searchSubmittedQuery: () => string;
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
  // The last query that was actually submitted and used to fetch the current result set.
  // This decouples the editable input value from the "active" query so results/count don't
  // temporarily mismatch while the user is typing a new search.
  const [searchSubmittedQuery, setSearchSubmittedQuery] = createSignal('');
  const [searchResults, setSearchResults] = createSignal<EventSummary[]>([]);
  const [searchLoading, setSearchLoading] = createSignal(false);
  const [searchAnimating, setSearchAnimating] = createSignal(false);
  const [searchError, setSearchError] = createSignal<string | null>(null);
  const [searchRetryNonce, setSearchRetryNonce] = createSignal(0);
  const [searchKey, setSearchKey] = createSignal<{ query: string; nonce: number } | null>(null);
  let searchAnimationTimeout: ReturnType<typeof setTimeout> | null = null;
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
    setSearchQuery('');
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
    }));
  };

  const [searchResultsResource] = createResource(
    () => searchKey(),
    async (key) => {
      if (!key) return null;
      try {
        const response = await searchEvents({ query: key.query, limit: SEARCH_RESULTS_LIMIT });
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
      void submitSearchTelemetry(
        {
          query: key.query,
          resultsCount: 0,
          status: 'error',
          errorMessage: message,
        },
        options.consent()
      );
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
    void submitSearchTelemetry(
      {
        query: result.query,
        resultsCount: result.results.length,
        status: 'success',
      },
      options.consent()
    );
  });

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
    handleSearchOpen,
    handleSearchClose,
    handleSearchInput,
    handleSearchClear,
    handleSearchSubmit,
    handleSearchRetry,
    setSearchFocus,
  };
}
