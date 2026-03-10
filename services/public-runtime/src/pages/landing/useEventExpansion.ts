import { createEffect, createMemo, createResource, createSignal, onCleanup, onMount, untrack } from 'solid-js';
import type { EventSummary } from '@/types/event';
import type { ExpansionAnchor, ExpansionOpenOptions, ExpansionSource } from '@/types/expansion';
import { fetchEventDetailBySlug } from '@/lib/api/events';
import { getAccessToken } from '@/stores/auth';
import {
  createEventSlug,
  findEventBySlug,
  getUrlEventCitySlug,
  getUrlEventSlug,
  openEventHash,
  closeEventHash,
  updateUrlHash,
  createEventSummaryFromDetail,
} from '@/utils/event';
import { prefetchEventDetailsBatch } from '@/lib/cache/eventDetails';
import { getNavigatorConnection, shouldPrefetch } from '@/lib/prefetch/network';

interface EventExpansionState {
  expandedEvent: () => EventSummary | null;
  expansionSource: () => 'grid' | 'featured' | null;
  expansionAnchor: () => ExpansionAnchor | null;
  closing: () => boolean;
  handleEventClick: (event: EventSummary, options?: ExpansionOpenOptions) => void;
  handleCloseExpansion: () => void;
  finishCloseExpansion: () => void;
}

interface EventExpansionPrefetchOptions {
  initialPrefetchCount: number;
  isLoading: () => boolean;
}

interface EventExpansionOptions {
  onPathChangeWithoutPopstate?: () => void;
  prefetch?: EventExpansionPrefetchOptions;
}

export function useEventExpansion(
  events: () => EventSummary[],
  options: EventExpansionOptions = {}
): EventExpansionState {
  const [expandedEvent, setExpandedEvent] = createSignal<EventSummary | null>(null);
  const [expansionSource, setExpansionSource] = createSignal<'grid' | 'featured' | null>(null);
  const [expansionAnchor, setExpansionAnchor] = createSignal<ExpansionAnchor | null>(null);
  const [closing, setClosing] = createSignal(false);
  const [hash, setHash] = createSignal(getUrlEventSlug());

  let scrollYAtOpen = 0;
  let scrollCaptured = false;
  let previousScrollBehavior: string | null = null;
  let previousScrollRestoration: ScrollRestoration | null = null;

  const captureScrollBeforeOpen = (): void => {
    if (typeof window === 'undefined') return;
    scrollYAtOpen = window.scrollY;
    scrollCaptured = true;
  };

  const parseRadiusPx = (value: string): number => {
    const n = Number.parseFloat(value);
    return Number.isFinite(n) ? n : 0;
  };

  const buildAnchor = (
    posterId: string,
    source: ExpansionSource,
    anchorEl: HTMLElement
  ): ExpansionAnchor => {
    const rect = anchorEl.getBoundingClientRect();
    const styles = getComputedStyle(anchorEl);
    return {
      posterId,
      source,
      rect: {
        top: rect.top,
        left: rect.left,
        width: rect.width,
        height: rect.height,
      },
      radiusPx: parseRadiusPx(styles.borderTopLeftRadius),
    };
  };

  const resolvedEvent = createMemo(() => {
    const currentHash = hash();
    if (!currentHash) return null;
    return findEventBySlug(events(), currentHash) ?? null;
  });

  const [hashDetail] = createResource(
    () => {
      const currentHash = hash();
      if (!currentHash) return null;
      if (resolvedEvent()) return null;
      return {
        citySlug: getUrlEventCitySlug(),
        hash: currentHash,
        token: getAccessToken() || undefined,
      };
    },
    async (input) => {
      if (!input) return null;
      try {
        const detail = await fetchEventDetailBySlug(input.hash, {
          citySlug: input.citySlug,
          token: input.token,
        });
        if (!detail) return null;
        return { summary: createEventSummaryFromDetail(detail), hash: input.hash };
      } catch {
        return null;
      }
    },
    { initialValue: null }
  );

  createEffect(() => {
    const currentHash = hash();
    if (!currentHash) {
      const hasOpenExpansion = untrack(expandedEvent);
      if (hasOpenExpansion) {
        // URL-driven close (ex: back button) should still allow the close animation.
        // Browsers can briefly jump scroll position when the hash changes; restore before we
        // start shrinking the overlay so the background never visibly "teleports".
        if (typeof window !== 'undefined') {
          window.scrollTo({ top: scrollYAtOpen, left: 0, behavior: 'auto' });
        }
        setClosing(true);
        return;
      }

      setClosing(false);
      setExpandedEvent(null);
      setExpansionSource(null);
      setExpansionAnchor(null);
      return;
    }

    const event = resolvedEvent();
    if (event) {
      if (!scrollCaptured) captureScrollBeforeOpen();
      setClosing(false);
      setExpandedEvent(event);
      return;
    }

    const detail = hashDetail();
    if (detail?.summary && detail.hash === currentHash) {
      if (!scrollCaptured) captureScrollBeforeOpen();
      setClosing(false);
      setExpandedEvent(detail.summary);
    }
  });

  createEffect(() => {
    if (!expandedEvent() || typeof window === 'undefined') {
      return;
    }

    // Prefer the click-time captured scroll position. Only fall back to reading it on mount.
    if (!scrollCaptured) {
      scrollYAtOpen = window.scrollY;
      scrollCaptured = true;
    }

    // Prevent visible scroll restoration (back button / history navigation) while the overlay is open.
    // We'll restore scroll ourselves on close (and restore the previous setting).
    if ('scrollRestoration' in history) {
      previousScrollRestoration = history.scrollRestoration;
      history.scrollRestoration = 'manual';
    }

    const html = document.documentElement;
    previousScrollBehavior = html.style.scrollBehavior;
    html.style.scrollBehavior = 'auto';

    onCleanup(() => {
      // Ensure we return to the exact same underlying scroll position (no "top then smooth scroll down").
      window.scrollTo({ top: scrollYAtOpen, left: 0, behavior: 'auto' });

      if (previousScrollRestoration) {
        history.scrollRestoration = previousScrollRestoration;
      }

      previousScrollRestoration = null;
      html.style.scrollBehavior = previousScrollBehavior ?? '';
      previousScrollBehavior = null;
    });
  });

  const handleHashChange = () => {
    const slug = getUrlEventSlug();
    setHash(slug);
  };

  onMount(() => {
    // Some integrations will drop the initial hash fragment during the first load.
    // Restore it if we already captured an event slug (so deep links still work).
    if (!window.location.hash) {
      const slug = untrack(hash);
      if (slug) {
        updateUrlHash(slug);
      }
    }

    window.addEventListener('hashchange', handleHashChange);
    window.addEventListener('popstate', handleHashChange);
    onCleanup(() => {
      window.removeEventListener('hashchange', handleHashChange);
      window.removeEventListener('popstate', handleHashChange);
    });
  });

  const handleEventClickInternal = (
    event: EventSummary,
    clickOptions?: ExpansionOpenOptions
  ) => {
    const open = () => {
      const slug = createEventSlug(event);
      captureScrollBeforeOpen();
      setClosing(false);
      setExpandedEvent(event);
      openEventHash(slug, event);
      // Keep internal state in sync with URL (pushState does not trigger popstate).
      setHash(slug);
    };

    const source = clickOptions?.source ?? 'grid';
    setExpansionSource(source);
    setExpansionAnchor(
      clickOptions?.anchor
      ?? (clickOptions?.anchorEl ? buildAnchor(event.poster_id, source, clickOptions.anchorEl) : null)
    );

    open();
  };

  const handleCloseExpansion = () => {
    // Let the overlay run an exit animation and call finishCloseExpansion afterwards.
    setClosing(true);
    const shouldBack =
      typeof history !== 'undefined' &&
      history.state &&
      typeof history.state === 'object' &&
      'lpEvent' in (history.state as Record<string, unknown>);
    closeEventHash();
    // If `closeEventHash()` used `pushState(...)` (no popstate), sync state immediately.
    // If it used `history.back()`, let popstate/hashchange drive `hash` updates so we restore
    // scroll at the correct time (after the browser's own restoration).
    if (!shouldBack) {
      setHash('');
      options.onPathChangeWithoutPopstate?.();
    }
  };

  // --- Prefetch logic (inlined from useEventPrefetch) ---
  if (options.prefetch) {
    const prefetchConfig = options.prefetch;
    const isBrowserPrefetch = typeof window !== 'undefined';
    const prefetchedBatchKeys = new Set<string>();

    let scheduledBatchKey: string | null = null;
    let scheduledToken = 0;
    let scheduledPrefetchHandle: { type: 'idle' | 'timeout'; id: number | ReturnType<typeof setTimeout> } | null = null;

    const clearScheduledPrefetch = () => {
      scheduledToken += 1;

      if (!isBrowserPrefetch || !scheduledPrefetchHandle) {
        scheduledBatchKey = null;
        scheduledPrefetchHandle = null;
        return;
      }

      const handle = scheduledPrefetchHandle;
      scheduledPrefetchHandle = null;
      scheduledBatchKey = null;

      if (handle.type === 'idle') {
        if ('cancelIdleCallback' in window) {
          window.cancelIdleCallback(handle.id as number);
        }
        return;
      }

      clearTimeout(handle.id as ReturnType<typeof setTimeout>);
    };

    onCleanup(() => {
      clearScheduledPrefetch();
    });

    createEffect(() => {
      if (!isBrowserPrefetch) {
        return;
      }

      const currentEvents = events();

      if (prefetchConfig.isLoading() || currentEvents.length === 0) {
        clearScheduledPrefetch();
        return;
      }

      if (!shouldPrefetch(getNavigatorConnection())) {
        clearScheduledPrefetch();
        return;
      }

      const posterIds = currentEvents
        .slice(0, prefetchConfig.initialPrefetchCount)
        .map((event) => event.poster_id);
      const batchKey = buildPosterBatchKey(posterIds);

      if (!batchKey) {
        clearScheduledPrefetch();
        return;
      }

      if (prefetchedBatchKeys.has(batchKey)) {
        if (scheduledBatchKey === batchKey) {
          clearScheduledPrefetch();
        }
        return;
      }

      if (scheduledBatchKey === batchKey) {
        return;
      }

      clearScheduledPrefetch();
      scheduledBatchKey = batchKey;
      const token = scheduledToken + 1;
      scheduledToken = token;

      const schedulePrefetch = () => {
        if (scheduledToken !== token) {
          return;
        }

        scheduledPrefetchHandle = null;
        scheduledBatchKey = null;
        prefetchedBatchKeys.add(batchKey);
        void prefetchEventDetailsBatch(posterIds);
      };

      if ('requestIdleCallback' in window) {
        const idleId = window.requestIdleCallback(() => schedulePrefetch());
        scheduledPrefetchHandle = {
          type: 'idle',
          id: idleId,
        };
      } else {
        const timeoutId = setTimeout(() => schedulePrefetch(), 0);
        scheduledPrefetchHandle = {
          type: 'timeout',
          id: timeoutId,
        };
      }
    });
  }

  return {
    expandedEvent,
    expansionSource,
    expansionAnchor,
    closing,
    handleEventClick: (event, clickOptions) => handleEventClickInternal(event, clickOptions),
    handleCloseExpansion,
    finishCloseExpansion: () => {
      setClosing(false);
      setExpandedEvent(null);
      setExpansionSource(null);
      setExpansionAnchor(null);
      scrollYAtOpen = 0;
      scrollCaptured = false;
    },
  };
}

function buildPosterBatchKey(posterIds: string[]): string {
  return [...new Set(posterIds)].sort().join('|');
}
