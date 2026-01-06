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
  const [featuredDetails, setFeaturedDetails] = createSignal<Record<string, EventDetail> | null>(null);

  const featuredEvents = createMemo(() =>
    sortEventsByDate(pickRandomEvents(filterUpcomingEvents(events()), count))
  );

  const featuredPosterIds = createMemo(() => featuredEvents().map((event) => event.poster_id));

  let requestId = 0;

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
