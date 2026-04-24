import { createEffect, createMemo, createSignal, onCleanup, untrack } from 'solid-js';
import type { Accessor } from 'solid-js';

export interface InfiniteScrollPaginationOptions<T> {
  /** Reactive accessor for the full item list. */
  items: Accessor<T[]>;
  /** Reactive accessor for items-per-page count (recalculated on resize). */
  itemsPerPage: Accessor<number>;
  /** Whether the list is still loading. */
  loading: Accessor<boolean>;
  /**
   * Fires when the visible window advances to within one page of the
   * end of `items()`. The parent is expected to fetch the next server
   * page (if any) and append to `items()`. Idempotent to call — the
   * parent dedupes in-flight fetches and ignores when its own
   * `has_more` flag is false, so the hook never has to know about
   * server-side pagination state itself.
   */
  onLoadMore?: () => void;
}

/** Subset of `InfiniteScrollPagination` a caller needs to persist and
 * restore the "Show More" row count (see `useListScrollRestoration`).
 * Exported separately so prop-drilling callers can type their handle
 * without importing `Accessor<T[]>` / the full hook surface. */
export interface PaginationHandle {
  readonly getVisibleCount: () => number;
  readonly restoreVisibleCount: (count: number) => void;
}

export interface InfiniteScrollPagination<T> extends PaginationHandle {
  visibleItems: Accessor<T[]>;
  visibleCount: Accessor<number>;
  hasMore: Accessor<boolean>;
  showMoreButton: Accessor<boolean>;
  infiniteScrollEnabled: Accessor<boolean>;
  handleShowMore: () => void;
  loadNextPage: () => void;
  /** Bind to a sentinel element ref to auto-load pages on scroll. */
  setupSentinelObserver: (el: HTMLElement) => void;
}

export function useInfiniteScrollPagination<T>(
  options: InfiniteScrollPaginationOptions<T>,
): InfiniteScrollPagination<T> {
  const [infiniteScrollEnabled, setInfiniteScrollEnabled] = createSignal(false);
  // Seed synchronously so the reset effect's first run doesn't clobber an
  // external `restoreVisibleCount` call made from a parent `onMount`.
  const [visibleCount, setVisibleCount] = createSignal(untrack(options.itemsPerPage));
  let sentinelObserver: IntersectionObserver | null = null;

  // Reset visible count on filter/sort changes — but preserve state on the
  // empty→populated transition and on the cache→fresh-fetch transition.
  // On back-nav the resource backing `items()` hands us cached data
  // synchronously; the parent's onMount then calls `restoreVisibleCount`
  // to lift us back to the pre-navigation row count. ~100ms later the
  // fresh fetch resolves with a new array reference for the same list,
  // and without the one-shot suppression below the reset would clobber
  // the restored count right back down to perPage.
  //
  // Seed `prevItems` synchronously (not from the effect's first run) so the
  // first real items change compares against a known baseline, and so the
  // effect's initial tracking pass is a no-op.
  let prevItems: readonly T[] = untrack(options.items);
  let suppressNextReset = false;
  // Bounded timer so a missed cache→fresh-fetch transition (refresh
  // fails, no new array produced) doesn't leak the suppression into
  // the next real filter/tab change. 5s is well past any realistic
  // fresh-fetch latency but short enough to not swallow a user-driven
  // reset.
  let suppressResetTimer: ReturnType<typeof setTimeout> | null = null;
  const clearSuppressTimer = () => {
    if (suppressResetTimer !== null) {
      clearTimeout(suppressResetTimer);
      suppressResetTimer = null;
    }
  };
  createEffect(() => {
    const current = options.items();
    const previous = prevItems;
    prevItems = current;
    if (previous === current || previous.length === 0) return;
    if (suppressNextReset) {
      suppressNextReset = false;
      clearSuppressTimer();
      return;
    }
    // A fresh filter/tab/city switch replaces the head rows, trips the
    // mismatch below, and resets as before. A loadMore append grows
    // `current` by suffix only — keep the user's scrolled window.
    if (current.length > previous.length) {
      let samePrefix = true;
      for (let i = 0; i < previous.length; i += 1) {
        if (current[i] !== previous[i]) {
          samePrefix = false;
          break;
        }
      }
      if (samePrefix) return;
    }
    const perPage = untrack(options.itemsPerPage);
    setVisibleCount(perPage);
    setInfiniteScrollEnabled(false);
  });

  // Re-clamp visible count on viewport resize.
  createEffect(() => {
    const perPage = options.itemsPerPage();
    setVisibleCount((prev) => {
      if (!untrack(infiniteScrollEnabled)) return perPage;
      return Math.max(prev, perPage);
    });
  });

  const hasMore = createMemo(() => visibleCount() < options.items().length);
  const showMoreButton = createMemo(
    () => !options.loading() && hasMore() && !infiniteScrollEnabled(),
  );

  const visibleItems = createMemo(() => {
    const all = options.items();
    if (all.length <= visibleCount()) return all;
    return all.slice(0, visibleCount());
  });

  const loadNextPage = () => {
    const perPage = options.itemsPerPage();
    const items = options.items();
    const next = Math.min(visibleCount() + perPage, items.length);
    setVisibleCount(next);
    if (items.length - next <= perPage) {
      options.onLoadMore?.();
    }
  };

  const handleShowMore = () => {
    setInfiniteScrollEnabled(true);
    loadNextPage();
  };

  const disconnectSentinel = () => {
    sentinelObserver?.disconnect();
    sentinelObserver = null;
  };

  const setupSentinelObserver = (el: HTMLElement) => {
    disconnectSentinel();
    if (typeof window === 'undefined' || typeof window.IntersectionObserver !== 'function') return;
    sentinelObserver = new IntersectionObserver(
      (entries) => {
        if (entries[0]?.isIntersecting && infiniteScrollEnabled() && hasMore()) {
          loadNextPage();
        }
      },
      { rootMargin: '200px' },
    );
    sentinelObserver.observe(el);
  };

  // Disconnect observer when infinite scroll is disabled or no more items.
  createEffect(() => {
    if (!infiniteScrollEnabled() || !hasMore()) {
      disconnectSentinel();
    }
  });

  onCleanup(() => {
    disconnectSentinel();
    clearSuppressTimer();
  });

  const restoreVisibleCount = (count: number) => {
    if (!Number.isFinite(count) || count <= 0) return;
    const perPage = untrack(options.itemsPerPage);
    const total = untrack(options.items).length;
    const clamped = Math.min(Math.max(count, perPage), total || count);
    setVisibleCount(clamped);
    if (clamped > perPage) setInfiniteScrollEnabled(true);
    // Next items-reference change is the fresh-fetch resolving over the
    // cached seed — hold the restored count through that single transition.
    suppressNextReset = true;
    clearSuppressTimer();
    suppressResetTimer = setTimeout(() => {
      suppressNextReset = false;
      suppressResetTimer = null;
    }, 5_000);
  };

  return {
    visibleItems,
    visibleCount,
    hasMore,
    showMoreButton,
    infiniteScrollEnabled,
    handleShowMore,
    loadNextPage,
    setupSentinelObserver,
    restoreVisibleCount,
    getVisibleCount: () => visibleCount(),
  };
}
