import { createEffect, createMemo, createSignal } from 'solid-js';
import type { Accessor } from 'solid-js';
import { searchEvents } from '@/lib/api';
import { getAccessToken } from '@/stores/auth';
import type { EventSummary } from '@/types/event';
import {
  SEARCH_INPUT_ID,
  SEARCH_ERROR_MESSAGE,
  SEARCH_QUERY_MIN_LENGTH,
  SEARCH_RESULTS_LIMIT,
} from './searchConstants';
import { submitSearchTelemetry } from '@/lib/telemetry';
import type { ConsentPreferences } from '@/lib/consent';
import { requestLocationSnapshot, type LocationSnapshot } from '@/lib/location';

interface UseLandingSearchOptions {
  consent: Accessor<ConsentPreferences | null>;
}

export interface LandingSearchState {
  searchFocus: () => boolean;
  searchActive: () => boolean;
  searchQuery: () => string;
  searchResults: () => EventSummary[];
  searchLoading: () => boolean;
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
  const [searchError, setSearchError] = createSignal<string | null>(null);
  const [searchRetryNonce, setSearchRetryNonce] = createSignal(0);

  let searchRequestId = 0;
  let lastLocation: LocationSnapshot | null = null;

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

  const performSearch = async (query: string, location: LocationSnapshot | null) => {
    searchRequestId += 1;
    const requestId = searchRequestId;
    const hasLocation = location !== null;
    setSearchLoading(true);
    setSearchError(null);
    setSearchResults([]);

    const token = getAccessToken();

    try {
      const response = await searchEvents({ query, limit: SEARCH_RESULTS_LIMIT }, token ?? undefined);
      if (requestId !== searchRequestId) return;
      const results = response.events ?? [];
      setSearchResults(results);
      void submitSearchTelemetry(
        {
          query,
          resultsCount: results.length,
          status: 'success',
        },
        options.consent(),
        hasLocation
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
        options.consent(),
        hasLocation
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

    // Request location (shows browser prompt), then search
    const location = await requestLocationSnapshot();
    lastLocation = location;
    void performSearch(query, location);
  };

  const handleSearchRetryInternal = () => {
    const query = normalizedSearchQuery();
    if (!searchReady()) return;
    void performSearch(query, lastLocation);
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
