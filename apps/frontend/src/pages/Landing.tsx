import { batch, createResource, Show, createMemo, onMount, onCleanup, createEffect, createSignal } from 'solid-js';
import type { Accessor } from 'solid-js';
import { createStore, reconcile } from 'solid-js/store';
import { fetchEvents } from '@/lib/api';
import type { EventSummary, EventsResponse } from '@/types/event';
import { PAST_EVENTS_TAB, type FilterTab, type EventTypeTab } from '@/components/EventFilterTabs';
import UploadModal from '@/components/UploadModal';
import FeaturedCarousel from '@/components/FeaturedCarousel';
import CityContextChips from '@/components/CityContextChips';
import ConsentModal from '@/components/ConsentModal';
import ConsentBanner from '@/components/ConsentBanner';
import OnboardingModal from '@/components/OnboardingModal';
import SearchModal from '@/components/SearchModal';
import EventExpansion from '@/components/EventExpansion';
import { Footer, Header } from '@/components/layout';
import { getAccessToken, useAuth } from '@/stores/auth';
import { clearLikeStates, ensureLikeStates, getLikeState, mergeLikeStates } from '@/stores/likes';
import type { LikeState } from '@/stores/likes';
import { onPosterDeleted, onPosterLiked, onPosterPublished, onPosterUnliked } from '@/utils/posterEvents';
import { readEventListCache, writeEventListCache } from '@/lib/cache/eventList';
import { useReadyDrafts } from '@/hooks/useReadyDrafts';
import LandingEventsSection from './landing/LandingEventsSection';
import LandingHero from './landing/LandingHero';
import { useFeaturedDetails } from './landing/useFeaturedDetails';
import { useLandingSearch } from './landing/useLandingSearch';
import { resolveSourceEvents } from './landing/sourceEvents';
import { SEARCH_EMPTY_MESSAGE } from './landing/searchConstants';
import { useConsentState } from './landing/useConsentState';
import { useOnboardingGate } from './landing/useOnboardingGate';
import { useEventExpansion } from './landing/useEventExpansion';
import { useEventPrefetch } from './landing/useEventPrefetch';
import { usePublishFlow } from './landing/usePublishFlow';
import { createEventHoverPrefetcher } from '@/lib/prefetch/eventExpansion';
import { filterPastEvents, formatEventType, isEventPast } from '@/utils/event';
import {
  buildCityPath,
  collectCityContextOptions,
  filterEventsByCitySlug,
  getCityLabel,
  getCitySlugFromPath,
} from '@/utils/cityContext';
import { submitFilterAppliedTelemetry, submitSearchResultClickedTelemetry } from '@/lib/telemetry';
import type { SearchTimeIntent } from '@/components/SearchIntentChips';

const INITIAL_PREFETCH_COUNT = 8;
const EVENTS_PAGE_LIMIT = 50;
const LIKE_STATUS_BATCH_LIMIT = EVENTS_PAGE_LIMIT;
const GRID_SKELETON_COUNT = 12;
const EVENT_EXPANSION_PREFETCH_IDLE_TIMEOUT_MS = 2000;
const EVENT_EXPANSION_PREFETCH_FALLBACK_DELAY_MS = 0;
const FEATURED_EVENTS_COUNT = 10;
const MAX_EVENT_TYPE_TABS = 4;
const CITY_CONTEXT_CHIP_LIMIT = 8;
const EVENT_HISTORY_STATE_KEY = 'lpEvent';

const loadEventExpansion = () => Promise.resolve();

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

function normalizePathname(pathname: string): string {
  if (pathname.length > 1 && pathname.endsWith('/')) {
    return pathname.slice(0, -1);
  }
  return pathname;
}

function buildCityNavigationHistoryState(state: unknown): Record<string, unknown> | null {
  if (!state || typeof state !== 'object') {
    return null;
  }

  const nextState = { ...(state as Record<string, unknown>) };
  delete nextState[EVENT_HISTORY_STATE_KEY];

  if (Object.keys(nextState).length === 0) {
    return null;
  }
  return nextState;
}

function createEmptyEventsResponse(): EventsResponse {
  return { events: [], count: 0, has_more: false };
}

function useLandingEventsData(isBrowser: boolean): {
  events: Accessor<EventsResponse['events']>;
  isLoading: Accessor<boolean>;
  error: Accessor<unknown>;
  refetch: () => void;
} {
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
    cachedEvents ?? createEmptyEventsResponse()
  );

  createEffect(() => {
    const data = eventsData();
    if (!data) return;
    setEventsStore('events', reconcile(data.events, { key: 'poster_id' }));
    setEventsStore('count', data.count);
    setEventsStore('has_more', data.has_more);
  });

  createEffect(() => {
    const data = eventsData();
    if (!eventsData.loading && data) {
      writeEventListCache(data);
    }
  });

  return {
    events: createMemo(() => eventsStore.events),
    isLoading: createMemo(() => eventsData.loading),
    error: createMemo(() => eventsData.error),
    refetch: () => {
      void refetch();
    },
  };
}

function useLandingCityContext(isBrowser: boolean): {
  cityContextSlug: Accessor<string | null>;
  setCityContextSlug: (slug: string | null) => void;
  handleCityContextChange: (nextCitySlug: string | null) => void;
} {
  const initialCityContextSlug = isBrowser
    ? getCitySlugFromPath(window.location.pathname)
    : null;
  const [cityContextSlug, setCityContextSlug] = createSignal<string | null>(initialCityContextSlug);

  onMount(() => {
    if (!isBrowser) return;
    const syncCityContextFromLocation = () => {
      setCityContextSlug(getCitySlugFromPath(window.location.pathname));
    };
    window.addEventListener('popstate', syncCityContextFromLocation);
    onCleanup(() => {
      window.removeEventListener('popstate', syncCityContextFromLocation);
    });
  });

  const handleCityContextChange = (nextCitySlug: string | null): void => {
    if (cityContextSlug() === nextCitySlug) return;
    setCityContextSlug(nextCitySlug);
    if (!isBrowser) return;

    const targetPath = buildCityPath(nextCitySlug);
    if (normalizePathname(window.location.pathname) === normalizePathname(targetPath)) return;
    history.pushState(buildCityNavigationHistoryState(history.state), '', targetPath);
  };

  return {
    cityContextSlug,
    setCityContextSlug,
    handleCityContextChange,
  };
}

function useLandingPosterEventBridge(options: {
  showUploadModal: Accessor<boolean>;
  refetch: () => void;
  onPosterLike: (posterId: string) => void;
  onPosterUnlike: (posterId: string) => void;
}): void {
  let pendingRefetch = false;

  const refetchWhenUploadModalClosed = (): void => {
    if (options.showUploadModal()) {
      pendingRefetch = true;
      return;
    }
    options.refetch();
  };

  onMount(() => {
    const cleanupPosterListener = onPosterPublished(refetchWhenUploadModalClosed);
    const cleanupPosterDeleteListener = onPosterDeleted(refetchWhenUploadModalClosed);

    const cleanupLikeListener = onPosterLiked(({ posterId }) => {
      options.onPosterLike(posterId);
    });

    const cleanupUnlikeListener = onPosterUnliked(({ posterId }) => {
      options.onPosterUnlike(posterId);
    });

    onCleanup(() => {
      cleanupPosterListener();
      cleanupPosterDeleteListener();
      cleanupLikeListener();
      cleanupUnlikeListener();
    });
  });

  createEffect(() => {
    if (!options.showUploadModal() && pendingRefetch) {
      pendingRefetch = false;
      options.refetch();
    }
  });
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
  const { cityContextSlug, setCityContextSlug, handleCityContextChange } = useLandingCityContext(isBrowser);
  const { events, isLoading, error, refetch } = useLandingEventsData(isBrowser);
  const baselineEvents = createMemo(() => events());
  const featuredSourceEvents = createMemo(() =>
    filterEventsByCitySlug(baselineEvents(), cityContextSlug())
  );

  const { featuredEvents, featuredDetails } = useFeaturedDetails(
    featuredSourceEvents,
    FEATURED_EVENTS_COUNT
  );

  const cityContextOptions = createMemo(() =>
    collectCityContextOptions(baselineEvents(), CITY_CONTEXT_CHIP_LIMIT)
  );
  const cityContextCity = createMemo(
    () => cityContextOptions().find((option) => option.slug === cityContextSlug())?.city ?? null
  );
  const search = useLandingSearch({
    consent: consent.consentPreferences,
    cityOptions: () => profile()?.cities ?? [],
    cityContextCity,
  });
  const cityContextLabel = createMemo(() =>
    getCityLabel(cityContextSlug(), cityContextOptions())
  );
  const featuredHeading = createMemo(() =>
    cityContextLabel() ? `Featured in ${cityContextLabel()}` : 'Featured Events'
  );

  const {
    expandedEvent,
    expansionAnchor,
    closing: expansionClosing,
    handleEventClick,
    handleCloseExpansion,
    finishCloseExpansion,
  } = useEventExpansion(events, {
    loadExpansionChunk: loadEventExpansion,
    onPathChangeWithoutPopstate: () => {
      if (!isBrowser) return;
      setCityContextSlug(getCitySlugFromPath(window.location.pathname));
    },
  });
  const [scrollToHeroAfterExpansionClose, setScrollToHeroAfterExpansionClose] =
    createSignal(false);
  const activePosterId = createMemo(() => expandedEvent()?.poster_id ?? null);
  const [lastExpandedEvent, setLastExpandedEvent] = createSignal<EventSummary | null>(null);
  const expansionEvent = createMemo(() => expandedEvent() ?? lastExpandedEvent());

  createEffect(() => {
    const current = expandedEvent();
    if (current) {
      setLastExpandedEvent(current);
    }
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
  const applySessionLike = (posterId: string): void => {
    batch(() => {
      setSessionLikedIds((prev) => new Set([...prev, posterId]));
      setSessionUnlikedIds((prev) => {
        const next = new Set(prev);
        next.delete(posterId);
        return next;
      });
    });
  };

  const applySessionUnlike = (posterId: string): void => {
    batch(() => {
      setSessionUnlikedIds((prev) => new Set([...prev, posterId]));
      setSessionLikedIds((prev) => {
        const next = new Set(prev);
        next.delete(posterId);
        return next;
      });
    });
  };

  useLandingPosterEventBridge({
    showUploadModal: publishFlow.showUploadModal,
    refetch,
    onPosterLike: applySessionLike,
    onPosterUnlike: applySessionUnlike,
  });

  const resetSessionLikes = (): void => {
    setSessionLikedIds(new Set<string>());
    setSessionUnlikedIds(new Set<string>());
  };

  // Reset to "All" tab and clear session likes when user logs out
  createEffect(() => {
    if (!user()) {
      setActiveTab('all');
      resetSessionLikes();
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

  const handleLogoClick = () => {
    // Clicking the logo should always return to the baseline landing experience
    // (hero view, no search overlay/results, no expansion modal).
    batch(() => {
      search.setSearchFocus(false);
      search.handleSearchClear();
      if (cityContextSlug()) {
        handleCityContextChange(null);
      }
      if (expandedEvent()) {
        setScrollToHeroAfterExpansionClose(true);
        handleCloseExpansion();
      }
    });
  };

  const handleExpansionClosed = () => {
    finishCloseExpansion();
    if (!scrollToHeroAfterExpansionClose()) return;
    setScrollToHeroAfterExpansionClose(false);
    if (typeof window !== 'undefined' && typeof window.scrollTo === 'function') {
      try {
        window.scrollTo(0, 0);
      } catch {
        // Ignore environments (ex: JSDOM) where scrollTo is not implemented.
      }
    }
  };

  const searchView = createMemo(() => search.searchActive() || search.searchFocus());
  const sourceEvents = createMemo(() => {
    return resolveSourceEvents({
      baselineEvents: baselineEvents(),
      searchActive: search.searchActive(),
      searchResults: search.searchResults(),
      cityContextSlug: cityContextSlug(),
      searchCity: search.searchCity(),
    });
  });

  const nonPastEvents = createMemo(() =>
    sourceEvents().filter((event) => !isEventPast(event))
  );

  const pastEvents = createMemo(() => filterPastEvents(sourceEvents()));

  const topEventTypeTabs = createMemo((): EventTypeTab[] => {
    return buildEventTypeTabs(nonPastEvents(), MAX_EVENT_TYPE_TABS);
  });

  const baselineLoading = createMemo(() => isLoading());
  const baselineErrorMessage = createMemo(() => {
    const currentError = error();
    if (currentError instanceof Error) return currentError.message;
    if (typeof currentError === 'string') return currentError;
    return null;
  });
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
    options?: { source?: 'grid' | 'featured'; anchorEl?: HTMLElement | null }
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

  const handleSearchTimeIntentTabChange = (intent: SearchTimeIntent | null) => {
    if (activeTab() !== 'all') {
      setActiveTab('all');
    }
    search.handleSearchTimeIntentChange(intent);
  };

  const handleTabChange = (tab: FilterTab) => {
    setActiveTab(tab);
    if (search.searchActive() && search.searchTimeIntent() && (tab === 'all' || tab === PAST_EVENTS_TAB)) {
      search.handleSearchTimeIntentChange(null);
    }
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

  const [searchWasEmpty, setSearchWasEmpty] = createSignal(false);

  createEffect(() => {
    // Avoid flashing the skeleton grid when re-running a search while already in an empty state.
    // We only consider the search "empty" after a request has completed (not while loading).
    if (!search.searchActive()) {
      setSearchWasEmpty(false);
      return;
    }
    if (search.searchLoading() || search.searchError()) return;
    setSearchWasEmpty(visibleEvents().length === 0);
  });

  const showEmptyState = createMemo(() => {
    if (!search.searchActive()) {
      if (baselineLoading() || baselineErrorMessage()) return false;
      return visibleEvents().length === 0;
    }
    if (search.searchError()) return false;
    const isEmpty = visibleEvents().length === 0;
    if (!isEmpty) return false;
    if (!search.searchLoading()) return true;
    return searchWasEmpty();
  });

  const trimmedQuery = createMemo(() => search.searchSubmittedQuery().trim());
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
        onLogoClick={handleLogoClick}
        onPrivacySettings={consent.openConsentModal}
        readyDrafts={readyDrafts}
      />

      <SearchModal
        open={search.searchFocus()}
        query={search.searchQuery()}
        timeIntent={search.searchTimeIntent()}
        onTimeIntentChange={search.handleSearchTimeIntentChange}
        city={search.searchCity()}
        cityOptions={search.searchCityOptions()}
        onCityChange={search.handleSearchCityChange}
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
          <LandingHero
            onExplore={handleHeroExplore}
            cityContextChips={
              cityContextOptions().length > 0 || cityContextSlug() ? (
                <CityContextChips
                  options={cityContextOptions()}
                  activeCitySlug={cityContextSlug()}
                  onSelectCity={handleCityContextChange}
                  inHero
                />
              ) : undefined
            }
          />

          <Show when={featuredEvents().length > 0}>
            <FeaturedCarousel
              title={featuredHeading()}
              events={featuredEvents()}
              details={featuredDetails()}
              onEventClick={handleTrackedEventClick}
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
          searchInputValue={search.searchQuery()}
          searchSubmitDisabled={!search.searchReady()}
          onSearchInput={search.handleSearchInput}
          onSearchSubmit={search.handleSearchSubmit}
          searchCount={visibleSearchCount()}
          onClearSearch={search.handleSearchClear}
          searchTimeIntent={search.searchTimeIntent()}
          onSearchTimeIntentChange={handleSearchTimeIntentTabChange}
          searchCity={search.searchCity()}
          searchCityOptions={search.searchCityOptions()}
          onSearchCityChange={search.handleSearchCityChange}
          emptyMessage={search.searchActive() ? SEARCH_EMPTY_MESSAGE : undefined}
          skeletonCount={GRID_SKELETON_COUNT}
          onEventClick={handleTrackedEventClick}
          // Poster grid/card clicks stage from the clicked card element.
          onRetry={search.searchActive() ? search.handleSearchRetry : refetch}
          onEventHover={handleEventHover}
          isAuthenticated={isAuthenticated()}
          activeTab={activeTab()}
          onTabChange={handleTabChange}
          eventTypeTabs={topEventTypeTabs()}
          activePosterId={activePosterId()}
          cityContextLabel={cityContextLabel()}
        />
      </main>

      <Footer onPrivacySettings={consent.openConsentModal} />

      <ConsentBanner
        open={consent.showConsentBanner()}
        onEnableRicher={consent.enableRicher}
        onOptOut={consent.optOut}
      />

      <Show when={expansionEvent()}>
        <EventExpansion
          open={!!expandedEvent()}
          event={expansionEvent()!}
          onClose={handleCloseExpansion}
          anchor={expansionAnchor()}
          closing={expansionClosing()}
          onClosed={handleExpansionClosed}
        />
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
        onRequestReviewDraft={publishFlow.openUploadModalForDraft}
        initialDraftId={publishFlow.initialDraftId()}
      />
    </div>
  );
}

export default Landing;
