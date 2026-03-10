import { batch, Show, createMemo, createEffect, createSignal } from 'solid-js';
import type { EventSummary } from '@/types/event';
import { PAST_EVENTS_TAB, type FilterTab } from '@/components/EventFilterTabs';
import UploadModal from '@/components/UploadModal';
import FeaturedCarousel, { FeaturedCarouselSkeleton } from '@/components/FeaturedCarousel';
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
import { useReadyDrafts } from '@/hooks/useReadyDrafts';
import LandingEventsSection from './landing/LandingEventsSection';
import LandingHero from './landing/LandingHero';
import { useFeaturedDetails } from './landing/useFeaturedDetails';
import { useLandingSearch, useLandingEventFilters } from './landing/useLandingSearch';
import { SEARCH_EMPTY_MESSAGE } from './landing/searchConstants';
import { useConsentState } from './landing/useConsentState';
import { useOnboardingGate } from './landing/useOnboardingGate';
import { useEventExpansion } from './landing/useEventExpansion';
import { usePublishFlow } from './landing/usePublishFlow';
import { useLandingEventsData } from './landing/useLandingEventsData';
import { useLandingCityContext } from './landing/useLandingCityContext';
import { useLandingPosterEventBridge } from './landing/useLandingPosterEventBridge';
import { createEventHoverPrefetcher } from '@/lib/prefetch/eventExpansion';
import {
  collectCityContextOptions,
  filterEventsByCitySlug,
  getCityLabel,
  getCitySlugFromPath,
} from '@/utils/cityContext';
import { submitFilterAppliedTelemetry, submitSearchResultClickedTelemetry } from '@/lib/telemetry';
import type { SearchTimeIntent } from '@/components/SearchIntentChips';

const INITIAL_PREFETCH_COUNT = 8;
const LIKE_STATUS_BATCH_LIMIT = 50;
const GRID_SKELETON_COUNT = 12;
const FEATURED_EVENTS_COUNT = 10;
const MAX_EVENT_TYPE_TABS = 4;
const CITY_CONTEXT_CHIP_LIMIT = 8;

function Landing() {
  const { user, profile, profileLoaded, initialized, authEvent } = useAuth();
  const publishFlow = usePublishFlow(user);
  const consent = useConsentState();
  const onboarding = useOnboardingGate({ user, profile, profileLoaded, initialized, authEvent });
  const [activeTab, setActiveTab] = createSignal<FilterTab>('all');

  // Session likes (inlined from useSessionLikes)
  const [sessionLikedIds, setSessionLikedIds] = createSignal<Set<string>>(new Set());
  const [sessionUnlikedIds, setSessionUnlikedIds] = createSignal<Set<string>>(new Set());

  const likedPosterIds = createMemo(() => {
    const profileLikes = new Set(profile()?.likes?.map((like) => like.poster_id) ?? []);
    const sessionLikes = sessionLikedIds();
    const sessionUnlikes = sessionUnlikedIds();

    const result = new Set(profileLikes);
    sessionLikes.forEach((id) => result.add(id));
    sessionUnlikes.forEach((id) => result.delete(id));
    return result;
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

  const resetSessionLikes = (): void => {
    setSessionLikedIds(new Set<string>());
    setSessionUnlikedIds(new Set<string>());
  };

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
    onPathChangeWithoutPopstate: () => {
      if (!isBrowser) return;
      setCityContextSlug(getCitySlugFromPath(window.location.pathname));
    },
    prefetch: {
      initialPrefetchCount: INITIAL_PREFETCH_COUNT,
      isLoading,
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

  const handleEventHover = createEventHoverPrefetcher({});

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
  useLandingPosterEventBridge({
    showUploadModal: publishFlow.showUploadModal,
    refetch,
    onPosterLike: applySessionLike,
    onPosterUnlike: applySessionUnlike,
  });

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
  const showHero = createMemo(() => !searchView());
  const {
    topEventTypeTabs,
    visibleEvents,
  } = useLandingEventFilters(search, {
    baselineEvents,
    cityContextSlug,
    activeTab,
    likedPosterIds,
    maxEventTypeTabs: MAX_EVENT_TYPE_TABS,
  });

  const baselineLoading = createMemo(() => isLoading());
  const baselineErrorMessage = createMemo(() => {
    const currentError = error();
    if (currentError instanceof Error) return currentError.message;
    if (typeof currentError === 'string') return currentError;
    return null;
  });
  const searchErrorMessage = createMemo(() => search.searchError());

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
    const hasResults = visibleEvents().length > 0;

    // Browse mode: show empty only when loaded without error and truly empty
    if (!search.searchActive()) {
      return !baselineLoading() && !baselineErrorMessage() && !hasResults;
    }

    // Search mode: never show empty when there is an error or results exist
    if (search.searchError() || hasResults) return false;

    // Show empty immediately after a completed search; during a loading
    // re-search, only show empty if the previous search was also empty
    // (avoids flashing the skeleton grid).
    return !search.searchLoading() || searchWasEmpty();
  });

  const trimmedQuery = createMemo(() => search.searchSubmittedQuery().trim());
  const visibleSearchCount = createMemo(() =>
    search.searchActive() ? visibleEvents().length : 0
  );
  const landingEventsSearchModel = createMemo(() => ({
    active: search.searchActive(),
    view: searchView(),
    loading: search.searchLoading(),
    animating: search.searchAnimating(),
    query: trimmedQuery(),
    inputValue: search.searchQuery(),
    submitDisabled: !search.searchReady(),
    count: visibleSearchCount(),
    errorMessage: searchErrorMessage(),
    emptyMessage: search.searchActive() ? SEARCH_EMPTY_MESSAGE : undefined,
    onInput: search.handleSearchInput,
    onSubmit: search.handleSearchSubmit,
    onClear: search.handleSearchClear,
    timeIntent: search.searchTimeIntent(),
    onTimeIntentChange: handleSearchTimeIntentTabChange,
    city: search.searchCity(),
    cityOptions: search.searchCityOptions(),
    onCityChange: search.handleSearchCityChange,
  }));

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

          <div
            class="featured-carousel-slot"
            classList={{
              'featured-carousel-slot--collapsed': !isLoading() && featuredEvents().length === 0,
            }}
          >
            <div class="featured-carousel-slot-inner">
              <Show
                when={featuredEvents().length > 0}
                fallback={isLoading() ? <FeaturedCarouselSkeleton /> : undefined}
              >
                <FeaturedCarousel
                  title={featuredHeading()}
                  events={featuredEvents()}
                  details={featuredDetails()}
                  onEventClick={handleTrackedEventClick}
                  onEventHover={handleEventHover}
                  activePosterId={activePosterId()}
                />
              </Show>
            </div>
          </div>
        </Show>

        <LandingEventsSection
          events={visibleEvents()}
          gridLoading={gridLoading()}
          baselineErrorMessage={baselineErrorMessage()}
          showEmptyState={showEmptyState()}
          search={landingEventsSearchModel()}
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
