import {
  createResource,
  Show,
  createMemo,
  createSignal,
  onMount,
  onCleanup,
  createEffect,
  lazy,
  Suspense,
} from 'solid-js';
import { fetchEvents, searchEvents } from '@/lib/api';
import { fetchEventDetailsBatch } from '@/lib/api/events';
import type { EventsResponse, EventSummary, EventDetail } from '@/types/event';
import PosterGrid, { EmptyState, ErrorState } from '@/components/PosterGrid';
import LoginModal from '@/components/LoginModal';
import UploadModal from '@/components/UploadModal';
import FeaturedCarousel from '@/components/FeaturedCarousel';
import { Footer, Header } from '@/components/layout';
import { useAuth, getAccessToken } from '@/stores/auth';
import {
  createEventSlug,
  updateUrlHash,
  getUrlHash,
  findEventBySlug,
  filterUpcomingEvents,
  pickRandomEvents,
} from '@/utils/event';
import { consumeAuthIntent, setAuthIntent, clearAuthIntent } from '@/utils/authIntent';
import { onPosterPublished } from '@/utils/posterEvents';
import { prefetchEventDetailsBatch } from '@/lib/cache/eventDetails';
import { getNavigatorConnection, shouldPrefetch } from '@/lib/prefetch/network';
import { readEventListCache, writeEventListCache } from '@/lib/cache/eventList';
import { Spinner } from '@/components/ui';
import { ApiError } from '@/lib/api/client';

const INITIAL_PREFETCH_COUNT = 8;
const EVENTS_PAGE_LIMIT = 50;
const GRID_SKELETON_COUNT = 12;
const EVENT_EXPANSION_PREFETCH_IDLE_TIMEOUT_MS = 2000;
const EVENT_EXPANSION_PREFETCH_FALLBACK_DELAY_MS = 0;
const FEATURED_EVENTS_COUNT = 10;
const SEARCH_DEBOUNCE_MS = 300;
const SEARCH_QUERY_MIN_LENGTH = 2;
const SEARCH_RESULTS_LIMIT = 30;
const SEARCH_EMPTY_MESSAGE = 'No events match your search yet.';

const loadEventExpansion = () => import('@/components/EventExpansion');
const EventExpansion = lazy(loadEventExpansion);

function Landing() {
  const { user } = useAuth();
  const [expandedEvent, setExpandedEvent] = createSignal<EventSummary | null>(null);
  const [showLoginModal, setShowLoginModal] = createSignal(false);
  const [showUploadModal, setShowUploadModal] = createSignal(false);
  const [prefetchedInitialDetails, setPrefetchedInitialDetails] = createSignal(false);
  const [prefetchedExpansionChunk, setPrefetchedExpansionChunk] = createSignal(false);
  const [searchMode, setSearchMode] = createSignal(false);
  const [searchQuery, setSearchQuery] = createSignal('');
  const [debouncedQuery, setDebouncedQuery] = createSignal('');
  const [searchResults, setSearchResults] = createSignal<EventSummary[]>([]);
  const [searchLoading, setSearchLoading] = createSignal(false);
  const [searchError, setSearchError] = createSignal<string | null>(null);
  const [searchRetryNonce, setSearchRetryNonce] = createSignal(0);
  const [featuredDetails, setFeaturedDetails] = createSignal<Record<string, EventDetail> | null>(null);

  const cachedEvents = readEventListCache();

  const [eventsData, { refetch }] = createResource(
    async (): Promise<EventsResponse> => {
      return await fetchEvents({ limit: EVENTS_PAGE_LIMIT });
    },
    {
      initialValue: cachedEvents ?? undefined,
    }
  );

  const events = createMemo(() => eventsData()?.events ?? []);
  const isLoading = createMemo(() => eventsData.loading);
  const error = createMemo(() => eventsData.error);

  const upcomingEvents = createMemo(() => filterUpcomingEvents(events()));
  const featuredEvents = createMemo(() => pickRandomEvents(upcomingEvents(), FEATURED_EVENTS_COUNT));
  const featuredPosterIds = createMemo(() => featuredEvents().map((event) => event.poster_id));

  let featuredRequestId = 0;
  createEffect(() => {
    const posterIds = featuredPosterIds();
    if (posterIds.length === 0) {
      setFeaturedDetails(null);
      return;
    }

    featuredRequestId += 1;
    const requestId = featuredRequestId;
    setFeaturedDetails(null);

    fetchEventDetailsBatch(posterIds)
      .then((details) => {
        if (requestId !== featuredRequestId) return;
        setFeaturedDetails(details);
      })
      .catch(() => {
        if (requestId !== featuredRequestId) return;
        setFeaturedDetails(null);
      });
  });

  const openEventFromHash = (): void => {
    const hash = getUrlHash();
    if (!hash) return;

    const eventsList = events();
    if (eventsList.length === 0) return;

    const event = findEventBySlug(eventsList, hash);
    if (event) {
      setExpandedEvent(event);
    }
  };

  createEffect(() => {
    if (!eventsData.loading && events().length > 0) {
      openEventFromHash();
    }
  });

  createEffect(() => {
    const data = eventsData();
    if (!eventsData.loading && data) {
      writeEventListCache(data);
    }
  });

  createEffect(() => {
    if (prefetchedInitialDetails()) {
      return;
    }

    if (eventsData.loading || events().length === 0) {
      return;
    }

    if (!shouldPrefetch(getNavigatorConnection())) {
      return;
    }

    const posterIds = events()
      .slice(0, INITIAL_PREFETCH_COUNT)
      .map((event) => event.poster_id);

    const schedulePrefetch = () => {
      void prefetchEventDetailsBatch(posterIds);
      setPrefetchedInitialDetails(true);
    };

    if ('requestIdleCallback' in window) {
      window.requestIdleCallback(() => schedulePrefetch());
    } else {
      setTimeout(() => schedulePrefetch(), 0);
    }
  });

  createEffect(() => {
    if (prefetchedExpansionChunk()) {
      return;
    }

    if (eventsData.loading || events().length === 0) {
      return;
    }

    if (!shouldPrefetch(getNavigatorConnection())) {
      return;
    }

    const prefetchChunk = () => {
      void loadEventExpansion().catch(() => {
        // Chunk prefetch failures are non-critical and should not block the UI.
      });
      setPrefetchedExpansionChunk(true);
    };

    if ('requestIdleCallback' in window) {
      window.requestIdleCallback(prefetchChunk, { timeout: EVENT_EXPANSION_PREFETCH_IDLE_TIMEOUT_MS });
    } else {
      setTimeout(prefetchChunk, EVENT_EXPANSION_PREFETCH_FALLBACK_DELAY_MS);
    }
  });

  const handleHashChange = (): void => {
    const hash = getUrlHash();
    if (!hash) {
      setExpandedEvent(null);
    } else {
      openEventFromHash();
    }
  };

  onMount(() => {
    window.addEventListener('hashchange', handleHashChange);
    const cleanupPosterListener = onPosterPublished(() => {
      refetch();
    });

    onCleanup(() => {
      window.removeEventListener('hashchange', handleHashChange);
      cleanupPosterListener();
    });
  });

  const handleEventClick = (event: EventSummary): void => {
    setExpandedEvent(event);
    updateUrlHash(createEventSlug(event));
  };

  const handleCloseExpansion = (): void => {
    setExpandedEvent(null);
    updateUrlHash(null);
  };

  const scrollToEvents = () => {
    document.getElementById('events')?.scrollIntoView({ behavior: 'smooth' });
  };

  const handlePublishClick = () => {
    if (user()) {
      setShowUploadModal(true);
    } else {
      setAuthIntent('upload');
      setShowLoginModal(true);
    }
  };

  const handleLoginModalChange = (open: boolean) => {
    setShowLoginModal(open);
    if (!open && !user()) {
      clearAuthIntent();
    }
  };

  const focusSearchInput = () => {
    const input = document.getElementById('header-search-input');
    if (input instanceof HTMLInputElement) {
      input.focus();
    }
  };

  let searchRequestId = 0;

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
    if (!user()) {
      setAuthIntent('search');
      setShowLoginModal(true);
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
    if (!user() && searchMode()) {
      exitSearchMode();
    }
  });

  createEffect(() => {
    if (!searchMode()) {
      setDebouncedQuery('');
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
          setAuthIntent('search');
          setShowLoginModal(true);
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

  createEffect(() => {
    if (!user()) return;
    const intent = consumeAuthIntent();
    if (intent === 'upload') {
      setShowUploadModal(true);
    }
    if (intent === 'search') {
      setSearchMode(true);
      focusSearchInput();
    }
  });

  const normalizedSearchQuery = createMemo(() => searchQuery().trim());
  const debouncedSearchQuery = createMemo(() => debouncedQuery().trim());
  const searchReady = createMemo(() => debouncedSearchQuery().length >= SEARCH_QUERY_MIN_LENGTH);

  const visibleEvents = createMemo(() => {
    if (searchMode()) {
      return searchReady() ? searchResults() : [];
    }
    return events();
  });

  const gridLoading = createMemo(() => (searchMode() ? searchLoading() : isLoading()));
  const gridErrorMessage = createMemo(() => {
    if (searchMode()) {
      return searchError();
    }
    return error()?.message ?? null;
  });
  const showEmptyState = createMemo(() => {
    if (gridLoading()) return false;
    if (searchMode()) {
      return searchReady() && visibleEvents().length === 0;
    }
    return visibleEvents().length === 0;
  });
  const showSearchPlaceholder = createMemo(
    () => searchMode() && normalizedSearchQuery().length < SEARCH_QUERY_MIN_LENGTH
  );

  return (
    <div class={`landing-page ${searchMode() ? 'landing-page--search' : ''}`}>
      <Header
        showSearch
        searchQuery={searchQuery()}
        isSearchMode={searchMode()}
        onSearchFocus={handleSearchFocus}
        onSearchInput={handleSearchInput}
        onSearchClear={handleSearchClear}
      />

      <Show when={searchMode()}>
        <div class="search-backdrop" />
      </Show>

      <main class={`landing-main ${searchMode() ? 'landing-main--search' : ''}`}>
        <Show when={!searchMode()}>
          <section class="landing-hero">
            <div class="hero-bg" />
            <div class="landing-hero-content">
              <h1 class="hero-title">LOCAL PULSE</h1>
              <p class="font-mono text-fg-secondary mb-10 leading-relaxed text-base sm:text-lg max-w-[600px]">
                Discover underground events, hidden venues, and the pulse of your city's creative scene.
              </p>
              <div class="landing-hero-actions">
                <button
                  type="button"
                  onClick={scrollToEvents}
                  class="inline-flex items-center justify-center px-8 py-4 font-mono font-bold uppercase tracking-widest cursor-pointer transition-all duration-300 text-accent-cyan border-2 border-accent-cyan bg-transparent shadow-brutal glow-cyan hover:bg-accent-cyan hover:text-bg-primary hover:translate-x-0.5 hover:translate-y-0.5 hover:shadow-brutal-sm"
                >
                  Explore Events
                </button>
                <button
                  type="button"
                  onClick={handlePublishClick}
                  class="inline-flex items-center justify-center px-8 py-4 font-mono font-bold uppercase tracking-widest cursor-pointer transition-all duration-300 text-accent-yellow border-2 border-accent-yellow bg-transparent shadow-brutal hover:bg-accent-yellow hover:text-bg-primary hover:translate-x-0.5 hover:translate-y-0.5 hover:shadow-brutal-sm"
                >
                  Publish Your Event
                </button>
              </div>
            </div>
          </section>

          <Show when={featuredEvents().length > 0}>
            <FeaturedCarousel
              events={featuredEvents()}
              details={featuredDetails()}
              onEventClick={handleEventClick}
            />
          </Show>
        </Show>

        <section id="events" class="landing-events">
          <div
            class={`landing-events-inner ${searchMode() ? 'landing-events-inner--search landing-search-results' : ''}`}
          >
            <Show
              when={!gridErrorMessage()}
              fallback={(
                <ErrorState
                  error={gridErrorMessage() ?? 'Failed to load events'}
                  onRetry={searchMode() ? handleSearchRetry : refetch}
                />
              )}
            >
              <Show
                when={!showSearchPlaceholder()}
                fallback={<div class="search-placeholder" />}
              >
                <Show
                  when={!showEmptyState()}
                  fallback={<EmptyState message={searchMode() ? SEARCH_EMPTY_MESSAGE : undefined} />}
                >
                  <PosterGrid
                    events={visibleEvents()}
                    loading={gridLoading()}
                    skeletonCount={GRID_SKELETON_COUNT}
                    onEventClick={handleEventClick}
                  />
                </Show>
              </Show>
            </Show>
          </div>
        </section>
      </main>

      <Show when={!searchMode()}>
        <Footer />
      </Show>

      <Show when={expandedEvent()}>
        <Suspense
          fallback={(
            <div class="modal-backdrop">
              <div class="flex items-center justify-center w-full h-full">
                <Spinner size="md" />
              </div>
            </div>
          )}
        >
          <EventExpansion
            event={expandedEvent()!}
            onClose={handleCloseExpansion}
          />
        </Suspense>
      </Show>

      <LoginModal open={showLoginModal()} onOpenChange={handleLoginModalChange} />
      <UploadModal open={showUploadModal()} onOpenChange={setShowUploadModal} />
    </div>
  );
}

export default Landing;
