import { createRoot, createSignal } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useEventExpansion } from './useEventExpansion';
import type { EventSummary } from '@/types/event';

const createEventSlugMock = vi.hoisted(() => vi.fn());
const getUrlEventSlugMock = vi.hoisted(() => vi.fn());
const getUrlEventCitySlugMock = vi.hoisted(() => vi.fn());
const findEventBySlugMock = vi.hoisted(() => vi.fn());
const openEventHashMock = vi.hoisted(() => vi.fn());
const closeEventHashMock = vi.hoisted(() => vi.fn());
const updateUrlHashMock = vi.hoisted(() => vi.fn());
const createEventSummaryFromDetailMock = vi.hoisted(() => vi.fn());
const fetchEventDetailBySlugMock = vi.hoisted(() => vi.fn());
const prefetchEventDetailsBatchMock = vi.hoisted(() => vi.fn());
const shouldPrefetchMock = vi.hoisted(() => vi.fn());

vi.mock('@/utils/event', () => ({
  createEventSlug: (event: EventSummary) => createEventSlugMock(event),
  getUrlEventSlug: () => getUrlEventSlugMock(),
  getUrlEventCitySlug: () => getUrlEventCitySlugMock(),
  findEventBySlug: (events: EventSummary[], slug: string) => findEventBySlugMock(events, slug),
  openEventHash: (slug: string, event?: EventSummary) => openEventHashMock(slug, event),
  closeEventHash: () => closeEventHashMock(),
  updateUrlHash: (slug: string | null) => updateUrlHashMock(slug),
  createEventSummaryFromDetail: (detail: unknown) => createEventSummaryFromDetailMock(detail),
}));

vi.mock('@/lib/api/events', () => ({
  fetchEventDetailBySlug: (...args: unknown[]) => fetchEventDetailBySlugMock(...args),
}));

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => 'token-123',
  isAuthBypassed: () => false,
}));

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

const buildEvent = (posterId: string): EventSummary => ({
  poster_id: posterId,
  title: `Event ${posterId}`,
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
  poster_url: `/api/posters/${posterId}.jpg`,
  poster_media: [],
  is_recurring: false,
  recurrence_pattern: null,
  is_multi_day: false,
  is_series_instance: false,
  series_name: null,
  is_rejected: false,
  rejection_reason: null,
  rejection_details: null,
});

describe('useEventExpansion', () => {
  it('opens from hash and handles events', () => {
    const eventA = buildEvent('1');
    const eventB = buildEvent('2');
    createEventSlugMock.mockReturnValueOnce('slug-2');
    getUrlEventSlugMock.mockReturnValue('slug-1');
    getUrlEventCitySlugMock.mockReturnValue('amsterdam');

    findEventBySlugMock.mockImplementation((_events: EventSummary[], slug: string) => {
      if (slug === 'slug-1') return eventA;
      if (slug === 'slug-2') return eventB;
      return null;
    });

    let state!: ReturnType<typeof useEventExpansion>;
    let dispose = () => {};
    const [events, setEvents] = createSignal<EventSummary[]>([]);

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useEventExpansion(events);
    });

    setEvents([eventA, eventB]);

    expect(state.expandedEvent()).toEqual(eventA);
    expect(openEventHashMock).not.toHaveBeenCalled();

    state.handleEventClick(eventB);
    expect(state.expandedEvent()).toEqual(eventB);
    expect(openEventHashMock).toHaveBeenCalledWith('slug-2', eventB);

    state.handleCloseExpansion();
    expect(closeEventHashMock).toHaveBeenCalled();
    state.finishCloseExpansion();
    expect(state.expandedEvent()).toBeNull();

    getUrlEventSlugMock.mockReturnValue('');
    window.dispatchEvent(new HashChangeEvent('hashchange'));
    expect(state.expandedEvent()).toBeNull();

    dispose();
  });

  it('fetches event detail when hash is not in list', async () => {
    const detailEvent = buildEvent('detail-1');
    const detail = {
      poster: { poster_id: 'detail-1', compiled_pulse_script: '# Detail' },
      event: { ...detailEvent, title: 'Detail' },
      performers: [],
      venue: null,
      poster_url: '/poster.jpg',
      poster_media: [],
    };

    getUrlEventSlugMock.mockReturnValue('detail-1');
    getUrlEventCitySlugMock.mockReturnValue('amsterdam');

    findEventBySlugMock.mockReturnValue(null);
    fetchEventDetailBySlugMock.mockResolvedValue(detail);
    createEventSummaryFromDetailMock.mockReturnValue(detailEvent);

    const flushMicrotasks = async () => {
      await Promise.resolve();
      await Promise.resolve();
    };

    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const [events] = createSignal<EventSummary[]>([]);
        const state = useEventExpansion(events);

        await flushMicrotasks();

        expect(fetchEventDetailBySlugMock).toHaveBeenCalledWith('detail-1', {
          citySlug: 'amsterdam',
          token: 'token-123',
        });
        expect(state.expandedEvent()).toEqual(detailEvent);
        dispose();
        resolve();
      });
    });
  });

  it('syncs external path consumers when close uses pushState without popstate', () => {
    const eventA = buildEvent('1');
    const syncPathMock = vi.fn();
    getUrlEventSlugMock.mockReturnValue('slug-1');
    getUrlEventCitySlugMock.mockReturnValue('amsterdam');

    findEventBySlugMock.mockReturnValue(eventA);

    let state!: ReturnType<typeof useEventExpansion>;
    let dispose = () => {};
    const [events] = createSignal<EventSummary[]>([eventA]);

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useEventExpansion(events, {
        onPathChangeWithoutPopstate: syncPathMock,
      });
    });

    state.handleCloseExpansion();

    expect(syncPathMock).toHaveBeenCalledTimes(1);
    dispose();
  });

  it('uses a precomputed anchor without measuring the anchor element again', () => {
    const event = buildEvent('1');
    const anchorEl = document.createElement('button');
    const rectSpy = vi.fn();
    const originalGetComputedStyle = window.getComputedStyle;
    const getComputedStyleMock = vi.fn(
      () => ({ borderTopLeftRadius: '0px' }) as unknown as CSSStyleDeclaration
    );
    Object.defineProperty(window, 'getComputedStyle', {
      configurable: true,
      value: getComputedStyleMock,
    });
    Object.defineProperty(anchorEl, 'getBoundingClientRect', {
      configurable: true,
      value: rectSpy,
    });

    createEventSlugMock.mockReturnValue('slug-1');
    getUrlEventSlugMock.mockReturnValue('');
    getUrlEventCitySlugMock.mockReturnValue('amsterdam');
    findEventBySlugMock.mockReturnValue(null);

    const anchor = {
      posterId: event.poster_id,
      source: 'featured' as const,
      rect: { top: 8, left: 16, width: 240, height: 320 },
      radiusPx: 18,
    };

    let state!: ReturnType<typeof useEventExpansion>;
    let dispose: () => void = () => undefined;

    try {
      createRoot((cleanup) => {
        dispose = cleanup;
        const [events] = createSignal<EventSummary[]>([event]);
        state = useEventExpansion(events);
      });

      state.handleEventClick(event, {
        source: 'featured',
        anchor,
        anchorEl,
      });

      expect(state.expansionAnchor()).toEqual(anchor);
      expect(rectSpy).not.toHaveBeenCalled();
      expect(getComputedStyleMock).not.toHaveBeenCalled();
    } finally {
      dispose();
      Object.defineProperty(window, 'getComputedStyle', {
        configurable: true,
        value: originalGetComputedStyle,
      });
    }
  });
});

// --- Prefetch tests (merged from useEventPrefetch) ---

const flushEffects = async () => {
  await Promise.resolve();
};

describe('useEventExpansion prefetch', () => {
  let idleCallbacks = new Map<number, () => void>();
  let nextIdleId = 1;
  let requestIdleCallbackMock = vi.fn();
  let cancelIdleCallbackMock = vi.fn();

  beforeEach(() => {
    prefetchEventDetailsBatchMock.mockReset();
    shouldPrefetchMock.mockReset();
    shouldPrefetchMock.mockReturnValue(true);
    getUrlEventSlugMock.mockReturnValue('');
    getUrlEventCitySlugMock.mockReturnValue('');
    findEventBySlugMock.mockReturnValue(null);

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

      useEventExpansion(eventsSignal, {
        prefetch: {
          initialPrefetchCount: 2,
          isLoading,
        },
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

      useEventExpansion(eventsSignal, {
        prefetch: {
          initialPrefetchCount: 2,
          isLoading,
        },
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
