import { createEffect, createMemo, createResource } from 'solid-js';
import type { Accessor } from 'solid-js';
import { fetchEvents } from '@/lib/api';
import type { EventsResponse } from '@localpulse/api-contracts';
import { readEventListCache, writeEventListCache } from '@/lib/cache/eventListCache';

const EVENTS_PAGE_LIMIT = 50;
const EMPTY_EVENTS: EventsResponse['events'] = [];

export function useLandingEventsData(isBrowser: boolean): {
  events: Accessor<EventsResponse['events']>;
  isLoading: Accessor<boolean>;
  error: Accessor<unknown>;
  refetch: () => void;
} {
  const cachedEvents = isBrowser ? readEventListCache() : null;

  const [eventsData, { refetch }] = createResource(
    async (): Promise<EventsResponse> => {
      return await fetchEvents({ limit: EVENTS_PAGE_LIMIT });
    },
    {
      initialValue: cachedEvents ?? undefined,
    }
  );

  createEffect(() => {
    const data = eventsData();
    if (!eventsData.loading && data) {
      writeEventListCache(data);
    }
  });

  return {
    events: createMemo(() => eventsData()?.events ?? EMPTY_EVENTS),
    isLoading: createMemo(() => eventsData.loading),
    error: createMemo(() => eventsData.error),
    refetch: () => {
      void refetch();
    },
  };
}
