import { createMemo, Show } from 'solid-js';
import {
  analyticsSyncState,
  triggerAnalyticsExternalIngest,
  triggerAnalyticsSync,
} from '@/stores/analyticsSync';
import { formatRelativeTime } from '@/utils/date';

export default function SyncStatus() {
  const sync = analyticsSyncState();

  const syncStatus = createMemo(() => sync.status());
  const lastSuccess = createMemo(
    () => syncStatus()?.last_success_at ?? syncStatus()?.finished_at ?? null
  );
  const externalSyncing = createMemo(() => sync.externalSyncing());

  const statusLabel = createMemo(() => {
    if (sync.error()) return 'Sync unavailable';
    const status = syncStatus()?.status;
    if (status === 'running') return 'Syncing…';
    if (status === 'failed') return 'Sync failed';
    if (status === 'success' && lastSuccess()) return `Synced ${formatRelativeTime(lastSuccess()!)}`;
    return 'Not synced';
  });

  const statusTone = createMemo(() => {
    if (sync.error() || syncStatus()?.status === 'failed') return 'error';
    if (syncStatus()?.status === 'running') return 'syncing';
    if (syncStatus()?.status === 'success') return 'success';
    return 'idle';
  });

  return (
    <div class="sync-status" data-tone={statusTone()}>
      <div class="sync-status__indicator" />
      <span class="sync-status__label">{statusLabel()}</span>
      <Show when={!sync.syncing()}>
        <button
          class="sync-status__button"
          type="button"
          onClick={() => void triggerAnalyticsSync()}
          title="Run all rollups"
        >
          <svg
            xmlns="http://www.w3.org/2000/svg"
            fill="none"
            viewBox="0 0 24 24"
            stroke-width="2"
            stroke="currentColor"
            class="size-3.5"
            aria-hidden="true"
          >
            <path
              stroke-linecap="round"
              stroke-linejoin="round"
              d="M16.023 9.348h4.992v-.001M2.985 19.644v-4.992m0 0h4.992m-4.993 0 3.181 3.183a8.25 8.25 0 0 0 13.803-3.7M4.031 9.865a8.25 8.25 0 0 1 13.803-3.7l3.181 3.182m0-4.991v4.99"
            />
          </svg>
        </button>
      </Show>
      <button
        class="sync-status__button"
        type="button"
        disabled={sync.syncing() || externalSyncing()}
        onClick={() => void triggerAnalyticsExternalIngest()}
        title="Run external ingests (Sentry, GA4, GCP, OpenRouter)"
      >
        <svg
          xmlns="http://www.w3.org/2000/svg"
          fill="none"
          viewBox="0 0 24 24"
          stroke-width="2"
          stroke="currentColor"
          class="size-3.5"
          aria-hidden="true"
        >
          <path
            stroke-linecap="round"
            stroke-linejoin="round"
            d="M3 15a4 4 0 0 0 4 4h10a4 4 0 0 0 0-8h-.3a5 5 0 0 0-9.4 1.5H7a4 4 0 0 0-4 2.5m9-7v8m0 0-3-3m3 3 3-3"
          />
        </svg>
      </button>
    </div>
  );
}
