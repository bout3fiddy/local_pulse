import { createEffect, createMemo, createSignal, onCleanup, untrack } from 'solid-js';
import type { Accessor } from 'solid-js';

export interface InfiniteScrollPaginationOptions<T> {
  /** Reactive accessor for the full item list. */
  items: Accessor<T[]>;
  /** Reactive accessor for items-per-page count (recalculated on resize). */
  itemsPerPage: Accessor<number>;
  /** Whether the list is still loading. */
  loading: Accessor<boolean>;
}

export interface InfiniteScrollPagination<T> {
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
  const [visibleCount, setVisibleCount] = createSignal(0);
  let sentinelObserver: IntersectionObserver | null = null;

  // Reset visible count when the source list changes.
  createEffect(() => {
    options.items();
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
    setVisibleCount((prev) => Math.min(prev + perPage, options.items().length));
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

  onCleanup(disconnectSentinel);

  return {
    visibleItems,
    visibleCount,
    hasMore,
    showMoreButton,
    infiniteScrollEnabled,
    handleShowMore,
    loadNextPage,
    setupSentinelObserver,
  };
}
