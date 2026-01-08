import { createEffect, createMemo, createSignal } from 'solid-js';
import { fetchEventDetailsBatchCached } from '@/lib/cache/eventDetails';
import type { EventDetail, EventSummary } from '@/types/event';
import { filterUpcomingEvents, pickRandomEvents, sortEventsByDate } from '@/utils/event';

export interface FeaturedDetailsState {
  featuredEvents: () => EventSummary[];
  featuredDetails: () => Record<string, EventDetail> | null;
}

export function useFeaturedDetails(
  events: () => EventSummary[],
  count: number
): FeaturedDetailsState {
  const [featuredEvents, setFeaturedEvents] = createSignal<EventSummary[]>([]);
  const [featuredDetails, setFeaturedDetails] = createSignal<Record<string, EventDetail> | null>(null);

  const candidateEvents = createMemo(() =>
    sortEventsByDate(filterUpcomingEvents(events()))
  );

  const featuredPosterIds = createMemo(() => featuredEvents().map((event) => event.poster_id));

  let requestId = 0;

  createEffect(() => {
    const candidates = candidateEvents();
    if (count <= 0 || candidates.length === 0) {
      setFeaturedEvents([]);
      setFeaturedDetails(null);
      return;
    }

    const current = featuredEvents();
    const candidateMap = new Map(candidates.map((event) => [event.poster_id, event]));
    const retained = current
      .map((event) => candidateMap.get(event.poster_id))
      .filter((event): event is EventSummary => !!event);
    const retainedIds = new Set(retained.map((event) => event.poster_id));

    let next = retained;
    if (next.length < count) {
      const remaining = candidates.filter((event) => !retainedIds.has(event.poster_id));
      next = [...retained, ...pickRandomEvents(remaining, count - retained.length)];
    }

    if (next.length > count) {
      next = next.slice(0, count);
    }

    const sortedNext = sortEventsByDate(next);
    const currentKey = current.map((event) => event.poster_id).join('|');
    const nextKey = sortedNext.map((event) => event.poster_id).join('|');
    if (currentKey !== nextKey) {
      setFeaturedEvents(sortedNext);
    }
  });

  createEffect(() => {
    const posterIds = featuredPosterIds();
    if (posterIds.length === 0) {
      setFeaturedDetails(null);
      return;
    }

    requestId += 1;
    const currentRequest = requestId;
    setFeaturedDetails(null);

    fetchEventDetailsBatchCached(posterIds)
      .then((details) => {
        if (currentRequest !== requestId) return;
        setFeaturedDetails(details);
      })
      .catch(() => {
        if (currentRequest !== requestId) return;
        setFeaturedDetails(null);
      });
  });

  return {
    featuredEvents,
    featuredDetails,
  };
}
