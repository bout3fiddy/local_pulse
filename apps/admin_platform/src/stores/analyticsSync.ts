import { createSignal } from 'solid-js';
import type { AnalyticsSyncResponse } from '@/lib/analytics';
import { fetchSyncStatus, triggerSync } from '@/lib/analytics';

const [status, setStatus] = createSignal<AnalyticsSyncResponse | null>(null);
const [error, setError] = createSignal<string | null>(null);
const [syncing, setSyncing] = createSignal(false);
const [syncKey, setSyncKey] = createSignal<string>('');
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

export async function initAnalyticsSync(): Promise<void> {
  if (initPromise) return initPromise;
  initPromise = (async () => {
    await refreshStatus();
  })();
  return initPromise;
}

export async function triggerAnalyticsSync(): Promise<void> {
  await runSync();
}

export async function refreshAnalyticsSync(): Promise<void> {
  await refreshStatus();
}

export function analyticsSyncState() {
  return { status, error, syncing, syncKey };
}
