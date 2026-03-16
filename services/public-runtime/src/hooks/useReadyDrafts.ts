import { createEffect, createMemo, createResource, createSignal, onCleanup } from 'solid-js';
import type { Accessor } from 'solid-js';
import { fetchDrafts, type Draft } from '@/lib/api/drafts';
import { handleAuthError } from '@/lib/api/authErrors';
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

  let blockedToken: string | null = null;
  const [authBlocked, setAuthBlocked] = createSignal(false);

  const shouldFetch = () =>
    isAuthenticated() && isEnabled() && !!getAccessToken() && !authBlocked();

  createEffect(() => {
    const token = getAccessToken();
    if (!authBlocked()) {
      blockedToken = null;
      return;
    }
    if (!token || token !== blockedToken) {
      blockedToken = null;
      setAuthBlocked(false);
    }
  });

  const sourceKey = (): { token: string } | false => {
    if (!shouldFetch()) return false;
    return { token: getAccessToken()! };
  };

  const [draftsResource, { refetch }] = createResource<DraftWithStatus[], { token: string }>(
    sourceKey,
    async (_source, { value }) => {
      try {
        const allDrafts = await fetchDrafts();
        return allDrafts as DraftWithStatus[];
      } catch (error) {
        if (handleAuthError(error, { notify: false })) {
          blockedToken = getAccessToken();
          setAuthBlocked(true);
          return [];
        }
        // Return previous data on transient errors instead of re-throwing,
        // which would surface as an unhandled rejection from `void refetch()`.
        return value ?? [];
      }
    },
    { initialValue: [] }
  );

  // Set up polling
  let pollInterval: ReturnType<typeof setInterval> | null = null;

  createEffect(() => {
    if (pollInterval) {
      clearInterval(pollInterval);
      pollInterval = null;
    }

    if (shouldFetch()) {
      pollInterval = setInterval(() => {
        if (!shouldFetch()) {
          if (pollInterval) {
            clearInterval(pollInterval);
            pollInterval = null;
          }
          return;
        }
        void refetch();
      }, POLL_INTERVAL_MS);
    }
  });

  onCleanup(() => {
    if (pollInterval) {
      clearInterval(pollInterval);
    }
  });

  const drafts = () => draftsResource.latest ?? [];
  const draftsLoading = () => draftsResource.loading;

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
    refetch: () => void refetch(),
  };
}
