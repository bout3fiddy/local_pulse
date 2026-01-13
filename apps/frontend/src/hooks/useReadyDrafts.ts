import { createResource, createEffect, createMemo, onCleanup } from 'solid-js';
import type { Accessor, Resource } from 'solid-js';
import { fetchDrafts, type Draft } from '@/lib/api/drafts';
import { getAccessToken } from '@/stores/auth';

const POLL_INTERVAL_MS = 30000; // 30 seconds

export interface DraftWithStatus extends Draft {
  status?: 'uploading' | 'processing' | 'ready' | 'failed';
  error_message?: string | null;
}

export interface ReadyDraftsResult {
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
 * Drafts are only treated as ready when the backend marks them as such.
 */
export function useReadyDrafts(
  isAuthenticated: Accessor<boolean>,
  enabled?: Accessor<boolean>
): ReadyDraftsResult {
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

  const readyCount = createMemo(() => {
    const d = drafts();
    if (!d) return 0;
    return d.filter((draft) => draft.status === 'ready').length;
  });

  const processingCount = createMemo(() => {
    const d = drafts();
    if (!d) return 0;
    return d.filter((draft) => draft.status === 'processing').length;
  });

  const hasReadyDrafts = createMemo(() => readyCount() > 0);

  return {
    drafts,
    readyCount,
    hasReadyDrafts,
    processingCount,
    refetch,
  };
}
