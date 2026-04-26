import { createEffect, createResource, createSignal } from 'solid-js';
import type { Accessor } from 'solid-js';
import { fetchEvents } from '@/lib/api';
import type { EventsResponse, EventSummary } from '@localpulse/api-contracts';
import { readEventListCache, writeEventListCache } from '@/lib/cache/eventListCache';

/** Wraps the baseline feed's loadMore so it is suppressed whenever
 *  search is active — the pagination hook on the search results would
 *  otherwise fire baseline-feed fetches in the background, so
 *  clearing search would jump to a deeper preloaded state. */
export function gateLoadMoreWhenSearching(
  isSearchActive: () => boolean,
  loadMore: () => void,
): () => void {
  return () => {
    if (isSearchActive()) return;
    loadMore();
  };
}

// First page asks for no `?limit=` — the backend returns every
// upcoming row in one response. `loadMore` only fires if a future
// server-side cap reintroduces `has_more`; this constant sets the
// page size for that path.
const EVENTS_PAGE_LIMIT_FOR_LOAD_MORE = 50;
const EMPTY_EVENTS: EventSummary[] = [];

export interface UseLandingEventsDataResult {
  events: Accessor<EventSummary[]>;
  isLoading: Accessor<boolean>;
  isLoadingMore: Accessor<boolean>;
  hasMore: Accessor<boolean>;
  error: Accessor<unknown>;
  /** Latches when a cursor fetch rejects; cleared on the next loadMore
   *  attempt or a first-page refetch. Consumers can gate auto-retry
   *  effects on this so a persistently-failing endpoint doesn't loop. */
  loadMoreError: Accessor<unknown>;
  refetch: () => void;
  loadMore: () => void;
}

/**
 * Landing feed data — accumulates server pages across loadMore() calls.
 * The cache only snapshots the first page; a full accumulated list can
 * easily exceed storage limits and first-paint hydration is its only
 * job.
 */
export function useLandingEventsData(isBrowser: boolean): UseLandingEventsDataResult {
  const cachedEvents = isBrowser ? readEventListCache() : null;

  const [accumulated, setAccumulated] = createSignal<EventSummary[]>(
    cachedEvents?.events ?? EMPTY_EVENTS,
  );
  const [cursor, setCursor] = createSignal<string | null>(
    cachedEvents?.next_cursor ?? null,
  );
  const [hasMore, setHasMore] = createSignal<boolean>(cachedEvents?.has_more ?? false);
  const [isLoadingMore, setIsLoadingMore] = createSignal<boolean>(false);
  const [loadMoreError, setLoadMoreError] = createSignal<unknown>(null);

  // Generation counter: a `refetch()` while a loadMore is in flight
  // would otherwise let the older page's `.then()` append stale rows
  // onto the freshly-reset list. Each first-page resolution bumps the
  // generation; loadMore snapshots it and drops its response if the
  // number moved while it was waiting.
  let generation = 0;

  const [firstPage, { refetch }] = createResource<EventsResponse>(
    async (): Promise<EventsResponse> => {
      return await fetchEvents();
    },
    cachedEvents ? { initialValue: cachedEvents } : undefined,
  );

  createEffect(() => {
    const data = firstPage();
    // Skip if still loading OR if a refetch errored — with the
    // `initialValue` seed a rejected refetch leaves the previous
    // payload accessible, and treating that as a fresh page would
    // bump `generation` and cancel any in-flight loadMore whose
    // rows the user just scrolled to.
    if (firstPage.loading || firstPage.error || !data) return;
    generation += 1;
    setAccumulated(data.events);
    setCursor(data.next_cursor ?? null);
    setHasMore(data.has_more);
    setLoadMoreError(null);
    writeEventListCache(data);
  });

  const loadMore = (): void => {
    if (isLoadingMore() || !hasMore()) return;
    const nextCursor = cursor();
    if (!nextCursor) return;
    const fetchGen = generation;
    setIsLoadingMore(true);
    setLoadMoreError(null);
    void fetchEvents({ limit: EVENTS_PAGE_LIMIT_FOR_LOAD_MORE, cursor: nextCursor })
      .then((page) => {
        if (fetchGen !== generation) return;
        // Cursor windows can overlap when rows shift between requests;
        // de-dupe by poster_id so the grid doesn't render ghost cards.
        setAccumulated((prev) => {
          const seen = new Set(prev.map((e) => e.poster_id));
          const additions = page.events.filter((e) => !seen.has(e.poster_id));
          return additions.length === 0 ? prev : [...prev, ...additions];
        });
        setCursor(page.next_cursor ?? null);
        setHasMore(page.has_more);
      })
      .catch((err) => {
        // Only surface errors from the current generation — a stale
        // fetch that rejects after a refetch would otherwise block
        // legitimate auto-retry for the fresh state.
        if (fetchGen === generation) setLoadMoreError(err ?? new Error('loadMore failed'));
      })
      .finally(() => {
        // Always clear — holding isLoadingMore when the generation
        // moved would permanently block future loadMore calls and
        // deadlock infinite scroll. Stale responses are already
        // discarded in the then/catch guards above.
        setIsLoadingMore(false);
      });
  };

  return {
    events: accumulated,
    isLoading: () => firstPage.loading,
    isLoadingMore,
    hasMore,
    error: () => firstPage.error,
    loadMoreError,
    refetch: () => {
      // Swallow rejections — Solid captures them on `resource.error`
      // and the UI reacts there. Without this the `Promise` we discard
      // with `void` leaves an unhandled-rejection in tests.
      void Promise.resolve(refetch()).catch(() => {});
    },
    loadMore,
  };
}
