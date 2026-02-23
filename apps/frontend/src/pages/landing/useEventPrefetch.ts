import { createEffect, createSignal } from 'solid-js';
import { prefetchEventDetailsBatch } from '@/lib/cache/eventDetails';
import { getNavigatorConnection, shouldPrefetch } from '@/lib/prefetch/network';
import type { EventSummary } from '@/types/event';

interface EventPrefetchOptions {
  events: () => EventSummary[];
  isLoading: () => boolean;
  initialPrefetchCount: number;
}

export function useEventPrefetch(options: EventPrefetchOptions): void {
  const [prefetchedInitialDetails, setPrefetchedInitialDetails] = createSignal(false);

  const isBrowser = typeof window !== 'undefined';

  createEffect(() => {
    if (!isBrowser) {
      return;
    }

    if (prefetchedInitialDetails()) {
      return;
    }

    if (options.isLoading() || options.events().length === 0) {
      return;
    }

    if (!shouldPrefetch(getNavigatorConnection())) {
      return;
    }

    const posterIds = options.events()
      .slice(0, options.initialPrefetchCount)
      .map((event) => event.poster_id);

    const schedulePrefetch = () => {
      void prefetchEventDetailsBatch(posterIds);
      setPrefetchedInitialDetails(true);
    };

    if ('requestIdleCallback' in window) {
      window.requestIdleCallback(() => schedulePrefetch());
    } else {
      setTimeout(() => schedulePrefetch(), 0);
    }
  });

}
