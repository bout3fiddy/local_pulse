import { createResource, Show, createMemo, onMount, onCleanup, createEffect, lazy, Suspense } from 'solid-js';
import { fetchEvents } from '@/lib/api';
import type { EventsResponse } from '@/types/event';
import LoginModal from '@/components/LoginModal';
import UploadModal from '@/components/UploadModal';
import FeaturedCarousel from '@/components/FeaturedCarousel';
import ConsentModal from '@/components/ConsentModal';
import ConsentBanner from '@/components/ConsentBanner';
import OnboardingModal from '@/components/OnboardingModal';
import SearchModal from '@/components/SearchModal';
import { Footer, Header } from '@/components/layout';
import { useAuth } from '@/stores/auth';
import { onPosterPublished } from '@/utils/posterEvents';
import { readEventListCache, writeEventListCache } from '@/lib/cache/eventList';
import { Spinner } from '@/components/ui';
import LandingEventsSection from './landing/LandingEventsSection';
import LandingHero from './landing/LandingHero';
import { useFeaturedDetails } from './landing/useFeaturedDetails';
import { useLandingSearch } from './landing/useLandingSearch';
import { SEARCH_EMPTY_MESSAGE } from './landing/searchConstants';
import { useConsentState } from './landing/useConsentState';
import { useOnboardingGate } from './landing/useOnboardingGate';
import { useEventExpansion } from './landing/useEventExpansion';
import { useEventPrefetch } from './landing/useEventPrefetch';
import { usePublishFlow } from './landing/usePublishFlow';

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
  const consent = useConsentState();
  const onboarding = useOnboardingGate({ user, profile, initialized });
  const publishFlow = usePublishFlow(user);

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
    consent: consent.consentPreferences,
  });

  const { expandedEvent, handleEventClick, handleCloseExpansion } = useEventExpansion(events);

  useEventPrefetch({
    events,
    isLoading,
    initialPrefetchCount: INITIAL_PREFETCH_COUNT,
    expansionPrefetchIdleTimeoutMs: EVENT_EXPANSION_PREFETCH_IDLE_TIMEOUT_MS,
    expansionPrefetchFallbackDelayMs: EVENT_EXPANSION_PREFETCH_FALLBACK_DELAY_MS,
    loadExpansionChunk: loadEventExpansion,
  });

  createEffect(() => {
    const data = eventsData();
    if (!eventsData.loading && data) {
      writeEventListCache(data);
    }
  });
  onMount(() => {
    const cleanupPosterListener = onPosterPublished(() => {
      refetch();
    });

    onCleanup(() => {
      cleanupPosterListener();
    });
  });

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
  const handlePublishClick = publishFlow.handlePublishClick;
  const handleLoginModalChange = publishFlow.handleLoginModalChange;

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

      <Footer onPrivacySettings={consent.openConsentModal} />

      <ConsentBanner
        open={consent.showConsentBanner()}
        onKeepMinimal={consent.keepMinimal}
        onEnableRicher={consent.enableRicher}
        onOptOut={consent.optOut}
        onDismiss={consent.dismissBanner}
      />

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
        open={consent.showConsentModal()}
        preferences={consent.consentForModal()}
        onOpenChange={consent.handleConsentOpenChange}
        onSave={consent.handleConsentSave}
        onAcceptAll={consent.acceptAll}
        onReject={consent.rejectAll}
        onDeleteAnalytics={consent.deleteAnalytics}
      />
      <OnboardingModal
        open={onboarding.showOnboardingModal()}
        onOpenChange={onboarding.handleOnboardingOpenChange}
      />
      <LoginModal open={publishFlow.showLoginModal()} onOpenChange={handleLoginModalChange} />
      <UploadModal open={publishFlow.showUploadModal()} onOpenChange={publishFlow.setShowUploadModal} />
    </div>
  );
}

export default Landing;
