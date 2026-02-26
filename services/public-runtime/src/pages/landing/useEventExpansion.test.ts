import { createRoot, createSignal } from 'solid-js';
import { describe, expect, it, vi } from 'vitest';
import { useEventExpansion } from './useEventExpansion';
import type { EventSummary } from '@/types/event';

const createEventSlugMock = vi.hoisted(() => vi.fn());
const getUrlEventSlugMock = vi.hoisted(() => vi.fn());
const getUrlEventCitySlugMock = vi.hoisted(() => vi.fn());
const canonicalizeEventSlugFromQueryParamMock = vi.hoisted(() => vi.fn());
const findEventBySlugMock = vi.hoisted(() => vi.fn());
const openEventHashMock = vi.hoisted(() => vi.fn());
const closeEventHashMock = vi.hoisted(() => vi.fn());
const updateUrlHashMock = vi.hoisted(() => vi.fn());
const createEventSummaryFromDetailMock = vi.hoisted(() => vi.fn());
const fetchEventDetailBySlugMock = vi.hoisted(() => vi.fn());

vi.mock('@/utils/event', () => ({
  createEventSlug: (event: EventSummary) => createEventSlugMock(event),
  getUrlEventSlug: () => getUrlEventSlugMock(),
  getUrlEventCitySlug: () => getUrlEventCitySlugMock(),
  canonicalizeEventSlugFromQueryParam: () => canonicalizeEventSlugFromQueryParamMock(),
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
}));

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
    canonicalizeEventSlugFromQueryParamMock.mockReturnValue(null);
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
    canonicalizeEventSlugFromQueryParamMock.mockReturnValue(null);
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
    canonicalizeEventSlugFromQueryParamMock.mockReturnValue(null);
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
});
