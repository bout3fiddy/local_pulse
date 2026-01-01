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
import { fetchEvents } from '@/lib/api';
import type { EventsResponse, EventSummary } from '@/types/event';
import LoginModal from '@/components/LoginModal';
import UploadModal from '@/components/UploadModal';
import FeaturedCarousel from '@/components/FeaturedCarousel';
import { Footer, Header } from '@/components/layout';
import { useAuth } from '@/stores/auth';
import {
  createEventSlug,
  updateUrlHash,
  getUrlHash,
  findEventBySlug,
} from '@/utils/event';
import { consumeAuthIntent, setAuthIntent, clearAuthIntent } from '@/utils/authIntent';
import { onPosterPublished } from '@/utils/posterEvents';
import { prefetchEventDetailsBatch } from '@/lib/cache/eventDetails';
import { getNavigatorConnection, shouldPrefetch } from '@/lib/prefetch/network';
import { readEventListCache, writeEventListCache } from '@/lib/cache/eventList';
import { Spinner } from '@/components/ui';
import LandingEventsSection from './landing/LandingEventsSection';
import LandingHero from './landing/LandingHero';
import { useFeaturedDetails } from './landing/useFeaturedDetails';
import { SEARCH_EMPTY_MESSAGE, useLandingSearch } from './landing/useLandingSearch';

const INITIAL_PREFETCH_COUNT = 8;
const EVENTS_PAGE_LIMIT = 50;
const GRID_SKELETON_COUNT = 12;
const EVENT_EXPANSION_PREFETCH_IDLE_TIMEOUT_MS = 2000;
const EVENT_EXPANSION_PREFETCH_FALLBACK_DELAY_MS = 0;
const FEATURED_EVENTS_COUNT = 10;

const loadEventExpansion = () => import('@/components/EventExpansion');
const EventExpansion = lazy(loadEventExpansion);

function Landing() {
  const { user } = useAuth();
  const [expandedEvent, setExpandedEvent] = createSignal<EventSummary | null>(null);
  const [showLoginModal, setShowLoginModal] = createSignal(false);
  const [showUploadModal, setShowUploadModal] = createSignal(false);
  const [prefetchedInitialDetails, setPrefetchedInitialDetails] = createSignal(false);
  const [prefetchedExpansionChunk, setPrefetchedExpansionChunk] = createSignal(false);

  const isBrowser = typeof window !== 'undefined';
  const cachedEvents = isBrowser ? readEventListCache() : null;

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

  const { featuredEvents, featuredDetails } = useFeaturedDetails(
    events,
    FEATURED_EVENTS_COUNT
  );

  const search = useLandingSearch({
    user,
    onRequireAuth: () => {
      setAuthIntent('search');
      setShowLoginModal(true);
    },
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
    if (!isBrowser) {
      return;
    }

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
    if (!isBrowser) {
      return;
    }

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

  const scrollToEvents = (): void => {
    document.getElementById('events')?.scrollIntoView({ behavior: 'smooth' });
  };

  const handlePublishClick = (): void => {
    if (user()) {
      setShowUploadModal(true);
    } else {
      setAuthIntent('upload');
      setShowLoginModal(true);
    }
  };

  const handleLoginModalChange = (open: boolean): void => {
    setShowLoginModal(open);
    if (!open && !user()) {
      clearAuthIntent();
    }
  };

  createEffect(() => {
    if (!user()) return;
    const intent = consumeAuthIntent();
    if (intent === 'upload') {
      setShowUploadModal(true);
    }
    if (intent === 'search') {
      search.activateSearchMode();
    }
  });

  const visibleEvents = createMemo(() => {
    if (search.searchMode()) {
      return search.searchReady() ? search.searchResults() : [];
    }
    return events();
  });

  const gridLoading = createMemo(() =>
    search.searchMode() ? search.searchLoading() : isLoading()
  );
  const gridErrorMessage = createMemo(() => {
    if (search.searchMode()) {
      return search.searchError();
    }
    return error()?.message ?? null;
  });
  const showEmptyState = createMemo(() => {
    if (gridLoading()) return false;
    if (search.searchMode()) {
      return search.searchReady() && visibleEvents().length === 0;
    }
    return visibleEvents().length === 0;
  });

  return (
    <div class={`landing-page ${search.searchMode() ? 'landing-page--search' : ''}`}>
      <Header
        showSearch
        searchQuery={search.searchQuery()}
        isSearchMode={search.searchMode()}
        onSearchFocus={search.handleSearchFocus}
        onSearchInput={search.handleSearchInput}
        onSearchClear={search.handleSearchClear}
      />

      <Show when={search.searchMode()}>
        <div class="search-backdrop" />
      </Show>

      <main class={`landing-main ${search.searchMode() ? 'landing-main--search' : ''}`}>
        <Show when={!search.searchMode()}>
          <LandingHero onExplore={scrollToEvents} onPublish={handlePublishClick} />

          <Show when={featuredEvents().length > 0}>
            <FeaturedCarousel
              events={featuredEvents()}
              details={featuredDetails()}
              onEventClick={handleEventClick}
            />
          </Show>
        </Show>

        <LandingEventsSection
          events={visibleEvents()}
          gridLoading={gridLoading()}
          gridErrorMessage={gridErrorMessage()}
          showEmptyState={showEmptyState()}
          showSearchPlaceholder={search.showSearchPlaceholder()}
          searchMode={search.searchMode()}
          emptyMessage={search.searchMode() ? SEARCH_EMPTY_MESSAGE : undefined}
          skeletonCount={GRID_SKELETON_COUNT}
          onEventClick={handleEventClick}
          onRetry={search.searchMode() ? search.handleSearchRetry : refetch}
        />
      </main>

      <Show when={!search.searchMode()}>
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
