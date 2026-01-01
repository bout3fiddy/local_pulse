import { createEffect, createMemo, createSignal, onCleanup } from 'solid-js';
import type { Accessor } from 'solid-js';
import { searchEvents } from '@/lib/api';
import { ApiError } from '@/lib/api/client';
import { getAccessToken } from '@/stores/auth';
import type { EventSummary } from '@/types/event';

const SEARCH_DEBOUNCE_MS = 300;
const SEARCH_QUERY_MIN_LENGTH = 2;
const SEARCH_RESULTS_LIMIT = 30;

export const SEARCH_EMPTY_MESSAGE = 'No events match your search yet.';

interface UseLandingSearchOptions {
  user: Accessor<unknown | null>;
  onRequireAuth: () => void;
}

export interface LandingSearchState {
  searchMode: () => boolean;
  searchQuery: () => string;
  searchResults: () => EventSummary[];
  searchLoading: () => boolean;
  searchError: () => string | null;
  searchReady: () => boolean;
  showSearchPlaceholder: () => boolean;
  handleSearchFocus: () => void;
  handleSearchInput: (value: string) => void;
  handleSearchClear: () => void;
  handleSearchRetry: () => void;
  exitSearchMode: () => void;
  activateSearchMode: () => void;
}

export function useLandingSearch(options: UseLandingSearchOptions): LandingSearchState {
  const [searchMode, setSearchMode] = createSignal(false);
  const [searchQuery, setSearchQuery] = createSignal('');
  const [debouncedQuery, setDebouncedQuery] = createSignal('');
  const [searchResults, setSearchResults] = createSignal<EventSummary[]>([]);
  const [searchLoading, setSearchLoading] = createSignal(false);
  const [searchError, setSearchError] = createSignal<string | null>(null);
  const [searchRetryNonce, setSearchRetryNonce] = createSignal(0);

  let searchRequestId = 0;

  const focusSearchInput = () => {
    if (typeof document === 'undefined') {
      return;
    }

    const input = document.getElementById('header-search-input');
    if (input instanceof HTMLInputElement) {
      input.focus();
    }
  };

  const resetSearchState = () => {
    searchRequestId += 1;
    setSearchQuery('');
    setDebouncedQuery('');
    setSearchResults([]);
    setSearchError(null);
    setSearchLoading(false);
  };

  const exitSearchMode = () => {
    if (!searchMode()) return;
    setSearchMode(false);
    resetSearchState();
  };

  const activateSearchMode = () => {
    if (!options.user()) {
      options.onRequireAuth();
      return;
    }

    if (!searchMode()) {
      setSearchMode(true);
    }
    focusSearchInput();
  };

  const handleSearchFocus = () => {
    activateSearchMode();
  };

  const handleSearchInput = (value: string) => {
    if (!searchMode()) return;
    setSearchQuery(value);
  };

  const handleSearchClear = () => {
    resetSearchState();
  };

  const handleSearchRetry = () => {
    setSearchRetryNonce((prev) => prev + 1);
  };

  createEffect(() => {
    if (!options.user() && searchMode()) {
      exitSearchMode();
    }
  });

  createEffect(() => {
    if (!searchMode()) {
      setDebouncedQuery('');
      return;
    }

    if (typeof window === 'undefined') {
      return;
    }

    const currentQuery = searchQuery();
    const timeoutId = window.setTimeout(() => {
      setDebouncedQuery(currentQuery);
    }, SEARCH_DEBOUNCE_MS);

    onCleanup(() => {
      window.clearTimeout(timeoutId);
    });
  });

  createEffect(() => {
    if (!searchMode()) return;

    const retrySignal = searchRetryNonce();
    void retrySignal;

    const query = debouncedQuery().trim();
    if (query.length < SEARCH_QUERY_MIN_LENGTH) {
      setSearchResults([]);
      setSearchError(null);
      setSearchLoading(false);
      return;
    }

    const token = getAccessToken();
    if (!token) {
      setSearchResults([]);
      setSearchError(null);
      setSearchLoading(false);
      return;
    }

    searchRequestId += 1;
    const requestId = searchRequestId;
    setSearchLoading(true);
    setSearchError(null);

    searchEvents({ query, limit: SEARCH_RESULTS_LIMIT }, token)
      .then((response) => {
        if (requestId !== searchRequestId || !searchMode()) return;
        setSearchResults(response.events ?? []);
      })
      .catch((err) => {
        if (requestId !== searchRequestId || !searchMode()) return;

        if (err instanceof ApiError && err.status === 401) {
          options.onRequireAuth();
          exitSearchMode();
          return;
        }

        const message = err instanceof Error ? err.message : 'Failed to search events.';
        setSearchError(message);
      })
      .finally(() => {
        if (requestId === searchRequestId && searchMode()) {
          setSearchLoading(false);
        }
      });
  });

  createEffect(() => {
    if (!searchMode()) return;

    if (typeof document === 'undefined') {
      return;
    }

    const handleOutsideClick = (event: MouseEvent) => {
      const target = event.target as HTMLElement | null;
      if (!target) return;

      if (target.closest('.header-search')) return;
      if (target.closest('.landing-search-results')) return;
      if (target.closest('.modal-backdrop')) return;

      exitSearchMode();
    };

    const handleKeyDown = (event: KeyboardEvent) => {
      if (event.key === 'Escape') {
        exitSearchMode();
      }
    };

    document.addEventListener('mousedown', handleOutsideClick);
    document.addEventListener('keydown', handleKeyDown);

    onCleanup(() => {
      document.removeEventListener('mousedown', handleOutsideClick);
      document.removeEventListener('keydown', handleKeyDown);
    });
  });

  const normalizedSearchQuery = createMemo(() => searchQuery().trim());
  const debouncedSearchQuery = createMemo(() => debouncedQuery().trim());
  const searchReady = createMemo(
    () => debouncedSearchQuery().length >= SEARCH_QUERY_MIN_LENGTH
  );
  const showSearchPlaceholder = createMemo(
    () => searchMode() && normalizedSearchQuery().length < SEARCH_QUERY_MIN_LENGTH
  );

  return {
    searchMode,
    searchQuery,
    searchResults,
    searchLoading,
    searchError,
    searchReady,
    showSearchPlaceholder,
    handleSearchFocus,
    handleSearchInput,
    handleSearchClear,
    handleSearchRetry,
    exitSearchMode,
    activateSearchMode,
  };
}
