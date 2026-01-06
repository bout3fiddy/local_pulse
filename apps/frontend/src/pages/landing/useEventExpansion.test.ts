import { createRoot, createSignal } from 'solid-js';
import { describe, expect, it, vi } from 'vitest';
import { useEventExpansion } from './useEventExpansion';
import type { EventSummary } from '@/types/event';

const createEventSlugMock = vi.hoisted(() => vi.fn());
const updateUrlHashMock = vi.hoisted(() => vi.fn());
const getUrlHashMock = vi.hoisted(() => vi.fn());
const findEventBySlugMock = vi.hoisted(() => vi.fn());

vi.mock('@/utils/event', () => ({
  createEventSlug: (event: EventSummary) => createEventSlugMock(event),
  updateUrlHash: (hash: string | null) => updateUrlHashMock(hash),
  getUrlHash: () => getUrlHashMock(),
  findEventBySlug: (events: EventSummary[], slug: string) => findEventBySlugMock(events, slug),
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
    getUrlHashMock.mockReturnValue('slug-1');
    findEventBySlugMock.mockReturnValue(eventA);

    let state!: ReturnType<typeof useEventExpansion>;
    let dispose = () => {};
    const [events, setEvents] = createSignal<EventSummary[]>([]);

    createRoot((cleanup) => {
      dispose = cleanup;
      state = useEventExpansion(events);
    });

    setEvents([eventA, eventB]);

    expect(state.expandedEvent()).toEqual(eventA);

    state.handleEventClick(eventB);
    expect(state.expandedEvent()).toEqual(eventB);
    expect(updateUrlHashMock).toHaveBeenCalledWith('slug-2');

    state.handleCloseExpansion();
    expect(state.expandedEvent()).toBeNull();
    expect(updateUrlHashMock).toHaveBeenCalledWith(null);

    getUrlHashMock.mockReturnValue('');
    window.dispatchEvent(new HashChangeEvent('hashchange'));
    expect(state.expandedEvent()).toBeNull();

    dispose();
  });
});
