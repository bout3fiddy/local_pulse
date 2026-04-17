import { createSignal, createMemo, onCleanup } from 'solid-js';
import type { Accessor } from 'solid-js';
import type { EventSummary } from '@localpulse/api-contracts';
import { isEventToday } from '@/utils/event';

/**
 * Shared clock signal — one 60s timer for the entire app, ref-counted.
 * All createTodayStatus consumers derive from this single signal.
 */
const [sharedNow, setSharedNow] = createSignal(Date.now());
let refCount = 0;
let timer: ReturnType<typeof setTimeout> | null = null;

function startClock() {
  if (timer !== null) return;
  function tick() {
    setSharedNow(Date.now());
    timer = setTimeout(tick, 60_000);
  }
  timer = setTimeout(tick, 60_000);
}

function stopClock() {
  if (timer !== null) {
    clearTimeout(timer);
    timer = null;
  }
}

export function createTodayStatus(
  event: Accessor<EventSummary | null | undefined>,
): Accessor<boolean> {
  refCount++;
  if (refCount === 1) startClock();

  onCleanup(() => {
    refCount--;
    if (refCount === 0) stopClock();
  });

  return createMemo(() => {
    const ev = event();
    if (!ev) return false;
    return isEventToday(ev, new Date(sharedNow()));
  });
}
