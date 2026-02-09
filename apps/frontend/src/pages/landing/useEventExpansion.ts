import { createEffect, createMemo, createResource, createSignal, onCleanup, onMount, untrack } from 'solid-js';
import type { EventSummary } from '@/types/event';
import type { ExpansionAnchor, ExpansionOpenOptions, ExpansionSource } from '@/types/expansion';
import { fetchEventDetailCached } from '@/lib/cache/eventDetails';
import { getAccessToken } from '@/stores/auth';
import {
  createEventSlug,
  findEventBySlug,
  getPosterIdFromSlug,
  getUrlEventSlug,
  canonicalizeEventSlugFromQueryParam,
  openEventHash,
  closeEventHash,
  updateUrlHash,
  createEventSummaryFromDetail,
} from '@/utils/event';

interface EventExpansionState {
  expandedEvent: () => EventSummary | null;
  expansionSource: () => 'grid' | 'featured' | null;
  expansionAnchor: () => ExpansionAnchor | null;
  closing: () => boolean;
  handleEventClick: (event: EventSummary, options?: ExpansionOpenOptions) => void;
  handleCloseExpansion: () => void;
  finishCloseExpansion: () => void;
}

interface EventExpansionOptions {
  loadExpansionChunk?: () => Promise<unknown>;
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
      const posterId = getPosterIdFromSlug(currentHash);
      if (!posterId) return null;
      return { posterId, hash: currentHash, token: getAccessToken() || undefined };
    },
    async (input) => {
      if (!input) return null;
      try {
        const detail = await fetchEventDetailCached(input.posterId, input.token);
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
      openEventHash(currentHash);
      return;
    }

    const detail = hashDetail();
    if (detail?.summary && detail.hash === currentHash) {
      if (!scrollCaptured) captureScrollBeforeOpen();
      setClosing(false);
      setExpandedEvent(detail.summary);
      openEventHash(currentHash);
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
    // External share surfaces (ex: Telegram in-app browser) can be flaky with hash fragments.
    // Support `?event=<slug>` and canonicalize it into a `#<slug>` URL in-place on first load.
    const canonicalized = canonicalizeEventSlugFromQueryParam();
    if (canonicalized) {
      setHash(canonicalized);
    }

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
      openEventHash(slug);
      // Keep internal state in sync with URL (pushState does not trigger hashchange/popstate).
      setHash(slug);
    };

    const source = clickOptions?.source ?? 'grid';
    setExpansionSource(source);
    setExpansionAnchor(
      clickOptions?.anchorEl ? buildAnchor(event.poster_id, source, clickOptions.anchorEl) : null
    );

    // Don't block the animation on JS chunk loading; we can render a staged shell while it loads.
    void options.loadExpansionChunk?.().catch(() => {
      // Best-effort: if preloading fails, still open the modal.
    });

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
    }
  };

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
