import { createEffect, createSignal, onCleanup, onMount } from 'solid-js';
import type { EventSummary } from '@/types/event';
import { createEventSlug, updateUrlHash, getUrlHash, findEventBySlug } from '@/utils/event';

interface EventExpansionState {
  expandedEvent: () => EventSummary | null;
  handleEventClick: (event: EventSummary) => void;
  handleCloseExpansion: () => void;
}

export function useEventExpansion(events: () => EventSummary[]): EventExpansionState {
  const [expandedEvent, setExpandedEvent] = createSignal<EventSummary | null>(null);

  const openEventFromHash = () => {
    const hash = getUrlHash();
    if (!hash) return;

    const eventsList = events();
    if (eventsList.length === 0) return;

    const event = findEventBySlug(eventsList, hash);
    if (event) {
      setExpandedEvent(event);
    }
  };

  createEffect(() => {
    if (events().length > 0) {
      openEventFromHash();
    }
  });

  const handleHashChange = () => {
    const hash = getUrlHash();
    if (!hash) {
      setExpandedEvent(null);
    } else {
      openEventFromHash();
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
    updateUrlHash(createEventSlug(event));
  };

  const handleCloseExpansion = () => {
    setExpandedEvent(null);
    updateUrlHash(null);
  };

  return {
    expandedEvent,
    handleEventClick,
    handleCloseExpansion,
  };
}
