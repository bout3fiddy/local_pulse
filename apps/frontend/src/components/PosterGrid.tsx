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
  type Accessor,
  type JSX,
  useContext,
} from 'solid-js';
import type { EventSummary } from '@/types/event';
import type { ExpansionOpenOptions } from '@/types/expansion';
import PosterCard from './PosterCard';
import PosterCardSkeleton from './PosterCardSkeleton';
import { Button } from '@/components/ui';
import { ArrowRightIcon } from '@/components/icons';

const MASONRY_ROW_HEIGHT_VAR = '--masonry-row-height';
const MASONRY_GAP_VAR = '--masonry-gap';
const MASONRY_SPAN_VAR = '--masonry-span';
const MASONRY_FALLBACK_ROW_HEIGHT = 8;
const MASONRY_FALLBACK_GAP = 16;
const MASONRY_MIN_SPAN = 1;

const MasonryResizeContext = createContext<Accessor<number> | null>(null);

const MOBILE_BREAKPOINT = 768;
const DEFAULT_MAX_ROWS_PER_PAGE = 3;
const MOBILE_PORTRAIT_MAX_ROWS_PER_PAGE = 10;
const MOBILE_LANDSCAPE_MAX_ROWS_PER_PAGE = 3;
// Keep these in sync with the `.poster-masonry` media query breakpoints in `apps/frontend/src/styles/index.css`.
const POSTER_GRID_BREAKPOINTS = {
  sm: 0,
  md: 900,
  lg: 1200,
  xl: 1500,
} as const;

export function getPosterMasonryColumnCount(
  viewportWidth: number,
  isLandscape = false
): number {
  if (isLandscape && viewportWidth < POSTER_GRID_BREAKPOINTS.md) {
    return 3;
  }
  if (viewportWidth >= POSTER_GRID_BREAKPOINTS.xl) return 5;
  if (viewportWidth >= POSTER_GRID_BREAKPOINTS.lg) return 4;
  if (viewportWidth >= POSTER_GRID_BREAKPOINTS.md) return 3;
  return 2;
}

function isLandscapeOrientation(): boolean {
  if (typeof window === 'undefined' || typeof window.matchMedia !== 'function') {
    return false;
  }
  return window.matchMedia('(orientation: landscape)').matches;
}

export function getPosterGridRowsPerPage(viewportWidth: number, isLandscape: boolean): number {
  if (!isLandscape && viewportWidth < MOBILE_BREAKPOINT) {
    return MOBILE_PORTRAIT_MAX_ROWS_PER_PAGE;
  }
  if (isLandscape && viewportWidth < POSTER_GRID_BREAKPOINTS.md) {
    return MOBILE_LANDSCAPE_MAX_ROWS_PER_PAGE;
  }
  return DEFAULT_MAX_ROWS_PER_PAGE;
}

export function getPosterGridItemsPerPageForViewport(
  viewportWidth: number,
  isLandscape: boolean
): number {
  const columns = getPosterMasonryColumnCount(viewportWidth, isLandscape);
  const rows = getPosterGridRowsPerPage(viewportWidth, isLandscape);
  return columns * rows;
}

function getPosterGridItemsPerPage(): number {
  if (typeof window === 'undefined') {
    return DEFAULT_MAX_ROWS_PER_PAGE * 2;
  }
  return getPosterGridItemsPerPageForViewport(window.innerWidth, isLandscapeOrientation());
}

export type PaginationItem = number | 'ellipsis';

export function buildPaginationItems(totalPages: number, currentPage: number): PaginationItem[] {
  // For small page counts it's clearer to show everything.
  if (totalPages <= 8) {
    return Array.from({ length: totalPages }, (_, index) => index + 1);
  }

  const lastPages = [totalPages - 2, totalPages - 1, totalPages].filter((page) => page >= 1);
  const isNearStart = currentPage <= 3;
  const isNearEnd = currentPage >= totalPages - 2;

  const leftPages = (isNearStart || isNearEnd
    ? [1, 2, 3]
    : [currentPage - 1, currentPage, currentPage + 1]
  ).filter((page) => page >= 1 && page <= totalPages);

  const leftEnd = leftPages[leftPages.length - 1] ?? 1;
  const rightStart = lastPages[0] ?? totalPages;

  // Overlap or adjacent: show a continuous range (no ellipsis).
  if (leftEnd >= rightStart - 1) {
    const start = Math.min(leftPages[0] ?? 1, rightStart);
    return Array.from({ length: totalPages - start + 1 }, (_, index) => start + index);
  }

  // Only one page between: include it instead of "...".
  if (leftEnd === rightStart - 2) {
    return [...leftPages, leftEnd + 1, ...lastPages];
  }

  return [...leftPages, 'ellipsis', ...lastPages];
}

interface PosterPaginationScrollRestore {
  page: number;
  scrollY: number;
}

interface PosterPaginationScrollMemory {
  clear: () => void;
  prepareRestore: (fromPage: number, toPage: number, currentScrollY: number) => void;
  consumeRestore: (page: number) => PosterPaginationScrollRestore | null;
}

interface MasonrySpanStore {
  get: (posterId: string) => number | undefined;
  set: (posterId: string, span: number) => void;
}

function createPosterPaginationScrollMemory(): PosterPaginationScrollMemory {
  const scrollYByPage = new Map<number, number>();
  let pendingRestore: PosterPaginationScrollRestore | null = null;

  return {
    clear: () => {
      scrollYByPage.clear();
      pendingRestore = null;
    },
    prepareRestore: (fromPage: number, toPage: number, currentScrollY: number) => {
      scrollYByPage.set(fromPage, currentScrollY);
      const targetScrollY = scrollYByPage.get(toPage) ?? currentScrollY;
      pendingRestore = { page: toPage, scrollY: targetScrollY };
    },
    consumeRestore: (page: number) => {
      if (!pendingRestore || pendingRestore.page !== page) {
        return null;
      }
      const restore = pendingRestore;
      pendingRestore = null;
      return restore;
    },
  };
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

function clampPaginationPage(page: number, totalPages: number): number {
  return Math.max(1, Math.min(page, totalPages));
}

function getPaginatedItems<T>(items: T[], page: number, itemsPerPage: number): T[] {
  if (itemsPerPage <= 0) return items;
  const start = (page - 1) * itemsPerPage;
  return items.slice(start, start + itemsPerPage);
}

interface PosterGridProps {
  events: EventSummary[];
  loading?: boolean;
  skeletonCount?: number;
  onEventClick?: (event: EventSummary, options?: ExpansionOpenOptions) => void;
  onEventHover?: (event: EventSummary) => void;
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
  const [currentPage, setCurrentPage] = createSignal(1);
  let gridRef: HTMLDivElement | undefined;
  let gridObserver: ResizeObserver | null = null;
  const masonrySpanStore = createMasonrySpanStore();
  const paginationScrollMemory = createPosterPaginationScrollMemory();

  const notifyResize = () => setResizeTick((value) => value + 1);

  const scrollToInstant = (top: number) => {
    if (typeof window === 'undefined') return;
    const docEl = document.documentElement;
    const body = document.body;
    const prevDocBehavior = docEl.style.scrollBehavior;
    const prevBodyBehavior = body.style.scrollBehavior;

    docEl.style.scrollBehavior = 'auto';
    body.style.scrollBehavior = 'auto';
    window.scrollTo({ top, left: 0, behavior: 'auto' });
    docEl.style.scrollBehavior = prevDocBehavior;
    body.style.scrollBehavior = prevBodyBehavior;
  };

  const itemsPerPage = createMemo(() => {
    resizeTick();
    return getPosterGridItemsPerPage();
  });

  const totalPages = createMemo(() => {
    const perPage = itemsPerPage();
    if (perPage <= 0) return 1;
    return Math.max(1, Math.ceil(props.events.length / perPage));
  });

  const shouldPaginate = createMemo(() => !props.loading && totalPages() > 1);

  createEffect(() => {
    // Reset pagination when the source list changes (filters/search).
    props.events;
    paginationScrollMemory.clear();
    setCurrentPage(1);
  });

  createEffect(() => {
    // Clamp page on resize / data changes.
    const clamped = clampPaginationPage(currentPage(), totalPages());
    if (clamped !== currentPage()) {
      setCurrentPage(clamped);
    }
  });

  // Browser keeps the user pinned to the bottom when content height increases (distFromBottom stays 0).
  // For pagination this feels like a glitch (page 2 -> page 1 scroll jump), so force-preserve scrollY.
  //
  // This adjustment happens during layout, so we force layout first, then restore scroll before paint.
  createRenderEffect(() => {
    const page = currentPage();
    const restore = paginationScrollMemory.consumeRestore(page);
    if (!restore) return;

    if (typeof window === 'undefined') return;
    const desired = restore.scrollY;

    // Force layout so browser applies any scroll compensation before we restore scrollY.
    void document.documentElement.scrollHeight;
    scrollToInstant(desired);
  });

  const visibleEvents = createMemo(() => {
    if (!shouldPaginate()) return props.events;
    return getPaginatedItems(props.events, currentPage(), itemsPerPage());
  });

  const visibleSkeletonCount = createMemo(() => Math.min(skeletonCount(), itemsPerPage()));

  const paginationItems = createMemo(() => buildPaginationItems(totalPages(), currentPage()));

  onMount(() => {
    if (typeof window === 'undefined') return;

    // Pagination depends on viewport width (media-query column count), not just element size.
    window.addEventListener('resize', notifyResize);

    if ('ResizeObserver' in window && gridRef) {
      gridObserver = new ResizeObserver(() => {
        notifyResize();
      });
      gridObserver.observe(gridRef);
    }
  });

  onCleanup(() => {
    if (typeof window !== 'undefined') {
      window.removeEventListener('resize', notifyResize);
    }
    if (gridObserver) {
      gridObserver.disconnect();
      gridObserver = null;
    }
  });

  const goToPage = (page: number) => {
    const clamped = clampPaginationPage(page, totalPages());
    const previousPage = currentPage();
    if (clamped === previousPage) return;
    if (typeof window !== 'undefined') {
      paginationScrollMemory.prepareRestore(previousPage, clamped, window.scrollY);
    }
    setCurrentPage(clamped);
  };

  return (
    <MasonryResizeContext.Provider value={resizeTick}>
      <>
        <div ref={gridRef} class="poster-masonry">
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
              {(event) => (
                <MasonryItem
                  posterId={event.poster_id}
                  initialSpan={masonrySpanStore.get(event.poster_id)}
                  onSpanMeasured={(posterId, span) => {
                    masonrySpanStore.set(posterId, span);
                  }}
                >
                  <PosterCard
                    event={event}
                    onClick={props.onEventClick}
                    onHover={props.onEventHover}
                    hidden={props.activePosterId === event.poster_id}
                  />
                </MasonryItem>
              )}
            </For>
          </Show>
        </div>
        <Show when={shouldPaginate()}>
          <nav class="poster-grid-pagination" aria-label="Poster pages">
            <div class="poster-grid-pagination-bar">
              <Button
                variant="secondary"
                size="icon-sm"
                class="poster-grid-pagination-control"
                onClick={() => goToPage(currentPage() - 1)}
                disabled={currentPage() <= 1}
                aria-label="Previous page"
              >
                <ArrowRightIcon class="poster-grid-pagination-arrow poster-grid-pagination-arrow--prev" />
              </Button>
              <div class="poster-grid-pagination-pages">
                <For each={paginationItems()}>
                  {(item) => (
                    <Show
                      when={item !== 'ellipsis'}
                      fallback={<span class="poster-grid-pagination-ellipsis">...</span>}
                    >
                      <Button
                        variant="ghost"
                        size="icon-sm"
                        class={[
                          'poster-grid-pagination-page',
                          item === currentPage() ? 'poster-grid-pagination-page--active' : '',
                        ]
                          .filter(Boolean)
                          .join(' ')}
                        onClick={() => goToPage(item as number)}
                        aria-label={`Go to page ${item}`}
                        aria-current={item === currentPage() ? 'page' : undefined}
                      >
                        <span class="poster-grid-pagination-page__label">{item}</span>
                      </Button>
                    </Show>
                  )}
                </For>
              </div>
              <Button
                variant="secondary"
                size="icon-sm"
                class="poster-grid-pagination-control"
                onClick={() => goToPage(currentPage() + 1)}
                disabled={currentPage() >= totalPages()}
                aria-label="Next page"
              >
                <ArrowRightIcon class="poster-grid-pagination-arrow" />
              </Button>
            </div>
          </nav>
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

interface MasonryMetrics {
  rowHeight: number;
  rowGap: number;
}

function calculateMasonrySpan(height: number, metrics: MasonryMetrics): number {
  const denominator = metrics.rowHeight + metrics.rowGap;
  if (denominator <= 0) return MASONRY_MIN_SPAN;
  return Math.max(MASONRY_MIN_SPAN, Math.ceil((height + metrics.rowGap) / denominator));
}

function getMasonryMetrics(container: Element): MasonryMetrics {
  const styles = getComputedStyle(container);
  const rowHeight = parseCssNumber(styles.getPropertyValue(MASONRY_ROW_HEIGHT_VAR));
  const rowGap = parseCssNumber(styles.getPropertyValue(MASONRY_GAP_VAR));

  return {
    rowHeight: rowHeight ?? MASONRY_FALLBACK_ROW_HEIGHT,
    rowGap: rowGap ?? MASONRY_FALLBACK_GAP,
  };
}

function parseCssNumber(value: string | null): number | null {
  if (!value) return null;
  const parsed = Number.parseFloat(value);
  return Number.isNaN(parsed) ? null : parsed;
}

interface EmptyStateProps {
  message?: string;
  action?: JSX.Element;
}

export function EmptyState(props: EmptyStateProps) {
  return (
    <div class="col-span-full flex flex-col items-center justify-center py-16 text-center">
      <div class="size-20 mb-6 rounded-full bg-bg-tertiary flex items-center justify-center">
        <svg class="size-10 text-fg-tertiary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="1.5"
            d="M9.172 16.172a4 4 0 015.656 0M9 10h.01M15 10h.01M12 12h.01M12 14a2 2 0 100-4 2 2 0 000 4z"
          />
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            stroke-width="1.5"
            d="M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
          />
        </svg>
      </div>
      <h3 class="text-lg font-semibold text-fg-primary mb-2">No events found</h3>
      <p class="text-fg-tertiary text-sm max-w-md">
        {props.message ?? 'Try adjusting your filters or check back later for new events.'}
      </p>
      <Show when={props.action}>{props.action}</Show>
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
