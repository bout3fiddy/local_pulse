import { createSignal } from 'solid-js';
import type { AnalyticsSyncResponse, ExternalIngestResponse } from '@/lib/analytics';
import { fetchSyncStatus, triggerExternalIngest, triggerSync } from '@/lib/analytics';

const [status, setStatus] = createSignal<AnalyticsSyncResponse | null>(null);
const [error, setError] = createSignal<string | null>(null);
const [syncing, setSyncing] = createSignal(false);
const [syncKey, setSyncKey] = createSignal<string>('');
const [externalStatus, setExternalStatus] = createSignal<ExternalIngestResponse | null>(null);
const [externalError, setExternalError] = createSignal<string | null>(null);
const [externalSyncing, setExternalSyncing] = createSignal(false);
let initPromise: Promise<void> | null = null;

function updateState(next: AnalyticsSyncResponse | null): void {
  setStatus(next);
  if (!next) return;
  if (next.status === 'success' && next.last_success_at) {
    setSyncKey(next.last_success_at);
  } else if (next.status === 'success' && next.finished_at) {
    setSyncKey(next.finished_at);
  }
}

async function refreshStatus(): Promise<void> {
  try {
    const next = await fetchSyncStatus();
    setError(null);
    updateState(next);
    setSyncing(next.status === 'running');
  } catch (err) {
    setError(err instanceof Error ? err.message : 'Sync status unavailable');
    setSyncing(false);
  }
}

async function runSync(): Promise<void> {
  try {
    setSyncing(true);
    const next = await triggerSync();
    setError(null);
    updateState(next);
  } catch (err) {
    setError(err instanceof Error ? err.message : 'Sync failed');
  } finally {
    setSyncing(false);
  }
}

async function runExternalIngest(day?: string): Promise<void> {
  try {
    setExternalSyncing(true);
    const next = await triggerExternalIngest(day);
    setExternalStatus(next);
    if (next.status === 'failed') {
      setExternalError(next.error_message ?? 'External ingest failed');
    } else {
      setExternalError(null);
      if (next.finished_at) {
        setSyncKey(next.finished_at);
      } else {
        setSyncKey(new Date().toISOString());
      }
    }
  } catch (err) {
    setExternalError(err instanceof Error ? err.message : 'External ingest failed');
  } finally {
    setExternalSyncing(false);
  }
}

async function runFullSync(): Promise<void> {
  await runSync();
  await runExternalIngest();
}

export async function initAnalyticsSync(): Promise<void> {
  if (initPromise) return initPromise;
  initPromise = (async () => {
    await refreshStatus();
  })();
  return initPromise;
}

export async function triggerAnalyticsSync(): Promise<void> {
  await runFullSync();
}

export async function triggerAnalyticsExternalIngest(day?: string): Promise<void> {
  await runExternalIngest(day);
}

export async function refreshAnalyticsSync(): Promise<void> {
  await refreshStatus();
}

export function analyticsSyncState() {
  return {
    status,
    error,
    syncing,
    syncKey,
    externalStatus,
    externalError,
    externalSyncing,
  };
}
