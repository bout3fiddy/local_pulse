import { hasFreshEventDetail, prefetchEventDetail, prefetchEventDetailsBatch } from '@/lib/cache/eventDetails';
import { getNavigatorConnection, shouldPrefetch } from './network';

const HOVER_PREFETCH_DELAY_MS = 75;
const BATCH_PREFETCH_DELAY_MS = 120;
const BATCH_PREFETCH_SIZE = 8;
const MAX_CONCURRENT_BATCHES = 2;
const VIEWPORT_PREFETCH_ROOT_MARGIN = '600px 0px';
const VIEWPORT_PREFETCH_THRESHOLD = 0.1;

const hoverTimeouts = new Map<string, number>();
const pendingBatchIds = new Set<string>();
let batchTimer: number | null = null;
let activeBatchCount = 0;
let observer: IntersectionObserver | null = null;
const observedIds = new WeakMap<Element, string>();

function canPrefetch(): boolean {
  return shouldPrefetch(getNavigatorConnection());
}

function scheduleBatchFlush(): void {
  if (batchTimer !== null) {
    return;
  }

  batchTimer = window.setTimeout(() => {
    batchTimer = null;
    void flushBatch();
  }, BATCH_PREFETCH_DELAY_MS);
}

async function flushBatch(): Promise<void> {
  if (activeBatchCount >= MAX_CONCURRENT_BATCHES) {
    scheduleBatchFlush();
    return;
  }

  const ids = Array.from(pendingBatchIds)
    .filter((id) => !hasFreshEventDetail(id))
    .slice(0, BATCH_PREFETCH_SIZE);

  if (ids.length === 0) {
    return;
  }

  ids.forEach((id) => pendingBatchIds.delete(id));
  activeBatchCount += 1;

  try {
    await prefetchEventDetailsBatch(ids);
  } finally {
    activeBatchCount -= 1;
    if (pendingBatchIds.size > 0) {
      scheduleBatchFlush();
    }
  }
}

export function queueHoverPrefetch(posterId: string): void {
  if (!canPrefetch() || hasFreshEventDetail(posterId)) {
    return;
  }

  if (hoverTimeouts.has(posterId)) {
    return;
  }

  const timeoutId = window.setTimeout(() => {
    hoverTimeouts.delete(posterId);
    void prefetchEventDetail(posterId);
  }, HOVER_PREFETCH_DELAY_MS);

  hoverTimeouts.set(posterId, timeoutId);
}

export function cancelHoverPrefetch(posterId: string): void {
  const timeoutId = hoverTimeouts.get(posterId);
  if (!timeoutId) {
    return;
  }
  window.clearTimeout(timeoutId);
  hoverTimeouts.delete(posterId);
}

export function queueViewportPrefetch(posterId: string): void {
  if (!canPrefetch() || hasFreshEventDetail(posterId)) {
    return;
  }

  pendingBatchIds.add(posterId);
  if (pendingBatchIds.size >= BATCH_PREFETCH_SIZE) {
    void flushBatch();
    return;
  }

  scheduleBatchFlush();
}

function ensureObserver(): IntersectionObserver {
  if (observer) {
    return observer;
  }

  observer = new IntersectionObserver(
    (entries) => {
      entries.forEach((entry) => {
        if (!entry.isIntersecting) {
          return;
        }

        const posterId = observedIds.get(entry.target);
        if (posterId) {
          queueViewportPrefetch(posterId);
        }

        observer?.unobserve(entry.target);
        observedIds.delete(entry.target);
      });
    },
    {
      rootMargin: VIEWPORT_PREFETCH_ROOT_MARGIN,
      threshold: VIEWPORT_PREFETCH_THRESHOLD,
    }
  );

  return observer;
}

export function observePosterCard(element: Element, posterId: string): void {
  if (!canPrefetch()) {
    return;
  }

  if (typeof IntersectionObserver === 'undefined') {
    queueViewportPrefetch(posterId);
    return;
  }

  const activeObserver = ensureObserver();
  observedIds.set(element, posterId);
  activeObserver.observe(element);
}

export function unobservePosterCard(element: Element): void {
  observer?.unobserve(element);
  observedIds.delete(element);
}

export function resetPrefetchState(): void {
  hoverTimeouts.forEach((timeoutId) => window.clearTimeout(timeoutId));
  hoverTimeouts.clear();
  pendingBatchIds.clear();
  if (batchTimer !== null) {
    window.clearTimeout(batchTimer);
    batchTimer = null;
  }
  activeBatchCount = 0;
}
