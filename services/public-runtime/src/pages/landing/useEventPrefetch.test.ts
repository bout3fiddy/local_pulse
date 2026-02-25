import { createRoot, createSignal } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { EventSummary } from '@/types/event';
import { useEventPrefetch } from './useEventPrefetch';

const prefetchEventDetailsBatchMock = vi.fn();
const shouldPrefetchMock = vi.fn();

vi.mock('@/lib/cache/eventDetails', () => ({
  prefetchEventDetailsBatch: (...args: unknown[]) => prefetchEventDetailsBatchMock(...args),
}));

vi.mock('@/lib/prefetch/network', () => ({
  getNavigatorConnection: () => ({ effectiveType: '4g' }),
  shouldPrefetch: (...args: unknown[]) => shouldPrefetchMock(...args),
}));

type WindowWithIdleCallbacks = Window & {
  requestIdleCallback: (callback: () => void) => number;
  cancelIdleCallback: (id: number) => void;
};

const BASE_EVENT: EventSummary = {
  poster_id: 'poster-1',
  title: 'Test Event',
  schedule: null,
  event_datetime: null,
  event_datetimes: null,
  location: null,
  venue_name: null,
  venue_city: null,
  venue_maps_url: null,
  performers: null,
  pricing: null,
  overall_theme: null,
  atmosphere: null,
  atmosphere_tags: null,
  event_type: null,
  poster_url: '/poster.jpg',
  poster_media: [],
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,
  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
};

const buildEvent = (posterId: string): EventSummary => ({
  ...BASE_EVENT,
  poster_id: posterId,
  title: `Event ${posterId}`,
  poster_url: `/poster-${posterId}.jpg`,
});

const flushEffects = async () => {
  await Promise.resolve();
};

describe('useEventPrefetch', () => {
  let idleCallbacks = new Map<number, () => void>();
  let nextIdleId = 1;
  let requestIdleCallbackMock = vi.fn();
  let cancelIdleCallbackMock = vi.fn();

  beforeEach(() => {
    prefetchEventDetailsBatchMock.mockReset();
    shouldPrefetchMock.mockReset();
    shouldPrefetchMock.mockReturnValue(true);

    idleCallbacks = new Map<number, () => void>();
    nextIdleId = 1;

    requestIdleCallbackMock = vi.fn((callback: () => void) => {
      const id = nextIdleId++;
      idleCallbacks.set(id, callback);
      return id;
    });

    cancelIdleCallbackMock = vi.fn((id: number) => {
      idleCallbacks.delete(id);
    });

    const idleWindow = window as unknown as WindowWithIdleCallbacks;
    idleWindow.requestIdleCallback = requestIdleCallbackMock;
    idleWindow.cancelIdleCallback = cancelIdleCallbackMock;
  });

  it('prevents duplicate scheduling for the same poster-id batch', async () => {
    const initialEvents = [buildEvent('poster-1'), buildEvent('poster-2')];
    let setEvents: (next: EventSummary[]) => void = () => undefined;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      const [eventsSignal, setEventsSignal] = createSignal(initialEvents);
      const [isLoading] = createSignal(false);

      setEvents = (next) => {
        setEventsSignal(next);
      };

      useEventPrefetch({
        events: eventsSignal,
        isLoading,
        initialPrefetchCount: 2,
      });
    });

    await flushEffects();
    expect(requestIdleCallbackMock).toHaveBeenCalledTimes(1);

    setEvents([...initialEvents]);
    await flushEffects();
    expect(requestIdleCallbackMock).toHaveBeenCalledTimes(1);

    const firstIdleId = [...idleCallbacks.keys()][0];
    const scheduledCallback = idleCallbacks.get(firstIdleId);
    expect(scheduledCallback).toBeDefined();

    idleCallbacks.delete(firstIdleId);
    scheduledCallback?.();
    await flushEffects();

    expect(prefetchEventDetailsBatchMock).toHaveBeenCalledTimes(1);
    expect(prefetchEventDetailsBatchMock).toHaveBeenCalledWith(['poster-1', 'poster-2']);

    setEvents([...initialEvents]);
    await flushEffects();
    expect(requestIdleCallbackMock).toHaveBeenCalledTimes(1);

    dispose();
  });

  it('schedules a new poster-id batch and prevents stale callbacks from running', async () => {
    const firstBatch = [buildEvent('poster-1'), buildEvent('poster-2')];
    const secondBatch = [buildEvent('poster-3'), buildEvent('poster-4')];
    let setEvents: (next: EventSummary[]) => void = () => undefined;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      const [eventsSignal, setEventsSignal] = createSignal(firstBatch);
      const [isLoading] = createSignal(false);

      setEvents = (next) => {
        setEventsSignal(next);
      };

      useEventPrefetch({
        events: eventsSignal,
        isLoading,
        initialPrefetchCount: 2,
      });
    });

    await flushEffects();
    expect(requestIdleCallbackMock).toHaveBeenCalledTimes(1);

    const firstIdleId = [...idleCallbacks.keys()][0];
    const staleCallback = idleCallbacks.get(firstIdleId);
    expect(staleCallback).toBeDefined();

    setEvents(secondBatch);
    await flushEffects();

    expect(cancelIdleCallbackMock).toHaveBeenCalledWith(firstIdleId);
    expect(requestIdleCallbackMock).toHaveBeenCalledTimes(2);

    const secondIdleId = [...idleCallbacks.keys()][0];
    const nextBatchCallback = idleCallbacks.get(secondIdleId);
    expect(nextBatchCallback).toBeDefined();

    staleCallback?.();
    idleCallbacks.delete(secondIdleId);
    nextBatchCallback?.();
    await flushEffects();

    expect(prefetchEventDetailsBatchMock).toHaveBeenCalledTimes(1);
    expect(prefetchEventDetailsBatchMock).toHaveBeenCalledWith(['poster-3', 'poster-4']);

    dispose();
  });
});
