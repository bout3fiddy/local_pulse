import { createEffect, createMemo, createResource, createSignal, onCleanup, onMount } from 'solid-js';
import type { EventSummary } from '@/types/event';
import { fetchEventDetailCached } from '@/lib/cache/eventDetails';
import { getAccessToken } from '@/stores/auth';
import {
  createEventSlug,
  findEventBySlug,
  getPosterIdFromSlug,
  getUrlHash,
  openEventHash,
  closeEventHash,
  createEventSummaryFromDetail,
} from '@/utils/event';

interface EventExpansionState {
  expandedEvent: () => EventSummary | null;
  handleEventClick: (event: EventSummary) => void;
  handleCloseExpansion: () => void;
}

export function useEventExpansion(events: () => EventSummary[]): EventExpansionState {
  const [expandedEvent, setExpandedEvent] = createSignal<EventSummary | null>(null);
  const [hash, setHash] = createSignal(getUrlHash());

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
      startViewTransition?: (callback: () => void) => void;
    };
    if (!doc.startViewTransition) {
      update();
      return;
    }
    doc.startViewTransition(() => {
      update();
    });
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
    const hash = getUrlHash();
    if (!hash) {
      setExpandedEvent(null);
    }
    setHash(hash);
  };

  onMount(() => {
    window.addEventListener('hashchange', handleHashChange);
    onCleanup(() => {
      window.removeEventListener('hashchange', handleHashChange);
    });
  });

  const handleEventClick = (event: EventSummary) => {
    startViewTransition(() => {
      setExpandedEvent(event);
      openEventHash(createEventSlug(event));
    });
  };

  const handleCloseExpansion = () => {
    startViewTransition(() => {
      setExpandedEvent(null);
      closeEventHash();
    });
  };

  return {
    expandedEvent,
    handleEventClick,
    handleCloseExpansion,
  };
}
