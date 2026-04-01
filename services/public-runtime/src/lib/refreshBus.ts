import { createSignal } from 'solid-js';

const [refreshTick, setRefreshTick] = createSignal(0);
const [pullRefreshing, setPullRefreshing] = createSignal(false);

/** Reactive signal that increments on each pull-to-refresh trigger. Watch with createEffect/on. */
export const onPullToRefresh = refreshTick;

/** True while a pull-to-refresh is in flight. Use to suppress skeleton loading states. */
export const isPullRefreshing = pullRefreshing;

let pendingResolver: (() => void) | null = null;
let safetyTimer: ReturnType<typeof setTimeout> | null = null;

const SAFETY_TIMEOUT_MS = 5_000;

/** Called by Layout's PTR hook. Returns a promise that resolves when the page calls completeRefresh(). */
export function requestRefresh(): Promise<void> {
  // If a previous refresh is still pending, resolve it first
  if (pendingResolver) {
    pendingResolver();
    pendingResolver = null;
  }
  if (safetyTimer) {
    clearTimeout(safetyTimer);
    safetyTimer = null;
  }

  return new Promise<void>((resolve) => {
    pendingResolver = resolve;
    setPullRefreshing(true);
    setRefreshTick((n) => n + 1);

    // Safety: auto-resolve if page doesn't call completeRefresh
    safetyTimer = setTimeout(() => {
      completeRefresh();
    }, SAFETY_TIMEOUT_MS);
  });
}

/** Called by the subscribing page after its data refetch completes. */
export function completeRefresh(): void {
  if (safetyTimer) {
    clearTimeout(safetyTimer);
    safetyTimer = null;
  }
  pendingResolver?.();
  pendingResolver = null;
  setPullRefreshing(false);
}
