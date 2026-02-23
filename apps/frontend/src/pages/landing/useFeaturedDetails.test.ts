import { createRoot, createSignal } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { EventSummary } from '@/types/event';
import { useFeaturedDetails } from './useFeaturedDetails';

const mockFetchEventDetailsBatch = vi.fn();

vi.mock('@/lib/cache/eventDetails', () => ({
  fetchEventDetailsBatchCached: (...args: unknown[]) => mockFetchEventDetailsBatch(...args),
}));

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

const flushPromises = async () => {
  await new Promise((resolve) => setTimeout(resolve, 0));
};

describe('useFeaturedDetails', () => {
  beforeEach(() => {
    mockFetchEventDetailsBatch.mockReset();
    mockFetchEventDetailsBatch.mockResolvedValue({});
  });

  it('returns featured events sorted by date', async () => {
    const futureDate = new Date();
    futureDate.setDate(futureDate.getDate() + 10);
    const laterDate = new Date();
    laterDate.setDate(laterDate.getDate() + 20);
    const earlierDate = new Date();
    earlierDate.setDate(earlierDate.getDate() + 5);

    const events = [
      { ...BASE_EVENT, poster_id: 'late', event_datetime: laterDate.toISOString().split('T')[0] },
      { ...BASE_EVENT, poster_id: 'early', event_datetime: earlierDate.toISOString().split('T')[0] },
      { ...BASE_EVENT, poster_id: 'middle', event_datetime: futureDate.toISOString().split('T')[0] },
    ];

    let result!: ReturnType<typeof useFeaturedDetails>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      const [eventsSignal] = createSignal(events);
      result = useFeaturedDetails(eventsSignal, 3);
    });

    await flushPromises();

    const featured = result.featuredEvents();
    expect(featured.length).toBe(3);
    expect(featured[0].poster_id).toBe('early');
    expect(featured[1].poster_id).toBe('middle');
    expect(featured[2].poster_id).toBe('late');

    dispose();
  });

  it('filters out past events', async () => {
    const futureDate = new Date();
    futureDate.setDate(futureDate.getDate() + 5);
    const pastDate = new Date();
    pastDate.setDate(pastDate.getDate() - 5);

    const events = [
      { ...BASE_EVENT, poster_id: 'future', event_datetime: futureDate.toISOString().split('T')[0] },
      { ...BASE_EVENT, poster_id: 'past', event_datetime: pastDate.toISOString().split('T')[0] },
    ];

    let result!: ReturnType<typeof useFeaturedDetails>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      const [eventsSignal] = createSignal(events);
      result = useFeaturedDetails(eventsSignal, 10);
    });

    await flushPromises();

    const featured = result.featuredEvents();
    expect(featured.length).toBe(1);
    expect(featured[0].poster_id).toBe('future');

    dispose();
  });

  it('limits number of featured events', async () => {
    const futureDate = new Date();
    futureDate.setDate(futureDate.getDate() + 5);

    const events = Array.from({ length: 20 }, (_, i) => ({
      ...BASE_EVENT,
      poster_id: `event-${i}`,
      event_datetime: futureDate.toISOString().split('T')[0],
    }));

    let result!: ReturnType<typeof useFeaturedDetails>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      const [eventsSignal] = createSignal(events);
      result = useFeaturedDetails(eventsSignal, 5);
    });

    await flushPromises();

    expect(result.featuredEvents().length).toBe(5);

    dispose();
  });

  it('keeps featured selection stable when events update', async () => {
    const futureDate = new Date();
    futureDate.setDate(futureDate.getDate() + 5);

    const events = [
      { ...BASE_EVENT, poster_id: 'a', event_datetime: futureDate.toISOString().split('T')[0] },
      { ...BASE_EVENT, poster_id: 'b', event_datetime: futureDate.toISOString().split('T')[0] },
      { ...BASE_EVENT, poster_id: 'c', event_datetime: futureDate.toISOString().split('T')[0] },
    ];

    let result!: ReturnType<typeof useFeaturedDetails>;
    let setEvents: (next: EventSummary[]) => void = () => {};
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      const [eventsSignal, setEventsSignal] = createSignal(events);
      setEvents = setEventsSignal;
      result = useFeaturedDetails(eventsSignal, 2);
    });

    await flushPromises();

    const firstSelection = result.featuredEvents().map((event) => event.poster_id);

    setEvents([...events]);
    await flushPromises();

    const secondSelection = result.featuredEvents().map((event) => event.poster_id);
    expect(secondSelection).toEqual(firstSelection);

    dispose();
  });

  it('fetches details for featured events', async () => {
    const futureDate = new Date();
    futureDate.setDate(futureDate.getDate() + 5);

    const events = [
      { ...BASE_EVENT, poster_id: 'poster-1', event_datetime: futureDate.toISOString().split('T')[0] },
      { ...BASE_EVENT, poster_id: 'poster-2', event_datetime: futureDate.toISOString().split('T')[0] },
    ];

    mockFetchEventDetailsBatch.mockResolvedValue({
      'poster-1': { event: {}, poster: {} },
      'poster-2': { event: {}, poster: {} },
    });

    let result!: ReturnType<typeof useFeaturedDetails>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      const [eventsSignal] = createSignal(events);
      result = useFeaturedDetails(eventsSignal, 10);
    });

    await flushPromises();

    expect(mockFetchEventDetailsBatch).toHaveBeenCalledTimes(1);
    const calledWith = mockFetchEventDetailsBatch.mock.calls[0][0] as string[];
    expect(calledWith.sort()).toEqual(['poster-1', 'poster-2']);

    dispose();
  });

  it('refreshes featured events across elapsed-time boundaries without event list changes', async () => {
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2026-02-22T11:59:00.000Z'));

    const events = [
      { ...BASE_EVENT, poster_id: 'soon', event_datetime: '2026-02-22T12:00:00.000Z' },
      { ...BASE_EVENT, poster_id: 'later', event_datetime: '2026-02-22T13:00:00.000Z' },
    ];

    let result!: ReturnType<typeof useFeaturedDetails>;
    let dispose: () => void = () => {};

    try {
      createRoot((cleanup) => {
        dispose = cleanup;
        const [eventsSignal] = createSignal(events);
        result = useFeaturedDetails(eventsSignal, 10);
      });

      await vi.advanceTimersByTimeAsync(0);
      expect(result.featuredEvents().map((event) => event.poster_id)).toEqual(['soon', 'later']);

      vi.setSystemTime(new Date('2026-02-22T12:01:00.000Z'));
      await vi.advanceTimersByTimeAsync(60_000);

      expect(result.featuredEvents().map((event) => event.poster_id)).toEqual(['later']);
    } finally {
      dispose();
      vi.useRealTimers();
    }
  });
});
