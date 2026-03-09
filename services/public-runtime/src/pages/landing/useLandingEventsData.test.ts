import { createRoot } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useLandingEventsData } from './useLandingEventsData';
import type { EventsResponse } from '@/types/event';

const fetchEventsMock = vi.fn();
const readEventListCacheMock = vi.fn();
const writeEventListCacheMock = vi.fn();

vi.mock('@/lib/api', () => ({
  fetchEvents: (args: { limit?: number }) => fetchEventsMock(args),
}));

vi.mock('@/lib/cache/eventListCache', () => ({
  readEventListCache: () => readEventListCacheMock(),
  writeEventListCache: (...args: unknown[]) => writeEventListCacheMock(...args),
}));

function buildResponse(titles: string[]): EventsResponse {
  return {
    events: titles.map((title, i) => ({
      poster_id: String(i + 1),
      title,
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
      poster_url: `/api/posters/${i + 1}.jpg`,
      poster_media: [],
      is_recurring: false,
      recurrence_pattern: null,
      is_multi_day: false,
      is_series_instance: false,
      series_name: null,
      is_rejected: false,
      rejection_reason: null,
      rejection_details: null,
    })),
    count: titles.length,
    has_more: false,
  };
}

describe('useLandingEventsData', () => {
  beforeEach(() => {
    fetchEventsMock.mockReset();
    readEventListCacheMock.mockReset();
    writeEventListCacheMock.mockReset();
  });

  it('returns empty events array before data loads', () => {
    fetchEventsMock.mockReturnValue(new Promise(() => {}));
    readEventListCacheMock.mockReturnValue(null);

    createRoot((dispose) => {
      const { events } = useLandingEventsData(true);
      expect(events()).toEqual([]);
      dispose();
    });
  });

  it('returns events once fetch resolves', async () => {
    const response = buildResponse(['Event A', 'Event B']);
    fetchEventsMock.mockResolvedValue(response);
    readEventListCacheMock.mockReturnValue(null);

    await createRoot(async (dispose) => {
      const { events } = useLandingEventsData(true);

      // Wait for the resource to resolve
      await vi.waitFor(() => {
        expect(events().length).toBe(2);
      });

      expect(events()[0].title).toBe('Event A');
      expect(events()[1].title).toBe('Event B');
      dispose();
    });
  });

  it('uses cached events as initial value when available', () => {
    const cached = buildResponse(['Cached Event']);
    readEventListCacheMock.mockReturnValue(cached);
    fetchEventsMock.mockReturnValue(new Promise(() => {}));

    createRoot((dispose) => {
      const { events } = useLandingEventsData(true);
      expect(events().length).toBe(1);
      expect(events()[0].title).toBe('Cached Event');
      dispose();
    });
  });

  it('does not read cache when not in browser', () => {
    fetchEventsMock.mockReturnValue(new Promise(() => {}));
    readEventListCacheMock.mockReturnValue(null);

    createRoot((dispose) => {
      useLandingEventsData(false);
      expect(readEventListCacheMock).not.toHaveBeenCalled();
      dispose();
    });
  });

  it('writes to cache after successful fetch', async () => {
    const response = buildResponse(['Event A']);
    fetchEventsMock.mockResolvedValue(response);
    readEventListCacheMock.mockReturnValue(null);

    await createRoot(async (dispose) => {
      const { events } = useLandingEventsData(true);

      await vi.waitFor(() => {
        expect(events().length).toBe(1);
      });

      expect(writeEventListCacheMock).toHaveBeenCalledWith(response);
      dispose();
    });
  });

  it('exposes isLoading state', async () => {
    let resolvePromise!: (value: EventsResponse) => void;
    fetchEventsMock.mockReturnValue(
      new Promise<EventsResponse>((resolve) => {
        resolvePromise = resolve;
      })
    );
    readEventListCacheMock.mockReturnValue(null);

    await createRoot(async (dispose) => {
      const { isLoading } = useLandingEventsData(true);

      expect(isLoading()).toBe(true);

      resolvePromise(buildResponse(['Event']));
      await vi.waitFor(() => {
        expect(isLoading()).toBe(false);
      });

      dispose();
    });
  });

  it('returns null error when fetch succeeds', async () => {
    fetchEventsMock.mockResolvedValue(buildResponse(['Event']));
    readEventListCacheMock.mockReturnValue(null);

    let dispose: () => void = () => {};
    let errorAccessor!: () => unknown;

    createRoot((cleanup) => {
      dispose = cleanup;
      const { error } = useLandingEventsData(true);
      errorAccessor = error;
    });

    await vi.waitFor(() => {
      expect(fetchEventsMock).toHaveBeenCalled();
    });

    // Allow resource to resolve
    await Promise.resolve();
    await Promise.resolve();

    expect(errorAccessor()).toBeUndefined();
    dispose();
  });

  it('fetches with 50-event page limit', async () => {
    fetchEventsMock.mockResolvedValue(buildResponse([]));
    readEventListCacheMock.mockReturnValue(null);

    await createRoot(async (dispose) => {
      const { events } = useLandingEventsData(true);

      await vi.waitFor(() => {
        expect(fetchEventsMock).toHaveBeenCalled();
      });

      expect(fetchEventsMock).toHaveBeenCalledWith({ limit: 50 });
      dispose();
    });
  });
});
