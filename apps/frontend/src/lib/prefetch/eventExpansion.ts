import type { EventSummary } from '@/types/event';
import { prefetchEventDetail } from '@/lib/cache/eventDetails';
import { getNavigatorConnection, shouldPrefetch, type PrefetchConnectionInfo } from './network';

interface EventHoverPrefetcherOptions {
  loadExpansionChunk: () => Promise<unknown>;
  isBrowser?: boolean;
  prefetchDetail?: (posterId: string) => Promise<void>;
  getConnection?: () => PrefetchConnectionInfo | null;
  shouldPrefetch?: (connection: PrefetchConnectionInfo | null) => boolean;
}

export function createEventHoverPrefetcher(
  options: EventHoverPrefetcherOptions
): (event: EventSummary) => void {
  const prefetchedIds = new Set<string>();
  let expansionChunkPrefetched = false;
  const isBrowser = options.isBrowser ?? typeof window !== 'undefined';
  const prefetchDetail = options.prefetchDetail ?? prefetchEventDetail;
  const getConnection = options.getConnection ?? getNavigatorConnection;
  const shouldPrefetchFn = options.shouldPrefetch ?? shouldPrefetch;

  return (event: EventSummary) => {
    if (!isBrowser) {
      return;
    }

    if (!shouldPrefetchFn(getConnection())) {
      return;
    }

    if (!expansionChunkPrefetched) {
      expansionChunkPrefetched = true;
      void options.loadExpansionChunk().catch(() => {
        // Prefetch failures are non-critical and should not block user interactions.
      });
    }

    if (prefetchedIds.has(event.poster_id)) {
      return;
    }

    prefetchedIds.add(event.poster_id);
    void prefetchDetail(event.poster_id);
  };
}
