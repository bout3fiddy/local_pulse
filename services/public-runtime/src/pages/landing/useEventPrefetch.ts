import { createEffect, onCleanup } from 'solid-js';
import { prefetchEventDetailsBatch } from '@/lib/cache/eventDetails';
import { getNavigatorConnection, shouldPrefetch } from '@/lib/prefetch/network';
import type { EventSummary } from '@/types/event';

interface EventPrefetchOptions {
  events: () => EventSummary[];
  isLoading: () => boolean;
  initialPrefetchCount: number;
}

interface ScheduledPrefetchHandle {
  type: 'idle' | 'timeout';
  id: number | ReturnType<typeof setTimeout>;
}

function buildPosterBatchKey(posterIds: string[]): string {
  return [...new Set(posterIds)].sort().join('|');
}

export function useEventPrefetch(options: EventPrefetchOptions): void {
  const isBrowser = typeof window !== 'undefined';
  const prefetchedBatchKeys = new Set<string>();

  let scheduledBatchKey: string | null = null;
  let scheduledToken = 0;
  let scheduledPrefetchHandle: ScheduledPrefetchHandle | null = null;

  const clearScheduledPrefetch = () => {
    scheduledToken += 1;

    if (!isBrowser || !scheduledPrefetchHandle) {
      scheduledBatchKey = null;
      scheduledPrefetchHandle = null;
      return;
    }

    const handle = scheduledPrefetchHandle;
    scheduledPrefetchHandle = null;
    scheduledBatchKey = null;

    if (handle.type === 'idle') {
      if ('cancelIdleCallback' in window) {
        window.cancelIdleCallback(handle.id as number);
      }
      return;
    }

    clearTimeout(handle.id as ReturnType<typeof setTimeout>);
  };

  onCleanup(() => {
    clearScheduledPrefetch();
  });

  createEffect(() => {
    if (!isBrowser) {
      return;
    }

    const events = options.events();

    if (options.isLoading() || events.length === 0) {
      clearScheduledPrefetch();
      return;
    }

    if (!shouldPrefetch(getNavigatorConnection())) {
      clearScheduledPrefetch();
      return;
    }

    const posterIds = events
      .slice(0, options.initialPrefetchCount)
      .map((event) => event.poster_id);
    const batchKey = buildPosterBatchKey(posterIds);

    if (!batchKey) {
      clearScheduledPrefetch();
      return;
    }

    if (prefetchedBatchKeys.has(batchKey)) {
      if (scheduledBatchKey === batchKey) {
        clearScheduledPrefetch();
      }
      return;
    }

    if (scheduledBatchKey === batchKey) {
      return;
    }

    clearScheduledPrefetch();
    scheduledBatchKey = batchKey;
    const token = scheduledToken + 1;
    scheduledToken = token;

    const schedulePrefetch = () => {
      if (scheduledToken !== token) {
        return;
      }

      scheduledPrefetchHandle = null;
      scheduledBatchKey = null;
      prefetchedBatchKeys.add(batchKey);
      void prefetchEventDetailsBatch(posterIds);
    };

    if ('requestIdleCallback' in window) {
      const idleId = window.requestIdleCallback(() => schedulePrefetch());
      scheduledPrefetchHandle = {
        type: 'idle',
        id: idleId,
      };
    } else {
      const timeoutId = setTimeout(() => schedulePrefetch(), 0);
      scheduledPrefetchHandle = {
        type: 'timeout',
        id: timeoutId,
      };
    }
  });
}
