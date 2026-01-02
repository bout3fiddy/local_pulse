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
import {
  buildConsentPreferences,
  readConsentPreferences,
  writeConsentPreferences,
  type ConsentPreferences,
} from '@/lib/consent';
import { requestLocationSnapshot } from '@/lib/location';
import type { EventsResponse, EventSummary } from '@/types/event';
import LoginModal from '@/components/LoginModal';
import UploadModal from '@/components/UploadModal';
import FeaturedCarousel from '@/components/FeaturedCarousel';
import ConsentModal from '@/components/ConsentModal';
import OnboardingModal from '@/components/OnboardingModal';
import SearchModal from '@/components/SearchModal';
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
import { useLandingSearch } from './landing/useLandingSearch';
import { SEARCH_EMPTY_MESSAGE } from './landing/searchConstants';

const INITIAL_PREFETCH_COUNT = 8;
const EVENTS_PAGE_LIMIT = 50;
const GRID_SKELETON_COUNT = 12;
const EVENT_EXPANSION_PREFETCH_IDLE_TIMEOUT_MS = 2000;
const EVENT_EXPANSION_PREFETCH_FALLBACK_DELAY_MS = 0;
const FEATURED_EVENTS_COUNT = 10;

const loadEventExpansion = () => import('@/components/EventExpansion');
const EventExpansion = lazy(loadEventExpansion);

function Landing() {
  const { user, profile, initialized } = useAuth();
  const [showConsentModal, setShowConsentModal] = createSignal(false);
  const [consentPreferences, setConsentPreferences] = createSignal<ConsentPreferences | null>(null);
  const [hasStoredConsent, setHasStoredConsent] = createSignal(false);
  const [showOnboardingModal, setShowOnboardingModal] = createSignal(false);
  const [onboardingDismissed, setOnboardingDismissed] = createSignal(false);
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
    consent: () => consentPreferences(),
  });

  const consentForModal = createMemo(
    () => consentPreferences() ?? buildConsentPreferences(false, false)
  );

  const applyConsent = (preferences: ConsentPreferences) => {
    setConsentPreferences(preferences);
    writeConsentPreferences(preferences);
    setHasStoredConsent(true);
    setShowConsentModal(false);
    if (preferences.location) {
      void requestLocationSnapshot();
    }
  };

  const handleConsentSave = (preferences: ConsentPreferences) => {
    applyConsent(buildConsentPreferences(preferences.analytics, preferences.location));
  };

  const handleConsentOpenChange = (open: boolean) => {
    if (open) {
      setShowConsentModal(true);
      return;
    }

    if (!hasStoredConsent()) {
      applyConsent(buildConsentPreferences(false, false));
      return;
    }

    setShowConsentModal(false);
  };

  const handleOnboardingOpenChange = (open: boolean) => {
    setShowOnboardingModal(open);
    if (!open) {
      setOnboardingDismissed(true);
    }
  };

  onMount(() => {
    const stored = readConsentPreferences();
    if (stored) {
      setConsentPreferences(stored);
      setHasStoredConsent(true);
    } else {
      setShowConsentModal(true);
    }
  });

  createEffect(() => {
    if (!initialized()) {
      return;
    }

    if (!user()) {
      setShowOnboardingModal(false);
      setOnboardingDismissed(false);
      return;
    }

    if (onboardingDismissed()) {
      return;
    }

    const currentProfile = profile();
    const needsProfile =
      !currentProfile?.display_name ||
      (currentProfile?.cities?.length ?? 0) === 0;

    setShowOnboardingModal(needsProfile);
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

  const handleHeroExplore = (query: string): void => {
    if (query.trim()) {
      search.handleSearchInput(query);
      search.handleSearchSubmit();
    } else {
      scrollToEvents();
    }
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
  });

  const visibleEvents = createMemo(() =>
    search.searchActive() ? search.searchResults() : events()
  );

  const gridLoading = createMemo(() =>
    search.searchActive() ? search.searchLoading() : isLoading()
  );
  const gridErrorMessage = createMemo(() =>
    search.searchActive() ? search.searchError() : error()?.message ?? null
  );
  const showEmptyState = createMemo(() => {
    if (gridLoading() || gridErrorMessage()) return false;
    return visibleEvents().length === 0;
  });

  const trimmedQuery = createMemo(() => search.searchQuery().trim());
  const showHero = createMemo(() => !search.searchActive());

  return (
    <div
      class={`landing-page ${search.searchActive() ? 'landing-page--search' : ''}`}
    >
      <Header
        searchActive={search.searchActive()}
        onPublish={handlePublishClick}
      />

      <SearchModal
        open={search.searchFocus()}
        query={search.searchQuery()}
        onOpenChange={search.setSearchFocus}
        onInput={search.handleSearchInput}
        onClear={search.handleSearchClear}
        onSubmit={search.handleSearchSubmit}
        submitDisabled={!search.searchReady()}
      />

      <main class={`landing-main ${search.searchActive() ? 'landing-main--search' : ''}`}>
        <Show when={showHero()}>
          <LandingHero onExplore={handleHeroExplore} onPublish={handlePublishClick} />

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
          searchActive={search.searchActive()}
          searchQuery={trimmedQuery()}
          searchCount={visibleEvents().length}
          onClearSearch={search.handleSearchClear}
          emptyMessage={search.searchActive() ? SEARCH_EMPTY_MESSAGE : undefined}
          skeletonCount={GRID_SKELETON_COUNT}
          onEventClick={handleEventClick}
          onRetry={search.searchActive() ? search.handleSearchRetry : refetch}
        />
      </main>

      <Footer onPrivacySettings={() => setShowConsentModal(true)} />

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

      <ConsentModal
        open={showConsentModal()}
        preferences={consentForModal()}
        onOpenChange={handleConsentOpenChange}
        onSave={handleConsentSave}
        onAcceptAll={() => applyConsent(buildConsentPreferences(true, true))}
        onReject={() => applyConsent(buildConsentPreferences(false, false))}
      />
      <OnboardingModal
        open={showOnboardingModal()}
        onOpenChange={handleOnboardingOpenChange}
      />
      <LoginModal open={showLoginModal()} onOpenChange={handleLoginModalChange} />
      <UploadModal open={showUploadModal()} onOpenChange={setShowUploadModal} />
    </div>
  );
}

export default Landing;
