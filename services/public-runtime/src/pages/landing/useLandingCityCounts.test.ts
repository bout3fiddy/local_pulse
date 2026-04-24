import { createRoot, createSignal } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { EventSummary } from '@localpulse/api-contracts';
import { useLandingCityCounts } from './useLandingCityCounts';

const fetchCityCountsMock = vi.fn();

vi.mock('@/lib/api', () => ({
  fetchCityCounts: () => fetchCityCountsMock(),
}));

// Bypass the isEventPast filter — tests don't care about clock behaviour.
vi.mock('@/utils/event', () => ({
  isEventPast: () => false,
}));

function buildEvent(city: string | null, id: string): EventSummary {
  return {
    poster_id: id,
    title: id,
    schedule: null,
    event_datetime: '2030-01-01T12:00:00Z',
    event_datetimes: null,
    venue_name: null,
    venue_city: city,
    venue_maps_url: null,
    performers: null,
    pricing: null,
    tags: null,
    event_type: null,
    poster_url: '/p.jpg',
    poster_media: [],
    embed_urls: [],
    ticketing_url: null,
    is_recurring: false,
    recurrence_pattern: null,
    is_multi_day: false,
    is_series_instance: false,
    series_name: null,
    is_rejected: false,
    rejection_reason: null,
    rejection_details: null,
  };
}

describe('useLandingCityCounts', () => {
  beforeEach(() => {
    fetchCityCountsMock.mockReset();
  });

  // This is the regression that drove the fix: when the loaded feed only
  // contains events from one corner of the city list (e.g. limit=50
  // sorted by next-event-date), the counts displayed in the chip row
  // must still reflect the real server totals.
  it('uses server counts regardless of what is in the loaded feed', async () => {
    fetchCityCountsMock.mockResolvedValue({
      cities: [
        { city: 'Amsterdam', slug: 'amsterdam', count: 58 },
        { city: 'Utrecht', slug: 'utrecht', count: 62 },
      ],
    });
    const [events] = createSignal<EventSummary[]>([
      buildEvent('Utrecht', 'u-1'),
    ]);

    await createRoot(async (dispose) => {
      const { options } = useLandingCityCounts({
        isBrowser: true,
        fallbackEvents: events,
        limit: 8,
      });
      await vi.waitFor(() => {
        expect(options().length).toBe(2);
      });
      const amsterdam = options().find((o) => o.slug === 'amsterdam');
      expect(amsterdam?.count).toBe(58);
      dispose();
    });
  });

  it('falls back to client-side aggregation when the endpoint fails', async () => {
    fetchCityCountsMock.mockRejectedValue(new Error('offline'));
    const [events] = createSignal<EventSummary[]>([
      buildEvent('Amsterdam', 'a-1'),
      buildEvent('Amsterdam', 'a-2'),
      buildEvent('Utrecht', 'u-1'),
    ]);

    await createRoot(async (dispose) => {
      const { options } = useLandingCityCounts({
        isBrowser: true,
        fallbackEvents: events,
        limit: 8,
      });
      await vi.waitFor(() => {
        expect(options().length).toBeGreaterThan(0);
      });
      const amsterdam = options().find((o) => o.slug === 'amsterdam');
      expect(amsterdam?.count).toBe(2);
      dispose();
    });
  });

  // Regression (Codex P2 on PR #138): an empty server payload is an
  // authoritative "no upcoming events" answer — showing chips for
  // locally-loaded rows after that would contradict the backend and
  // produce inconsistent state.
  it('trusts an empty cities[] from the server instead of falling back', async () => {
    fetchCityCountsMock.mockResolvedValue({ cities: [] });
    const [events] = createSignal<EventSummary[]>([
      buildEvent('Amsterdam', 'a-1'),
      buildEvent('Rotterdam', 'r-1'),
    ]);

    await createRoot(async (dispose) => {
      const { options } = useLandingCityCounts({
        isBrowser: true,
        fallbackEvents: events,
        limit: 8,
      });
      // Let the resource resolve.
      await vi.waitFor(() => {
        expect(fetchCityCountsMock).toHaveBeenCalled();
      });
      await Promise.resolve();
      await Promise.resolve();
      expect(options()).toEqual([]);
      dispose();
    });
  });

  it('respects the chip limit', async () => {
    fetchCityCountsMock.mockResolvedValue({
      cities: Array.from({ length: 20 }, (_, i) => ({
        city: `City ${i}`,
        slug: `city-${i}`,
        count: 20 - i,
      })),
    });
    const [events] = createSignal<EventSummary[]>([]);

    await createRoot(async (dispose) => {
      const { options } = useLandingCityCounts({
        isBrowser: true,
        fallbackEvents: events,
        limit: 5,
      });
      await vi.waitFor(() => {
        expect(options().length).toBe(5);
      });
      dispose();
    });
  });

  it('skips fetching server counts on the server (SSR)', () => {
    fetchCityCountsMock.mockImplementation(() => {
      throw new Error('SSR fetch should not be attempted');
    });
    const [events] = createSignal<EventSummary[]>([buildEvent('Rotterdam', 'r-1')]);

    createRoot((dispose) => {
      const { options } = useLandingCityCounts({
        isBrowser: false,
        fallbackEvents: events,
        limit: 8,
      });
      // Immediately falls back to client-side aggregation.
      expect(options().length).toBe(1);
      expect(options()[0].slug).toBe('rotterdam');
      expect(fetchCityCountsMock).not.toHaveBeenCalled();
      dispose();
    });
  });
});
