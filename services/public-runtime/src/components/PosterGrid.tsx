import {
  For,
  Show,
  createContext,
  createEffect,
  createMemo,
  createRenderEffect,
  createSignal,
  onCleanup,
  onMount,
  untrack,
  type Accessor,
  type JSX,
  useContext,
} from 'solid-js';
import type { EventSummary } from '@/types/event';
import type { ExpansionOpenOptions } from '@/types/expansion';
import PosterCard from './PosterCard';
import PosterCardSkeleton from './PosterCardSkeleton';
import { Button } from '@/components/ui';
import {
  calculateMasonrySpan,
  getMasonryMetrics,
  getPosterGridItemsPerPageForViewport,
  getPosterMasonryColumnCount,
} from './posterGridUtils';

const MASONRY_SPAN_VAR = '--masonry-span';

const MasonryResizeContext = createContext<Accessor<number> | null>(null);

const DEFAULT_MAX_ROWS_PER_PAGE = 3;
function isLandscapeOrientation(): boolean {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return false;
  }
  return window.matchMedia('(orientation: landscape)').matches;
}

function getPosterGridItemsPerPage(): number {
  if (typeof window === 'undefined') {
    return DEFAULT_MAX_ROWS_PER_PAGE * 2;
  }
  return getPosterGridItemsPerPageForViewport(window.innerWidth, isLandscapeOrientation());
}

export {
  getPosterGridItemsPerPageForViewport,
  getPosterMasonryColumnCount,
};

interface MasonrySpanStore {
  get: (posterId: string) => number | undefined;
  set: (posterId: string, span: number) => void;
}

function createMasonrySpanStore(): MasonrySpanStore {
  const spanByPosterId = new Map<string, number>();
  return {
    get: (posterId: string) => spanByPosterId.get(posterId),
    set: (posterId: string, span: number) => {
      spanByPosterId.set(posterId, span);
    },
  };
}

interface PosterGridProps {
  events: EventSummary[];
  loading?: boolean;
  skeletonCount?: number;
  onEventClick?: (event: EventSummary, options?: ExpansionOpenOptions) => void;
  onEventHover?: (event: EventSummary) => void;
  onCalendarClick?: (event: EventSummary) => void;
  activePosterId?: string | null;
}

/**
 * Responsive grid layout for poster cards.
 *
 * Uses CSS columns for a masonry-style layout with variable heights.
 * Shows skeleton cards while loading.
 */
function PosterGrid(props: PosterGridProps) {
  const skeletonCount = () => props.skeletonCount ?? 8;
  const [resizeTick, setResizeTick] = createSignal(0);
  const [gridMinHeight, setGridMinHeight] = createSignal(0);
  const [infiniteScrollEnabled, setInfiniteScrollEnabled] = createSignal(false);
  const [visibleCount, setVisibleCount] = createSignal(0);
  let gridRef: HTMLDivElement | undefined;
  let sentinelRef: HTMLDivElement | undefined;
  let gridObserver: ResizeObserver | null = null;
  let sentinelObserver: IntersectionObserver | null = null;
  let minHeightRafId: number | null = null;
  const masonrySpanStore = createMasonrySpanStore();

  const notifyResize = () => setResizeTick((value) => value + 1);

  const measureNaturalGridHeight = () => {
    if (!gridRef) return;
    const previousMinHeight = gridRef.style.minHeight;
    gridRef.style.minHeight = '';
    const measuredHeight = Math.ceil(gridRef.getBoundingClientRect().height);
    gridRef.style.minHeight = previousMinHeight;
    return measuredHeight;
  };

  const updateGridMinHeight = () => {
    const measuredHeight = measureNaturalGridHeight();
    if (measuredHeight === undefined || measuredHeight === gridMinHeight()) {
      return;
    }
    setGridMinHeight(measuredHeight);
  };

  const scheduleGridMinHeightUpdate = () => {
    if (typeof window === 'undefined') return;
    if (minHeightRafId !== null) {
      cancelAnimationFrame(minHeightRafId);
    }
    minHeightRafId = requestAnimationFrame(() => {
      minHeightRafId = null;
      updateGridMinHeight();
    });
  };

  const itemsPerPage = createMemo(() => {
    resizeTick();
    return getPosterGridItemsPerPage();
  });

  // Reset visible count and infinite scroll when the source list changes (filters/search).
  createEffect(() => {
    props.events;
    const perPage = untrack(itemsPerPage);
    setVisibleCount(perPage);
    setInfiniteScrollEnabled(false);
    if (!untrack(() => props.loading) && props.events.length === 0) {
      setGridMinHeight(0);
    }
  });

  // Re-clamp visible count on viewport resize.
  createEffect(() => {
    const perPage = itemsPerPage();
    setVisibleCount((prev) => {
      // If infinite scroll is not enabled, snap to current page size.
      if (!untrack(infiniteScrollEnabled)) return perPage;
      // Otherwise keep at least one page visible.
      return Math.max(prev, perPage);
    });
  });

  const hasMore = createMemo(() => visibleCount() < props.events.length);
  const showMoreButton = createMemo(
    () => !props.loading && hasMore() && !infiniteScrollEnabled()
  );

  const visibleEvents = createMemo(() => {
    if (props.events.length <= visibleCount()) return props.events;
    return props.events.slice(0, visibleCount());
  });

  createEffect(() => {
    visibleEvents();
    scheduleGridMinHeightUpdate();
  });

  const visibleSkeletonCount = createMemo(() => Math.min(skeletonCount(), itemsPerPage()));

  const loadNextPage = () => {
    const perPage = itemsPerPage();
    setVisibleCount((prev) => Math.min(prev + perPage, props.events.length));
  };

  const handleShowMore = () => {
    setInfiniteScrollEnabled(true);
    loadNextPage();
  };

  const disconnectSentinelObserver = () => {
    if (sentinelObserver) {
      sentinelObserver.disconnect();
      sentinelObserver = null;
    }
  };

  const clearSentinelObserver = () => {
    disconnectSentinelObserver();
    sentinelRef = undefined;
  };

  // IntersectionObserver for infinite scroll sentinel.
  const setupSentinelObserver = () => {
    disconnectSentinelObserver();
    if (!sentinelRef || typeof window === 'undefined' || typeof window.IntersectionObserver !== 'function') return;
    sentinelObserver = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting && infiniteScrollEnabled() && hasMore()) {
          loadNextPage();
        }
      },
      { rootMargin: '200px' }
    );
    sentinelObserver.observe(sentinelRef);
  };

  // Disconnect as soon as infinite scroll is disabled or the sentinel disappears.
  createEffect(() => {
    const shouldObserve = infiniteScrollEnabled() && hasMore();
    if (shouldObserve) return;
    clearSentinelObserver();
  });

  onMount(() => {
    if (typeof window === 'undefined') return;

    window.addEventListener('resize', notifyResize);

    if ('ResizeObserver' in window && gridRef) {
      gridObserver = new ResizeObserver(() => {
        updateGridMinHeight();
        notifyResize();
      });
      gridObserver.observe(gridRef);
    }

    updateGridMinHeight();
  });

  onCleanup(() => {
    if (typeof window !== 'undefined') {
      window.removeEventListener('resize', notifyResize);
    }
    if (minHeightRafId !== null) {
      cancelAnimationFrame(minHeightRafId);
    }
    if (gridObserver) {
      gridObserver.disconnect();
      gridObserver = null;
    }
    clearSentinelObserver();
  });

  return (
    <MasonryResizeContext.Provider value={resizeTick}>
      <>
        <div
          ref={gridRef}
          class="poster-masonry"
          style={gridMinHeight() > 0 ? { 'min-height': `${gridMinHeight()}px` } : undefined}
        >
          <Show
            when={!props.loading}
            fallback={
              <For each={Array.from({ length: visibleSkeletonCount() })}>
                {() => (
                  <MasonryItem>
                    <PosterCardSkeleton />
                  </MasonryItem>
                )}
              </For>
            }
          >
            <For each={visibleEvents()}>
              {(event, index) => (
                <MasonryItem
                  posterId={event.poster_id}
                  initialSpan={masonrySpanStore.get(event.poster_id)}
                  onSpanMeasured={(posterId, span) => {
                    masonrySpanStore.set(posterId, span);
                  }}
                >
                  <PosterCard
                    event={event}
                    eager={index() === 0}
                    onClick={props.onEventClick}
                    onHover={props.onEventHover}
                    onCalendarClick={props.onCalendarClick}
                    hidden={props.activePosterId === event.poster_id}
                  />
                </MasonryItem>
              )}
            </For>
          </Show>
        </div>
        <Show when={showMoreButton()}>
          <div class="poster-grid-show-more">
            <button
              type="button"
              class="poster-grid-show-more-btn"
              onClick={handleShowMore}
            >
              Show More Events
            </button>
          </div>
        </Show>
        <Show when={infiniteScrollEnabled() && hasMore()}>
          <div
            ref={(el) => {
              sentinelRef = el;
              if (infiniteScrollEnabled() && hasMore()) {
                setupSentinelObserver();
              }
            }}
            class="poster-grid-sentinel"
            aria-hidden="true"
          />
        </Show>
      </>
    </MasonryResizeContext.Provider>
  );
}

interface MasonryItemProps {
  children: JSX.Element;
  posterId?: string;
  initialSpan?: number;
  onSpanMeasured?: (posterId: string, span: number) => void;
}

function MasonryItem(props: MasonryItemProps) {
  let itemRef: HTMLDivElement | undefined;
  let resizeObserver: ResizeObserver | null = null;
  const gridResizeTick = useContext(MasonryResizeContext);

  const updateSpan = () => {
    if (!itemRef) return;
    const container = itemRef.parentElement;
    if (!container) return;

    const metrics = getMasonryMetrics(container);
    const height = itemRef.getBoundingClientRect().height;
    const span = calculateMasonrySpan(height, metrics);

    itemRef.style.setProperty(MASONRY_SPAN_VAR, span.toString());
    if (props.posterId) {
      props.onSpanMeasured?.(props.posterId, span);
    }
  };

  // Use a render effect so spans are measured/applied before paint; reduces flicker.
  createRenderEffect(() => {
    if (gridResizeTick) {
      gridResizeTick();
    }
    updateSpan();
  });

  onMount(() => {
    updateSpan();

    if (typeof window !== 'undefined' && 'ResizeObserver' in window && itemRef) {
      resizeObserver = new ResizeObserver(() => {
        updateSpan();
      });

      resizeObserver.observe(itemRef);
    } else if (typeof window !== 'undefined' && !gridResizeTick) {
      window.addEventListener('resize', updateSpan);
    }
  });

  onCleanup(() => {
    if (resizeObserver) {
      resizeObserver.disconnect();
    } else if (!gridResizeTick) {
      window.removeEventListener('resize', updateSpan);
    }
  });

  return (
    <div
      ref={itemRef}
      class="poster-card-wrapper"
      style={
        props.initialSpan
          ? { [MASONRY_SPAN_VAR]: props.initialSpan.toString() }
          : undefined
      }
    >
      {props.children}
    </div>
  );
}

interface EmptyStateProps {
  message?: string;
  action?: JSX.Element;
  searchQuery?: string;
  onClearSearch?: () => void;
  loading?: boolean;
}

export function EmptyState(props: EmptyStateProps) {
  return (
    <div class="empty-state">
      <div class="empty-state__icon">
        <svg width="36" height="36" viewBox="0 0 36 36" fill="none">
          <circle cx="15.5" cy="15.5" r="10" stroke="currentColor" stroke-width="2" />
          <line x1="22.5" y1="22.5" x2="30" y2="30" stroke="currentColor" stroke-width="2" stroke-linecap="round" />
        </svg>
      </div>
      <h3 class="empty-state__heading">
        {props.searchQuery ? 'No results found' : 'No events found'}
      </h3>
      <p class="empty-state__subtext">
        {props.message ?? 'Try adjusting your filters or check back later for new events.'}
      </p>
      <Show when={props.searchQuery}>
        <p class="empty-state__query">
          searched for <span class="empty-state__query-value">"{props.searchQuery}"</span>
        </p>
      </Show>
      <Show when={props.onClearSearch}>
        <Button variant="action" size="md" onClick={props.onClearSearch}>
          Clear search
        </Button>
      </Show>
      <Show when={props.action}>{props.action}</Show>
      <Show when={props.loading}>
        <div class="empty-state__loading" aria-hidden="true">
          <span class="search-grid-overlay-bar" />
        </div>
      </Show>
    </div>
  );
}

/**
 * Error state component for when event fetching fails.
 */
export function ErrorState(props: { error: string; onRetry?: () => void }) {
  return (
    <div class="col-span-full flex flex-col items-center justify-center py-16 text-center">
      <div class="size-20 mb-6 rounded-full bg-accent-red/10 flex items-center justify-center">
        <svg class="size-10 text-accent-red" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="1.5"
            d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"
          />
        </svg>
      </div>
      <h3 class="text-lg font-semibold text-fg-primary mb-2">Failed to load events</h3>
      <p class="text-fg-tertiary text-sm max-w-md mb-4">{props.error}</p>
      <Show when={props.onRetry}>
        <Button variant="ghost" onClick={props.onRetry}>
          Try Again
        </Button>
      </Show>
    </div>
  );
}

export default PosterGrid;
