import { createEffect, createMemo, createResource, createSignal, onCleanup, onMount } from 'solid-js';
import type { EventSummary } from '@/types/event';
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
  createEventSummaryFromDetail,
} from '@/utils/event';

interface EventExpansionState {
  expandedEvent: () => EventSummary | null;
  expansionSource: () => 'grid' | 'featured' | null;
  handleEventClick: (event: EventSummary, options?: { source?: 'grid' | 'featured' }) => void;
  handleCloseExpansion: () => void;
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
  const [hash, setHash] = createSignal(getUrlEventSlug());

  const startViewTransition = (update: () => void) => {
    if (typeof document === 'undefined' || typeof window === 'undefined') {
      update();
      return;
    }
    if (typeof window.matchMedia === 'function' &&
        window.matchMedia('(prefers-reduced-motion: reduce)').matches) {
      update();
      return;
    }
    const doc = document as Document & {
      startViewTransition?: (callback: () => void) => { finished?: Promise<void> } | void;
    };
    if (!doc.startViewTransition) {
      update();
      return;
    }

    const transition = doc.startViewTransition(() => {
      // While a View Transition is running, we disable modal overlay/content entrance animations.
      // This prevents the underlying grid from "showing through" via a second fade-in on top of
      // the view-transition animation.
      const root = document.documentElement;
      // Used by CSS to permanently disable modal keyframe animations for the expansion modal
      // when the browser supports View Transitions. Without this, animations can start after
      // `vt-active` is removed (because `animation` changes from `none` -> keyframes).
      root.classList.add('vt-supported');
      root.classList.add('vt-active');
      update();
    });

    const finished = transition && typeof transition === 'object' ? transition.finished : undefined;
    if (finished && typeof (finished as Promise<void>).finally === 'function') {
      void (finished as Promise<void>).finally(() => {
        document.documentElement.classList.remove('vt-active');
      });
    } else {
      window.setTimeout(() => {
        document.documentElement.classList.remove('vt-active');
      }, 600);
    }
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
      setExpandedEvent(null);
      setExpansionSource(null);
      return;
    }

    const event = resolvedEvent();
    if (event) {
      setExpandedEvent(event);
      openEventHash(currentHash);
      return;
    }

    const detail = hashDetail();
    if (detail?.summary && detail.hash === currentHash) {
      setExpandedEvent(detail.summary);
      openEventHash(currentHash);
    }
  });

  const handleHashChange = () => {
    const slug = getUrlEventSlug();
    if (!slug) {
      setExpandedEvent(null);
      setExpansionSource(null);
    }
    setHash(slug);
  };

  onMount(() => {
    // External share surfaces (ex: Telegram in-app browser) can be flaky with hash fragments.
    // Support `?event=<slug>` and canonicalize it into a `#<slug>` URL in-place on first load.
    const canonicalized = canonicalizeEventSlugFromQueryParam();
    if (canonicalized) {
      setHash(canonicalized);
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
    clickOptions?: { source?: 'grid' | 'featured' }
  ) => {
    const open = () => {
      setExpandedEvent(event);
      openEventHash(createEventSlug(event));
    };

    setExpansionSource(clickOptions?.source ?? 'grid');

    // Don't block the animation on JS chunk loading; we can render a staged shell while it loads.
    void options.loadExpansionChunk?.().catch(() => {
      // Best-effort: if preloading fails, still open the modal.
    });

    startViewTransition(open);
  };

  const handleCloseExpansion = () => {
    startViewTransition(() => {
      setExpandedEvent(null);
      setExpansionSource(null);
      closeEventHash();
    });
  };

  return {
    expandedEvent,
    expansionSource,
    handleEventClick: (event, clickOptions) => handleEventClickInternal(event, clickOptions),
    handleCloseExpansion,
  };
}
