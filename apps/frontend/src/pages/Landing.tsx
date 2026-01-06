import { createResource, Show, createMemo, onMount, onCleanup, createEffect, lazy, Suspense } from 'solid-js';
import { fetchEvents } from '@/lib/api';
import type { EventsResponse } from '@/types/event';
import UploadModal from '@/components/UploadModal';
import FeaturedCarousel from '@/components/FeaturedCarousel';
import ConsentModal from '@/components/ConsentModal';
import ConsentBanner from '@/components/ConsentBanner';
import OnboardingModal from '@/components/OnboardingModal';
import SearchModal from '@/components/SearchModal';
import { Footer, Header } from '@/components/layout';
import { useAuth } from '@/stores/auth';
import { useReadyDrafts } from '@/hooks/useReadyDrafts';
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
import { createEventHoverPrefetcher } from '@/lib/prefetch/eventExpansion';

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
  const readyDrafts = useReadyDrafts(() => !!user());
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
  const hiddenPosterIds = createMemo(() => {
    const drafts = readyDrafts.drafts();
    if (!drafts) return new Set<string>();
    const ids = drafts
      .filter((d) => d.status === 'ready' && (d as any).metadata?.poster_id)
      .map((d) => (d as any).metadata.poster_id as string);
    return new Set(ids);
  });
  const isLoading = createMemo(() => eventsData.loading);
  const error = createMemo(() => eventsData.error);

  const { featuredEvents, featuredDetails } = useFeaturedDetails(
    () => events().filter((e) => !hiddenPosterIds().has(e.poster_id)),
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

  const handleEventHover = createEventHoverPrefetcher({
    loadExpansionChunk: loadEventExpansion,
  });

  createEffect(() => {
    const data = eventsData();
    if (!eventsData.loading && data) {
      writeEventListCache(data);
    }
  });
  // Track if we need to refetch after modal closes
  let pendingRefetch = false;

  onMount(() => {
    const cleanupPosterListener = onPosterPublished(() => {
      // Don't refetch while modal is open - it causes background glitching
      if (publishFlow.showUploadModal()) {
        pendingRefetch = true;
        return;
      }
      refetch();
    });

    onCleanup(() => {
      cleanupPosterListener();
    });
  });

  // Refetch when modal closes if there were pending updates
  createEffect(() => {
    if (!publishFlow.showUploadModal() && pendingRefetch) {
      pendingRefetch = false;
      refetch();
    }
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

  const searchView = createMemo(() => search.searchActive() || search.searchFocus());
  const baselineEvents = createMemo(() =>
    events().filter((event) => !hiddenPosterIds().has(event.poster_id))
  );
  const baselineLoading = createMemo(() => isLoading());
  const baselineErrorMessage = createMemo(() => error()?.message ?? null);
  const searchErrorMessage = createMemo(() => search.searchError());
  const searchHasResults = createMemo(() => search.searchResults().length > 0);

  const visibleEvents = createMemo(() => {
    if (!search.searchActive()) return baselineEvents();
    if (search.searchLoading() || search.searchError()) {
      return searchHasResults() ? search.searchResults() : baselineEvents();
    }
    return search.searchResults();
  });

  const gridLoading = createMemo(() => {
    if (!search.searchActive()) return baselineLoading();
    if (search.searchLoading() || search.searchError()) {
      return baselineLoading();
    }
    return false;
  });

  const showEmptyState = createMemo(() => {
    if (!search.searchActive()) {
      if (baselineLoading() || baselineErrorMessage()) return false;
      return baselineEvents().length === 0;
    }
    if (search.searchLoading() || search.searchError()) return false;
    return search.searchResults().length === 0;
  });

  const trimmedQuery = createMemo(() => search.searchQuery().trim());
  const showHero = createMemo(() => !searchView());

  return (
    <div
      class={`landing-page ${searchView() ? 'landing-page--search' : ''}`}
    >
      <Header
        searchActive={searchView()}
        onPublish={handlePublishClick}
        onPrivacySettings={consent.openConsentModal}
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

      <main class={`landing-main ${searchView() ? 'landing-main--search' : ''}`}>
        <Show when={showHero()}>
          <LandingHero onExplore={handleHeroExplore} />

          <Show when={featuredEvents().length > 0}>
            <FeaturedCarousel
              events={featuredEvents()}
              details={featuredDetails()}
              onEventClick={handleEventClick}
              onEventHover={handleEventHover}
            />
          </Show>
        </Show>

        <LandingEventsSection
          events={visibleEvents()}
          gridLoading={gridLoading()}
          baselineErrorMessage={baselineErrorMessage()}
          searchErrorMessage={searchErrorMessage()}
          showEmptyState={showEmptyState()}
          searchActive={search.searchActive()}
          searchView={searchView()}
          searchLoading={search.searchLoading()}
          searchAnimating={search.searchAnimating()}
          searchQuery={trimmedQuery()}
          searchCount={search.searchResults().length}
          onClearSearch={search.handleSearchClear}
          emptyMessage={search.searchActive() ? SEARCH_EMPTY_MESSAGE : undefined}
          skeletonCount={GRID_SKELETON_COUNT}
          onEventClick={handleEventClick}
          onRetry={search.searchActive() ? search.handleSearchRetry : refetch}
          onEventHover={handleEventHover}
        />
      </main>

      <Footer onPrivacySettings={consent.openConsentModal} />

      <ConsentBanner
        open={consent.showConsentBanner()}
        onEnableRicher={consent.enableRicher}
        onOptOut={consent.optOut}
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
      <UploadModal open={publishFlow.showUploadModal()} onOpenChange={publishFlow.setShowUploadModal} />
    </div>
  );
}

export default Landing;
