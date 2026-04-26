import { batch, createMemo, createEffect, createSignal, on } from 'solid-js';
import { useNavigate } from '@solidjs/router';
import type { EventSummary } from '@localpulse/api-contracts';
import { PAST_EVENTS_TAB, type FilterTab } from '@/components/EventFilterTabs';
import OnboardingModal from '@/components/OnboardingModal';
import CalendarModal from '@/components/CalendarModal';
import { Footer, Header } from '@/components/layout';
import { getAccessToken, useAuth } from '@/stores/auth';
import { clearLikeStates, ensureLikeStates, getLikeState, mergeLikeStates } from '@/stores/likes';
import type { LikeState } from '@/stores/likes';
import { useReadyDrafts } from '@/hooks/useReadyDrafts';
import { useFooterStickyOnScroll } from '@/hooks/useFooterStickyOnScroll';
import { useListScrollRestoration } from '@/hooks/useListScrollRestoration';
import type { PaginationHandle } from '@/hooks/useInfiniteScrollPagination';
import LandingEventsSection from './LandingEventsSection';
import LandingFilterBar from './LandingFilterBar';
import LandingHero from './LandingHero';
import { useLandingSearch, useLandingEventFilters } from './useLandingSearch';
import { SEARCH_EMPTY_MESSAGE } from './searchConstants';
import { useOnboardingGate } from './useOnboardingGate';
import { gateLoadMoreWhenSearching, useLandingEventsData } from './useLandingEventsData';
import { shouldAutoLoadMoreForCity } from './shouldAutoLoadMoreForCity';
import { useLandingCityContext } from './useLandingCityContext';
import { useLandingCityCounts } from './useLandingCityCounts';
import { useLandingPastEvents } from './useLandingPastEvents';
import { useLandingPosterEventBridge } from './useLandingPosterEventBridge';
import { useLandingUrlSync } from './useLandingUrlSync';
import { useLandingEmptyState } from './useLandingEmptyState';
import { usePageTitle } from '@/hooks/usePageTitle';
import { createEventPath } from '@/utils/event';
import { consumeAuthIntent } from '@/utils/authIntent';

const LIKE_STATUS_BATCH_LIMIT = 50;
const GRID_SKELETON_COUNT = 12;
const MAX_EVENT_TYPE_TABS = 4;
const CITY_CONTEXT_CHIP_LIMIT = 8;

function Landing() {
  usePageTitle(() => null);
  const navigate = useNavigate();
  const { user, profile, profileLoaded, initialized, authEvent } = useAuth();
  const onboarding = useOnboardingGate({ user, profile, profileLoaded, initialized, authEvent });
  const [activeTab, setActiveTab] = createSignal<FilterTab>('all');
  const [calendarEvent, setCalendarEvent] = createSignal<EventSummary | null>(null);
  const [showCalendarModal, setShowCalendarModal] = createSignal(false);
  // Infinite-scroll mode: flipped true when the user clicks "Show More" in the
  // PosterGrid, reset by the grid's pagination hook whenever its item list
  // changes (search / tab / city / refetch). The sticky footer only renders
  // when this is enabled AND the user is currently scrolling down.
  const [infiniteScrollEnabled, setInfiniteScrollEnabled] = createSignal(false);
  const [footerSticky, setFooterSticky] = createSignal(false);

  const handleInfiniteScrollChange = (enabled: boolean) => {
    setInfiniteScrollEnabled(enabled);
    setFooterSticky(enabled);
  };

  // Preserve "Show More" row count + scroll position when the user
  // clicks into an event and hits Back. The restoration hook snapshots
  // state on navigation to a /events/... route and replays it on mount.
  const [paginationApi, setPaginationApi] = createSignal<PaginationHandle | null>(null);
  useListScrollRestoration({
    key: "landing",
    shouldPreserve: (nextPath) => nextPath.startsWith("/events/"),
    getVisibleCount: () => paginationApi()?.getVisibleCount() ?? 0,
    onRestoreVisibleCount: (count) => paginationApi()?.restoreVisibleCount(count),
  });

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
  const readyDrafts = useReadyDrafts(isAuthenticated, () => true);

  const isBrowser = typeof window !== 'undefined';
  const { cityContextSlug, handleCityContextChange } = useLandingCityContext(isBrowser);
  const {
    events,
    isLoading,
    isLoadingMore,
    hasMore,
    error,
    loadMoreError,
    refetch,
    loadMore,
  } = useLandingEventsData(isBrowser);
  const { options: cityContextOptions } = useLandingCityCounts({
    isBrowser,
    fallbackEvents: events,
    limit: CITY_CONTEXT_CHIP_LIMIT,
  });
  const cityContextCity = createMemo(
    () => cityContextOptions().find((option) => option.slug === cityContextSlug())?.city ?? null
  );
  const search = useLandingSearch({
    cityOptions: () => profile()?.cities ?? [],
    cityContextCity,
  });

  const handleLoadMore = gateLoadMoreWhenSearching(search.searchActive, loadMore);

  // Filter-state fingerprint for the pagination hook — changing any of
  // these means the underlying item list is semantically a new view,
  // even if its head rows happen to match the previous one by object
  // identity. Appends (loadMore) don't touch this key, so the
  // scrolled-position preservation on page grow still works.
  const paginationFilterKey = createMemo(() =>
    JSON.stringify([
      search.searchActive(),
      search.searchSubmittedQuery(),
      cityContextSlug(),
      activeTab(),
    ]),
  );

  // Clear likes only when the user identity changes (not on token refreshes).
  createEffect(on(userId, () => {
    clearLikeStates();
  }));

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
    showUploadModal: () => false,
    refetch,
    onPosterLike: applySessionLike,
    onPosterUnlike: applySessionUnlike,
  });

  // Reset to "All" tab and clear session likes when user logs out
  // defer: true skips the initial null (before auth loads) so URL params aren't wiped
  createEffect(on(
    () => user(),
    (currentUser) => {
      if (!currentUser) {
        setActiveTab('all');
        resetSessionLikes();
      }
    },
    { defer: true },
  ));

  // After auth redirect: consume upload intent and resume publish flow
  createEffect(() => {
    if (!user()) return;
    const intent = consumeAuthIntent();
    if (intent === 'upload') {
      void navigate('/publish/new', { replace: true });
    }
  });

  const handlePublishClick = () => void navigate('/publish');

  // Deep-link redirect: ?upload=1 → /publish/new, ?draftId=X → /publish/edit/X
  if (typeof window !== 'undefined') {
    const params = new URLSearchParams(window.location.search);
    const uploadIntent = params.get('upload');
    const draftId = params.get('draftId');
    if (uploadIntent === '1' || draftId) {
      params.delete('upload');
      params.delete('draftId');
      const nextQuery = params.toString();
      const cleanUrl = `${window.location.pathname}${nextQuery ? `?${nextQuery}` : ''}`;
      window.history.replaceState({}, '', cleanUrl);

      if (draftId) {
        void navigate(`/publish/edit/${draftId}`, { replace: true });
      } else {
        void navigate('/publish/new', { replace: true });
      }
    }
  }

  const handleLogoClick = () => {
    batch(() => {
      search.handleSearchClear();
      setActiveTab('all');
      if (cityContextSlug()) {
        handleCityContextChange(null);
      }
    });
  };

  // Past tab is backed by `/api/events/past` (the upcoming feed is
  // server-filtered, so a client-side `filterPastEvents` would always
  // return []). Re-fetches when the city chip changes so Past respects
  // the same scope as Upcoming.
  const pastResource = useLandingPastEvents({
    enabled: () => activeTab() === PAST_EVENTS_TAB && !search.searchActive(),
    citySlug: cityContextSlug,
  });

  const {
    topEventTypeTabs,
    visibleEvents,
  } = useLandingEventFilters(search, {
    baselineEvents: events,
    cityContextSlug,
    activeTab,
    likedPosterIds,
    maxEventTypeTabs: MAX_EVENT_TYPE_TABS,
    pastEvents: pastResource.events,
  });

  // When a city chip filters the loaded feed to empty but the server
  // advertises more pages, auto-paginate until matching events appear
  // or the feed runs dry. Server-side city-counts can legitimately
  // surface a city whose events all live past the current cursor;
  // without this the EmptyState would render (no sentinel, no scroll
  // handle) and the user would be stuck until they cleared the chip.
  const expectedCityCount = createMemo<number | null>(() => {
    const slug = cityContextSlug();
    if (!slug) return null;
    const option = cityContextOptions().find((o) => o.slug === slug);
    return option?.count ?? null;
  });

  createEffect(() => {
    const trigger = shouldAutoLoadMoreForCity({
      searchActive: search.searchActive(),
      cityContextSlug: cityContextSlug(),
      activeTabIsAll: activeTab() === 'all',
      visibleEventsCount: visibleEvents().length,
      expectedCityCount: expectedCityCount(),
      isLoading: isLoading(),
      isLoadingMore: isLoadingMore(),
      hasMore: hasMore(),
      loadMoreFailed: loadMoreError() != null,
    });
    if (trigger) loadMore();
  });

  useLandingUrlSync({
    search,
    activeTab,
    setActiveTab,
    events,
    isLoading,
    user,
  });

  // Past tab is backed by a separate `/api/events/past` resource, so the
  // baseline upcoming feed's loading/error signals don't describe what
  // the user is currently looking at when this tab is active. Thread the
  // past resource's state into the same memos the grid + empty-state +
  // error UI already key off, so a slow `/api/events/past` shows the
  // skeleton (not a false "no events") and a failed fetch surfaces as an
  // error (not silently as empty).
  const isPastTabActive = createMemo(
    () => activeTab() === PAST_EVENTS_TAB && !search.searchActive(),
  );

  const baselineErrorMessage = createMemo(() => {
    const currentError = isPastTabActive() ? pastResource.error() : error();
    if (currentError instanceof Error) return currentError.message;
    if (typeof currentError === 'string') return currentError;
    return null;
  });

  const handleTrackedEventClick = (event: EventSummary) => {
    navigate(createEventPath(event));
  };

  const handleTabChange = (tab: FilterTab) => {
    setActiveTab(tab);
  };

  const likeBatchPosterIds = createMemo(() =>
    visibleEvents().map((event) => event.poster_id)
  );

  createEffect(() => {
    const posterIds = likeBatchPosterIds();
    if (!posterIds.length) return;
    const token = getAccessToken();
    const requestUserId = userId();
    ensureLikeStates(posterIds, token, {
      limit: LIKE_STATUS_BATCH_LIMIT,
      shouldApply: () => requestUserId === userId(),
      shouldFetch: (_posterId, state) => !state || (state.liked && state.count === 0),
    }).catch(() => {
      // Background fetch — swallow transient failures (e.g. 503 during signout race).
    });
  });

  // Unified loading signal for the active tab — used by `gridLoading`
  // and by `useLandingEmptyState` so an in-flight `/api/events/past`
  // fetch suppresses the empty state instead of flashing "no events"
  // before its rows arrive.
  const baselineIsLoading = createMemo(() => {
    if (isPastTabActive()) return pastResource.isLoading();
    return isLoading();
  });

  const gridLoading = createMemo(() => {
    if (search.searchActive()) return search.searchLoading();
    return baselineIsLoading();
  });

  const { showEmptyState } = useLandingEmptyState({
    search,
    visibleEvents,
    isLoading: baselineIsLoading,
    baselineErrorMessage,
  });

  const trimmedQuery = createMemo(() => search.searchSubmittedQuery().trim());
  const visibleSearchCount = createMemo(() =>
    search.searchActive() ? visibleEvents().length : 0
  );
  const searchView = createMemo(() => search.searchActive() && !!trimmedQuery());
  const landingEventsSearchModel = createMemo(() => ({
    active: search.searchActive(),
    view: searchView(),
    loading: search.searchLoading(),
    animating: search.searchAnimating(),
    query: trimmedQuery(),
    errorMessage: search.searchError(),
    emptyMessage: search.searchActive() ? SEARCH_EMPTY_MESSAGE : undefined,
    onClear: search.handleSearchClear,
  }));

  // Once the user opts into infinite scroll, the footer pins to the viewport
  // bottom while scrolling down and unpins on the first upward scroll. The
  // hook encapsulates scroll-direction + edge-threshold heuristics.
  useFooterStickyOnScroll({
    enabled: infiniteScrollEnabled,
    sticky: footerSticky,
    setSticky: setFooterSticky,
  });

  return (
    <div class="landing-page">
      <Header
        onPublish={handlePublishClick}
        onLogoClick={handleLogoClick}
        readyDrafts={readyDrafts}
        cityOptions={cityContextOptions()}
        activeCitySlug={cityContextSlug()}
        onCityChange={handleCityContextChange}
      />

      <main class="landing-main">
        <LandingHero />

        <LandingFilterBar
          search={{
            query: search.searchQuery(),
            active: search.searchActive(),
            submitDisabled: !search.searchReady(),
            onInput: search.handleSearchInput,
            onSubmit: search.handleSearchSubmit,
            onClear: search.handleSearchClear,
          }}
          activeTab={activeTab()}
          onTabChange={handleTabChange}
          eventTypeTabs={topEventTypeTabs()}
          isAuthenticated={isAuthenticated()}
          searchCount={searchView() ? visibleSearchCount() : undefined}
          searchView={searchView()}
          city={search.searchCity()}
          cityOptions={search.searchCityOptions()}
          onCityChange={search.handleSearchCityChange}
          cityDisabled={search.searchLoading()}
        />

        <LandingEventsSection
          events={visibleEvents()}
          gridLoading={gridLoading()}
          baselineErrorMessage={baselineErrorMessage()}
          showEmptyState={showEmptyState()}
          search={landingEventsSearchModel()}
          skeletonCount={GRID_SKELETON_COUNT}
          onEventClick={handleTrackedEventClick}
          onRetry={search.searchActive() ? search.handleSearchRetry : refetch}
          activePosterId={null}
          onInfiniteScrollChange={handleInfiniteScrollChange}
          onPaginationReady={setPaginationApi}
          onLoadMore={handleLoadMore}
          filterKey={paginationFilterKey()}
          onCalendarClick={(event) => {
            batch(() => {
              setCalendarEvent(event);
              setShowCalendarModal(true);
            });
          }}
        />
      </main>

      <Footer paginating={infiniteScrollEnabled()} sticky={footerSticky()} />
      <OnboardingModal
        open={onboarding.showOnboardingModal()}
        onOpenChange={onboarding.handleOnboardingOpenChange}
      />
      {calendarEvent() && (
        <CalendarModal
          open={showCalendarModal()}
          onOpenChange={setShowCalendarModal}
          event={calendarEvent()!}
        />
      )}
    </div>
  );
}

export default Landing;
