import { createEffect, createSignal, onCleanup, onMount } from 'solid-js';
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
  let hashRequestId = 0;

  const openEventFromHash = async () => {
    const hash = getUrlHash();
    if (!hash) return;

    const eventsList = events();
    const event = findEventBySlug(eventsList, hash);
    if (event) {
      setExpandedEvent(event);
      openEventHash(hash);
      return;
    }

    const posterId = getPosterIdFromSlug(hash);
    if (!posterId) return;

    const requestId = ++hashRequestId;
    try {
      const token = getAccessToken() || undefined;
      const detail = await fetchEventDetailCached(posterId, token);
      if (!detail || requestId !== hashRequestId) return;
      const summary = createEventSummaryFromDetail(detail);
      setExpandedEvent(summary);
      openEventHash(hash);
    } catch {
      // If fetch fails, keep expansion closed.
    }
  };

  createEffect(() => {
    void openEventFromHash();
  });

  const handleHashChange = () => {
    const hash = getUrlHash();
    if (!hash) {
      setExpandedEvent(null);
    } else {
      void openEventFromHash();
    }
  };

  onMount(() => {
    window.addEventListener('hashchange', handleHashChange);
    onCleanup(() => {
      window.removeEventListener('hashchange', handleHashChange);
    });
  });

  const handleEventClick = (event: EventSummary) => {
    setExpandedEvent(event);
    openEventHash(createEventSlug(event));
  };

  const handleCloseExpansion = () => {
    setExpandedEvent(null);
    closeEventHash();
  };

  return {
    expandedEvent,
    handleEventClick,
    handleCloseExpansion,
  };
}
