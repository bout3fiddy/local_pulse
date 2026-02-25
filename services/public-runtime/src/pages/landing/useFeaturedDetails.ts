import { createEffect, createMemo, createResource, createSignal, onCleanup } from 'solid-js';
import { fetchEventDetailsBatchCached } from '@/lib/cache/eventDetails';
import type { EventDetail, EventSummary } from '@/types/event';
import { filterUpcomingEvents, pickRandomEvents, sortEventsByDate } from '@/utils/event';

const FEATURED_CLOCK_TICK_MS = 60 * 1000;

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
  const [referenceNow, setReferenceNow] = createSignal(new Date());

  createEffect(() => {
    const timerId = setInterval(() => {
      setReferenceNow(new Date());
    }, FEATURED_CLOCK_TICK_MS);

    onCleanup(() => {
      clearInterval(timerId);
    });
  });

  const candidateEvents = createMemo(() => {
    const now = referenceNow();
    return sortEventsByDate(filterUpcomingEvents(events(), now));
  });

  const featuredPosterIds = createMemo(() => featuredEvents().map((event) => event.poster_id));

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

  const [featuredDetailsResource] = createResource(
    () => {
      const posterIds = featuredPosterIds();
      return posterIds.length > 0 ? posterIds : null;
    },
    async (posterIds) => {
      if (!posterIds) return null;
      return fetchEventDetailsBatchCached(posterIds);
    },
    { initialValue: null }
  );

  createEffect(() => {
    setFeaturedDetails(featuredDetailsResource());
  });

  return {
    featuredEvents,
    featuredDetails,
  };
}
