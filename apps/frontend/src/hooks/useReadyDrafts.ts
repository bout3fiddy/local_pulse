import { createResource, createEffect, createSignal, onCleanup } from 'solid-js';
import type { Accessor, Resource } from 'solid-js';
import { fetchDrafts, type Draft } from '@/lib/api/drafts';
import { getAccessToken } from '@/stores/auth';

const POLL_INTERVAL_MS = 30000; // 30 seconds

export interface DraftWithStatus extends Draft {
  status?: 'uploading' | 'processing' | 'ready' | 'failed';
  error_message?: string | null;
}

interface ReadyDraftsResult {
  drafts: Resource<DraftWithStatus[]>;
  readyCount: Accessor<number>;
  hasReadyDrafts: Accessor<boolean>;
  processingCount: Accessor<number>;
  refetch: () => void;
}

/**
 * Hook to track drafts that are ready for review.
 * Polls every 30 seconds when user is authenticated.
 *
 * NOTE: Currently all drafts are treated as "ready" since the backend
 * doesn't have a status field yet. Once backend adds status field,
 * this will filter to only show drafts with status === 'ready'.
 */
export function useReadyDrafts(
  isAuthenticated: Accessor<boolean>,
  enabled?: Accessor<boolean>
): ReadyDraftsResult {
  const [readyCountValue, setReadyCountValue] = createSignal(0);
  const [processingCountValue, setProcessingCountValue] = createSignal(0);
  const isEnabled = () => (enabled ? enabled() : true);

  const [drafts, { refetch }] = createResource(
    () => {
      const token = getAccessToken();
      return isAuthenticated() && isEnabled() && token ? token : null;
    },
    async () => {
      try {
        const allDrafts = await fetchDrafts();
        const withStatus = allDrafts as DraftWithStatus[];
        return withStatus;
      } catch {
        return [];
      }
    }
  );

  // Set up polling
  let pollInterval: ReturnType<typeof setInterval> | null = null;

  createEffect(() => {
    // Clear existing interval
    if (pollInterval) {
      clearInterval(pollInterval);
      pollInterval = null;
    }

    // Only poll if authenticated
    if (isAuthenticated() && isEnabled() && getAccessToken()) {
      pollInterval = setInterval(() => {
        refetch();
      }, POLL_INTERVAL_MS);
    }
  });

  onCleanup(() => {
    if (pollInterval) {
      clearInterval(pollInterval);
    }
  });

  createEffect(() => {
    const d = drafts();
    if (!d) return;
    const ready = d.filter((draft) =>
      draft.status ? draft.status === 'ready' : !!draft.image_storage_path
    ).length;
    const processing = d.filter((draft) => draft.status === 'processing').length;
    setReadyCountValue(ready);
    setProcessingCountValue(processing);
  });

  const readyCount = () => readyCountValue();

  const hasReadyDrafts = () => readyCount() > 0;
  const processingCount = () => processingCountValue();

  return {
    drafts,
    readyCount,
    hasReadyDrafts,
    processingCount,
    refetch,
  };
}
