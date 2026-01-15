import { createEffect, createMemo, createSignal, onCleanup } from 'solid-js';
import type { Accessor } from 'solid-js';
import { fetchDrafts, type Draft } from '@/lib/api/drafts';
import { getAccessToken } from '@/stores/auth';
import { isModalOpen } from '@/stores/modal';

const POLL_INTERVAL_MS = 30000; // 30 seconds

export interface DraftWithStatus extends Draft {
  status?: 'uploading' | 'processing' | 'ready' | 'failed';
  error_message?: string | null;
}

export interface ReadyDraftsResult {
  drafts: Accessor<DraftWithStatus[]>;
  draftsLoading: Accessor<boolean>;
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
  const isEnabled = () => (enabled ? enabled() : true) && !isModalOpen();

  let lastDrafts: DraftWithStatus[] = [];
  let activeRequest = 0;

  const [drafts, setDrafts] = createSignal<DraftWithStatus[]>([]);
  const [draftsLoading, setDraftsLoading] = createSignal(false);

  const shouldFetch = () => isAuthenticated() && isEnabled() && !!getAccessToken();

  const fetchAndStore = async () => {
    if (!shouldFetch()) {
      return;
    }

    const requestId = ++activeRequest;
    setDraftsLoading(true);

    try {
      const allDrafts = await fetchDrafts();
      if (requestId !== activeRequest) return;
      const withStatus = allDrafts as DraftWithStatus[];
      lastDrafts = withStatus;
      setDrafts(withStatus);
    } catch {
      if (requestId !== activeRequest) return;
      setDrafts(lastDrafts);
    } finally {
      if (requestId === activeRequest) {
        setDraftsLoading(false);
      }
    }
  };

  createEffect(() => {
    if (!shouldFetch()) {
      return;
    }
    void fetchAndStore();
  });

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
        if (!isAuthenticated() || !isEnabled() || !getAccessToken()) {
          if (pollInterval) {
            clearInterval(pollInterval);
            pollInterval = null;
          }
          return;
        }
        void fetchAndStore();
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
    return d.filter((draft) => draft.status === 'ready').length;
  });

  const processingCount = createMemo(() => {
    const d = drafts();
    return d.filter((draft) => draft.status === 'processing').length;
  });

  const hasReadyDrafts = createMemo(() => readyCount() > 0);

  return {
    drafts,
    draftsLoading,
    readyCount,
    hasReadyDrafts,
    processingCount,
    refetch: fetchAndStore,
  };
}
