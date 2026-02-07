import { batch, createResource, Show, createMemo, onMount, onCleanup, createEffect, lazy, Suspense, createSignal } from 'solid-js';
import { createStore, reconcile } from 'solid-js/store';
import { fetchEvents } from '@/lib/api';
import type { EventSummary, EventsResponse } from '@/types/event';
import { PAST_EVENTS_TAB, type FilterTab, type EventTypeTab } from '@/components/EventFilterTabs';
import UploadModal from '@/components/UploadModal';
import FeaturedCarousel from '@/components/FeaturedCarousel';
import ConsentModal from '@/components/ConsentModal';
import ConsentBanner from '@/components/ConsentBanner';
import OnboardingModal from '@/components/OnboardingModal';
import SearchModal from '@/components/SearchModal';
import { Footer, Header } from '@/components/layout';
import { getAccessToken, useAuth } from '@/stores/auth';
import { clearLikeStates, ensureLikeStates, getLikeState, mergeLikeStates } from '@/stores/likes';
import type { LikeState } from '@/stores/likes';
import { onPosterDeleted, onPosterLiked, onPosterPublished, onPosterUnliked } from '@/utils/posterEvents';
import { readEventListCache, writeEventListCache } from '@/lib/cache/eventList';
import { ModalShell, Spinner } from '@/components/ui';
import { useReadyDrafts } from '@/hooks/useReadyDrafts';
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
import EventExpansionPosterPane from '@/components/EventExpansionPosterPane';
import { filterPastEvents, formatEventType, getDisplayLocation, isEventPast } from '@/utils/event';
import { getPosterCardViewTransitionName } from '@/utils/viewTransitions';
import { submitFilterAppliedTelemetry, submitSearchResultClickedTelemetry } from '@/lib/telemetry';

const INITIAL_PREFETCH_COUNT = 8;
const EVENTS_PAGE_LIMIT = 50;
const LIKE_STATUS_BATCH_LIMIT = EVENTS_PAGE_LIMIT;
const GRID_SKELETON_COUNT = 12;
const EVENT_EXPANSION_PREFETCH_IDLE_TIMEOUT_MS = 2000;
const EVENT_EXPANSION_PREFETCH_FALLBACK_DELAY_MS = 0;
const FEATURED_EVENTS_COUNT = 10;
const MAX_EVENT_TYPE_TABS = 4;

const loadEventExpansion = () => import('@/components/EventExpansion');
const EventExpansion = lazy(loadEventExpansion);

const EXPANSION_BACKDROP_GUARD_MS = 250;

function EventExpansionLoadingFallback(props: {
  event: EventSummary;
  onClose: () => void;
  cardViewTransitionName?: string;
}) {
  const openedAt = Date.now();
  const handleBackdropClick = () => {
    if (Date.now() - openedAt < EXPANSION_BACKDROP_GUARD_MS) {
      return;
    }
    props.onClose();
  };

  return (
    <ModalShell
      open={true}
      onOpenChange={(open) => {
        if (!open) props.onClose();
      }}
      overlayClass="modal-overlay modal-overlay--expansion"
      containerClass="modal-container modal-container--fullscreen"
      contentClass="modal-content modal-content--fullscreen expansion-shell"
      contentProps={{
        style: props.cardViewTransitionName
          ? {
              'view-transition-name': props.cardViewTransitionName,
              'view-transition-class': 'event-card',
            }
          : undefined,
      }}
      overlayProps={{ onClick: handleBackdropClick }}
    >
      <button
        type="button"
        class="close-btn absolute top-4 right-4 z-[5]"
        onClick={props.onClose}
        aria-label="Close"
      />
      <div class="expansion-grid">
        <EventExpansionPosterPane
          posterId={props.event.poster_id}
          posterUrl={props.event.poster_url}
          posterMedia={props.event.poster_media}
          title={props.event.title}
          datetime={props.event.event_datetime}
          datetimes={props.event.event_datetimes}
          displayLocation={getDisplayLocation(props.event)}
          eventType={null}
        />

        <div class="expansion-detail-pane">
          <div class="flex items-center justify-center w-full h-full">
            <Spinner size="md" />
          </div>
        </div>
      </div>
    </ModalShell>
  );
}

function buildEventTypeTabs(events: EventsResponse['events'], limit: number): EventTypeTab[] {
  const counts = new Map<string, number>();
  for (const event of events) {
    if (event.event_type) {
      counts.set(event.event_type, (counts.get(event.event_type) || 0) + 1);
    }
  }

  return [...counts.entries()]
    .sort((a, b) => b[1] - a[1])
    .slice(0, limit)
    .map(([type]) => ({
      type,
      label: formatEventType(type) ?? type,
    }));
}

function Landing() {
  const { user, profile, profileLoaded, initialized, authEvent } = useAuth();
  const publishFlow = usePublishFlow(user);
  const consent = useConsentState();
  const onboarding = useOnboardingGate({ user, profile, profileLoaded, initialized, authEvent });
  const [activeTab, setActiveTab] = createSignal<FilterTab>('all');
  const [sessionLikedIds, setSessionLikedIds] = createSignal<Set<string>>(new Set());
  const [sessionUnlikedIds, setSessionUnlikedIds] = createSignal<Set<string>>(new Set());

  const likedPosterIds = createMemo(() => {
    const p = profile();
    const profileLikes = p?.likes ? new Set(p.likes.map((like) => like.poster_id)) : new Set<string>();
    const sessionLikes = sessionLikedIds();
    const sessionUnlikes = sessionUnlikedIds();

    // Start with profile likes, add session likes, remove session unlikes
    const result = new Set(profileLikes);
    sessionLikes.forEach((id) => result.add(id));
    sessionUnlikes.forEach((id) => result.delete(id));
    return result;
  });

  const isAuthenticated = createMemo(() => !!user());
  const userId = createMemo(() => user()?.id ?? null);
  const readyDrafts = useReadyDrafts(isAuthenticated, () => !publishFlow.showUploadModal());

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

  const [eventsStore, setEventsStore] = createStore<EventsResponse>(
    cachedEvents ?? { events: [], count: 0, has_more: false }
  );

  createEffect(() => {
    const data = eventsData();
    if (!data) return;
    setEventsStore('events', reconcile(data.events, { key: 'poster_id' }));
    setEventsStore('count', data.count);
    setEventsStore('has_more', data.has_more);
  });

  const events = createMemo(() => eventsStore.events);
  const isLoading = createMemo(() => eventsData.loading);
  const error = createMemo(() => eventsData.error);

  const { featuredEvents, featuredDetails } = useFeaturedDetails(
    events,
    FEATURED_EVENTS_COUNT
  );

  const search = useLandingSearch({
    consent: consent.consentPreferences,
  });

  const { expandedEvent, expansionSource, handleEventClick, handleCloseExpansion } = useEventExpansion(events, {
    loadExpansionChunk: loadEventExpansion,
  });
  const activePosterId = createMemo(() => expandedEvent()?.poster_id ?? null);
  const expandedCardViewTransitionName = createMemo(() => {
    const event = expandedEvent();
    if (!event) return undefined;
    const source = expansionSource() ?? 'grid';
    return getPosterCardViewTransitionName(event.poster_id, source);
  });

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

  createEffect(() => {
    userId();
    clearLikeStates();
  });

  createEffect(() => {
    const p = profile();
    if (!p?.likes?.length) return;
    const next: Record<string, LikeState> = {};
    p.likes.forEach((like) => {
      if (getLikeState(like.poster_id)) return;
      next[like.poster_id] = { liked: true, count: 0 };
    });
    mergeLikeStates(next);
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

    const cleanupPosterDeleteListener = onPosterDeleted(() => {
      // Same rationale as publish: avoid background flicker while modal is open.
      if (publishFlow.showUploadModal()) {
        pendingRefetch = true;
        return;
      }
      refetch();
    });

    const cleanupLikeListener = onPosterLiked(({ posterId }) => {
      batch(() => {
        setSessionLikedIds((prev) => new Set([...prev, posterId]));
        setSessionUnlikedIds((prev) => {
          const next = new Set(prev);
          next.delete(posterId);
          return next;
        });
      });
    });

    const cleanupUnlikeListener = onPosterUnliked(({ posterId }) => {
      batch(() => {
        setSessionUnlikedIds((prev) => new Set([...prev, posterId]));
        setSessionLikedIds((prev) => {
          const next = new Set(prev);
          next.delete(posterId);
          return next;
        });
      });
    });

    onCleanup(() => {
      cleanupPosterListener();
      cleanupPosterDeleteListener();
      cleanupLikeListener();
      cleanupUnlikeListener();
    });
  });

  // Refetch when modal closes if there were pending updates
  createEffect(() => {
    if (!publishFlow.showUploadModal() && pendingRefetch) {
      pendingRefetch = false;
      refetch();
    }
  });

  // Reset to "All" tab and clear session likes when user logs out
  createEffect(() => {
    if (!user()) {
      setActiveTab('all');
      setSessionLikedIds(new Set<string>());
      setSessionUnlikedIds(new Set<string>());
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
  const baselineEvents = createMemo(() => events());

  const sourceEvents = createMemo(() =>
    search.searchActive() ? search.searchResults() : baselineEvents()
  );

  const nonPastEvents = createMemo(() =>
    sourceEvents().filter((event) => !isEventPast(event))
  );

  const pastEvents = createMemo(() => filterPastEvents(sourceEvents()));

  const topEventTypeTabs = createMemo((): EventTypeTab[] => {
    return buildEventTypeTabs(nonPastEvents(), MAX_EVENT_TYPE_TABS);
  });

  const baselineLoading = createMemo(() => isLoading());
  const baselineErrorMessage = createMemo(() => error()?.message ?? null);
  const searchErrorMessage = createMemo(() => search.searchError());

  const visibleEvents = createMemo(() => {
    const tab = activeTab();
    if (tab === PAST_EVENTS_TAB) {
      return pastEvents();
    }

    // Apply likes filter when "My Likes" tab is active
    if (tab === 'likes') {
      const likedIds = likedPosterIds();
      return nonPastEvents().filter((e) => likedIds.has(e.poster_id));
    }

    // Apply event type filter when an event type tab is active
    if (tab !== 'all') {
      return nonPastEvents().filter((e) => e.event_type === tab);
    }

    return nonPastEvents();
  });

  const handleTrackedEventClick = (
    event: EventSummary,
    options?: { source?: 'grid' | 'featured' }
  ) => {
    if (search.searchActive()) {
      const query = trimmedQuery();
      if (query) {
        const results = visibleEvents();
        const position = results.findIndex((row) => row.poster_id === event.poster_id) + 1;
        if (position > 0) {
          void submitSearchResultClickedTelemetry(
            {
              query,
              posterId: event.poster_id,
              position,
              resultsCount: results.length,
              source: 'search',
            },
            consent.consentPreferences()
          );
        }
      }
    }
    handleEventClick(event, options);
  };

  const handleTabChange = (tab: FilterTab) => {
    setActiveTab(tab);
    void submitFilterAppliedTelemetry(
      {
        filter: tab,
        source: search.searchActive() ? 'search' : 'browse',
      },
      consent.consentPreferences()
    );
  };

  const likeBatchPosterIds = createMemo(() =>
    visibleEvents().map((event) => event.poster_id)
  );

  createEffect(() => {
    const posterIds = likeBatchPosterIds();
    if (!posterIds.length) return;
    const token = getAccessToken();
    const requestUserId = userId();
    void ensureLikeStates(posterIds, token, {
      limit: LIKE_STATUS_BATCH_LIMIT,
      shouldApply: () => requestUserId === userId(),
      shouldFetch: (_posterId, state) => !state || (state.liked && state.count === 0),
    });
  });

  const gridLoading = createMemo(() => {
    if (!search.searchActive()) return baselineLoading();
    return search.searchLoading();
  });

  const showEmptyState = createMemo(() => {
    if (!search.searchActive()) {
      if (baselineLoading() || baselineErrorMessage()) return false;
      return visibleEvents().length === 0;
    }
    if (search.searchLoading() || search.searchError()) return false;
    return visibleEvents().length === 0;
  });

  const trimmedQuery = createMemo(() => search.searchQuery().trim());
  const visibleSearchCount = createMemo(() =>
    search.searchActive() ? visibleEvents().length : 0
  );
  const showHero = createMemo(() => !searchView());

  return (
    <div
      class="landing-page"
      classList={{ 'landing-page--search': searchView() }}
    >
      <Header
        searchActive={searchView()}
        onPublish={handlePublishClick}
        onPrivacySettings={consent.openConsentModal}
        readyDrafts={readyDrafts}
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

      <main
        class="landing-main"
        classList={{ 'landing-main--search': searchView() }}
      >
        <Show when={showHero()}>
          <LandingHero onExplore={handleHeroExplore} />

          <Show when={featuredEvents().length > 0}>
            <FeaturedCarousel
              events={featuredEvents()}
              details={featuredDetails()}
              onEventClick={(event) => handleTrackedEventClick(event, { source: 'featured' })}
              onEventHover={handleEventHover}
              activePosterId={activePosterId()}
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
          searchCount={visibleSearchCount()}
          onClearSearch={search.handleSearchClear}
          emptyMessage={search.searchActive() ? SEARCH_EMPTY_MESSAGE : undefined}
          skeletonCount={GRID_SKELETON_COUNT}
          onEventClick={handleTrackedEventClick}
          // Poster grid/card clicks should stage from the grid instance.
          // (Featured cards pass a wrapper above.)
          onRetry={search.searchActive() ? search.handleSearchRetry : refetch}
          onEventHover={handleEventHover}
          isAuthenticated={isAuthenticated()}
          activeTab={activeTab()}
          onTabChange={handleTabChange}
          eventTypeTabs={topEventTypeTabs()}
          activePosterId={activePosterId()}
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
            <EventExpansionLoadingFallback
              event={expandedEvent()!}
              onClose={handleCloseExpansion}
              cardViewTransitionName={expandedCardViewTransitionName()}
            />
          )}
        >
          <EventExpansion
            event={expandedEvent()!}
            onClose={handleCloseExpansion}
            cardViewTransitionName={expandedCardViewTransitionName()}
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
      <UploadModal
        open={publishFlow.showUploadModal()}
        onOpenChange={publishFlow.setShowUploadModal}
        initialDraftId={publishFlow.initialDraftId()}
      />
    </div>
  );
}

export default Landing;
