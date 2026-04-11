import { batch, createMemo, createEffect, createSignal, on, onCleanup, onMount } from 'solid-js';
import { useNavigate } from '@solidjs/router';
import type { EventSummary } from '@/types/event';
import { PAST_EVENTS_TAB, WEEKEND_TAB, type FilterTab } from '@/components/EventFilterTabs';
import OnboardingModal from '@/components/OnboardingModal';
import CalendarModal from '@/components/CalendarModal';
import { Footer, Header } from '@/components/layout';
import { getAccessToken, useAuth } from '@/stores/auth';
import { clearLikeStates, ensureLikeStates, getLikeState, mergeLikeStates } from '@/stores/likes';
import type { LikeState } from '@/stores/likes';
import { useReadyDrafts } from '@/hooks/useReadyDrafts';
import LandingEventsSection from './landing/LandingEventsSection';
import LandingFilterBar from './landing/LandingFilterBar';
import LandingHero from './landing/LandingHero';
import { useLandingSearch, useLandingEventFilters, type SearchTimeIntent } from './landing/useLandingSearch';
import { SEARCH_EMPTY_MESSAGE } from './landing/searchConstants';
import { useOnboardingGate } from './landing/useOnboardingGate';
import { useLandingEventsData } from './landing/useLandingEventsData';
import { useLandingCityContext } from './landing/useLandingCityContext';
import { useLandingPosterEventBridge } from './landing/useLandingPosterEventBridge';
import { collectCityContextOptions } from '@/utils/cityContext';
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
  const readyDrafts = useReadyDrafts(isAuthenticated, () => true);

  const isBrowser = typeof window !== 'undefined';
  const { cityContextSlug, handleCityContextChange } = useLandingCityContext(isBrowser);
  const { events, isLoading, error, refetch } = useLandingEventsData(isBrowser);
  const baselineEvents = createMemo(() => events());

  const cityContextOptions = createMemo(() =>
    collectCityContextOptions(baselineEvents(), CITY_CONTEXT_CHIP_LIMIT)
  );
  const cityContextCity = createMemo(
    () => cityContextOptions().find((option) => option.slug === cityContextSlug())?.city ?? null
  );
  const search = useLandingSearch({
    cityOptions: () => profile()?.cities ?? [],
    cityContextCity,
  });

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

  // --- URL search param sync (MAK-357) ---
  // Restore search/filter state from URL on mount
  if (isBrowser) {
    const urlParams = new URLSearchParams(window.location.search);
    const q = urlParams.get('q');
    const tab = urlParams.get('tab') as FilterTab | null;
    const time = urlParams.get('time') as SearchTimeIntent | null;
    const city = urlParams.get('city');

    if (q) search.handleSearchInput(q);
    if (time === 'today' || time === 'weekend') search.handleSearchTimeIntentChange(time);
    if (city) search.handleSearchCityChange(city);
    // Restore non-auth tabs once baselineEvents has loaded so we can validate the
    // requested tab against real event_type values. The likes tab is deferred to
    // the auth-aware effect below. The effect may run multiple times as the feed
    // transitions from an initial (possibly cached) value to the fresh one — it
    // only latches when a match succeeds, or when loading has completed and the
    // tab is still unknown (at which point it scrubs the URL).
    if (tab && tab !== 'all' && tab !== 'likes') {
      let settled = false;
      createEffect(() => {
        if (settled) return;
        const events = baselineEvents();
        if (!events.length) return;
        const isSpecialTab =
          tab === PAST_EVENTS_TAB || tab === WEEKEND_TAB || tab.startsWith('city:');
        const knownEventTypes = new Set(
          events.map((e) => e.event_type).filter((v): v is string => Boolean(v)),
        );
        if (isSpecialTab || knownEventTypes.has(tab)) {
          settled = true;
          setActiveTab(tab);
        } else if (!isLoading()) {
          // Fresh data has arrived and the tab still isn't known — scrub it from
          // the URL so nothing lingers.
          settled = true;
          const params = new URLSearchParams(window.location.search);
          params.delete('tab');
          const nextQs = params.toString();
          const nextUrl = nextQs
            ? `${window.location.pathname}?${nextQs}`
            : window.location.pathname;
          window.history.replaceState(window.history.state, '', nextUrl);
        }
      });
    }
    if (q || time || city) search.handleSearchSubmit();
  }

  // Restore likes tab after auth resolves (user() is null during initial render)
  {
    const urlTab = isBrowser ? new URLSearchParams(window.location.search).get('tab') : null;
    if (urlTab === 'likes') {
      createEffect(() => {
        if (user()) setActiveTab('likes');
      });
    }
  }

  // Keep URL in sync with active search/filter state (preserve unmanaged params like UTM)
  createEffect(() => {
    if (!isBrowser) return;
    const params = new URLSearchParams(window.location.search);
    const managedKeys = ['q', 'tab', 'time', 'city'] as const;
    for (const key of managedKeys) params.delete(key);

    const q = search.searchSubmittedQuery();
    const tab = activeTab();
    const time = search.searchTimeIntent();
    const city = search.searchCity();

    if (q) params.set('q', q);
    if (tab && tab !== 'all') params.set('tab', tab);
    if (time) params.set('time', time);
    if (city) params.set('city', city);

    const qs = params.toString();
    const url = qs ? `${window.location.pathname}?${qs}` : window.location.pathname;
    window.history.replaceState(window.history.state, '', url);
  });

  const handleLogoClick = () => {
    batch(() => {
      search.handleSearchClear();
      setActiveTab('all');
      if (cityContextSlug()) {
        handleCityContextChange(null);
      }
    });
  };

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
  const searchView = createMemo(() => search.searchActive() && !!trimmedQuery());
  const landingEventsSearchModel = createMemo(() => ({
    active: search.searchActive(),
    view: searchView(),
    loading: search.searchLoading(),
    animating: search.searchAnimating(),
    query: trimmedQuery(),
    errorMessage: searchErrorMessage(),
    emptyMessage: search.searchActive() ? SEARCH_EMPTY_MESSAGE : undefined,
    onClear: search.handleSearchClear,
  }));

  // Once the user opts into infinite scroll via "Show More", the footer pins
  // to the viewport bottom while scrolling down and unpins on the first
  // upward scroll. Top/bottom thresholds defeat rubber-band jitter near the
  // page edges.
  const FOOTER_STICKY_TOP_THRESHOLD = 80;
  const FOOTER_STICKY_BOTTOM_THRESHOLD = 120;
  const FOOTER_STICKY_DELTA_THRESHOLD = 4;
  if (isBrowser) {
    let lastScrollY = 0;
    const handleScroll = () => {
      if (!infiniteScrollEnabled()) return;
      const y = window.scrollY;
      const delta = y - lastScrollY;
      lastScrollY = y;
      if (y <= FOOTER_STICKY_TOP_THRESHOLD) {
        if (footerSticky()) setFooterSticky(false);
        return;
      }
      const maxScroll = document.documentElement.scrollHeight - window.innerHeight;
      if (maxScroll > 0 && maxScroll - y <= FOOTER_STICKY_BOTTOM_THRESHOLD) {
        if (!footerSticky()) setFooterSticky(true);
        return;
      }
      if (delta < -FOOTER_STICKY_DELTA_THRESHOLD && footerSticky()) {
        setFooterSticky(false);
      } else if (delta > FOOTER_STICKY_DELTA_THRESHOLD && !footerSticky()) {
        setFooterSticky(true);
      }
    };
    onMount(() => {
      lastScrollY = window.scrollY;
      window.addEventListener('scroll', handleScroll, { passive: true });
    });
    onCleanup(() => {
      window.removeEventListener('scroll', handleScroll);
    });
  }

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
