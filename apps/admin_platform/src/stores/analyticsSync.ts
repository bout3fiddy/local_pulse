import { useSyncExternalStore } from 'react';
import type { AnalyticsSyncResponse, ExternalIngestResponse } from '@/lib/analytics';
import { fetchSyncStatus, triggerExternalIngest, triggerSync } from '@/lib/analytics';

export interface AnalyticsSyncState {
  status: AnalyticsSyncResponse | null;
  error: string | null;
  syncing: boolean;
  syncKey: string;
  externalStatus: ExternalIngestResponse | null;
  externalError: string | null;
  externalSyncing: boolean;
}

const listeners = new Set<() => void>();
let state: AnalyticsSyncState = {
  status: null,
  error: null,
  syncing: false,
  syncKey: '',
  externalStatus: null,
  externalError: null,
  externalSyncing: false,
};
let initPromise: Promise<void> | null = null;

function emitChange(): void {
  listeners.forEach((listener) => listener());
}

function setState(next: Partial<AnalyticsSyncState>): void {
  state = { ...state, ...next };
  emitChange();
}

export function getAnalyticsSyncState(): AnalyticsSyncState {
  return state;
}

export function subscribeAnalyticsSync(listener: () => void): () => void {
  listeners.add(listener);
  return () => listeners.delete(listener);
}

export function useAnalyticsSync(): AnalyticsSyncState {
  return useSyncExternalStore(subscribeAnalyticsSync, getAnalyticsSyncState, getAnalyticsSyncState);
}

function updateState(next: AnalyticsSyncResponse | null): void {
  setState({ status: next });
  if (!next) return;
  if (next.status === 'success' && next.last_success_at) {
    setState({ syncKey: next.last_success_at });
  } else if (next.status === 'success' && next.finished_at) {
    setState({ syncKey: next.finished_at });
  }
}

async function refreshStatus(): Promise<void> {
  try {
    const next = await fetchSyncStatus();
    setState({ error: null });
    updateState(next);
    setState({ syncing: next.status === 'running' });
  } catch (err) {
    setState({
      error: err instanceof Error ? err.message : 'Sync status unavailable',
      syncing: false,
    });
  }
}

async function runSync(): Promise<void> {
  try {
    setState({ syncing: true });
    const next = await triggerSync();
    setState({ error: null });
    updateState(next);
  } catch (err) {
    setState({ error: err instanceof Error ? err.message : 'Sync failed' });
  } finally {
    setState({ syncing: false });
  }
}

async function runExternalIngest(day?: string): Promise<void> {
  try {
    setState({ externalSyncing: true });
    const next = await triggerExternalIngest(day);
    setState({ externalStatus: next });
    if (next.status === 'failed') {
      setState({ externalError: next.error_message ?? 'External ingest failed' });
    } else {
      setState({ externalError: null });
      if (next.finished_at) {
        setState({ syncKey: next.finished_at });
      } else {
        setState({ syncKey: new Date().toISOString() });
      }
    }
  } catch (err) {
    setState({
      externalError: err instanceof Error ? err.message : 'External ingest failed',
    });
  } finally {
    setState({ externalSyncing: false });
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
