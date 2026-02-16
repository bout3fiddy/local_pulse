import { createRoot, createSignal } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useLandingSearch } from './useLandingSearch';
import {
  SEARCH_ERROR_MESSAGE,
  SEARCH_RESULTS_ANIMATION_DURATION_MS,
  SEARCH_RESULTS_LIMIT,
} from './searchConstants';
import type { EventSummary } from '@/types/event';

const mockSearchEvents = vi.fn();
const mockSubmitSearchTelemetry = vi.fn().mockResolvedValue(undefined);

vi.mock('@/lib/api', () => ({
  searchEvents: (args: {
    query: string;
    limit: number;
    time_intent?: 'today' | 'weekend';
    city?: string;
    timezone?: string;
  }) =>
    mockSearchEvents(args),
}));

vi.mock('@/lib/telemetry', () => ({
  submitSearchTelemetry: (...args: unknown[]) => mockSubmitSearchTelemetry(...args),
}));

const flushPromises = async () => {
  await Promise.resolve();
  await Promise.resolve();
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

describe('useLandingSearch', () => {
  beforeEach(() => {
    mockSearchEvents.mockReset();
    mockSubmitSearchTelemetry.mockReset();
  });

  it('only searches after submit', async () => {
    mockSearchEvents.mockResolvedValue({ events: [], count: 0, has_more: false });
    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({ consent: () => null });
    });

    search.handleSearchInput('art');
    expect(search.searchActive()).toBe(false);
    expect(mockSearchEvents).not.toHaveBeenCalled();

    search.handleSearchSubmit();
    expect(search.searchActive()).toBe(true);

    await flushPromises();

    expect(mockSearchEvents).toHaveBeenCalledWith(
      expect.objectContaining({ query: 'art', limit: SEARCH_RESULTS_LIMIT })
    );
    expect(mockSubmitSearchTelemetry).toHaveBeenCalledWith(
      expect.objectContaining({ query: 'art', status: 'success' }),
      null
    );

    dispose();
  });

  it('clears search state on clear', async () => {
    mockSearchEvents.mockResolvedValue({ events: [], count: 0, has_more: false });

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({ consent: () => null });
    });

    search.handleSearchInput('design');
    search.handleSearchSubmit();
    search.handleSearchClear();

    expect(search.searchQuery()).toBe('');
    expect(search.searchSubmittedQuery()).toBe('');
    expect(search.searchActive()).toBe(false);
    expect(search.searchResults().length).toBe(0);

    dispose();
  });

  it('tracks submitted query separately from the input value', async () => {
    mockSearchEvents.mockResolvedValue({ events: [], count: 0, has_more: false });

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({ consent: () => null });
    });

    search.handleSearchInput('art');
    expect(search.searchSubmittedQuery()).toBe('');

    search.handleSearchSubmit();
    await flushPromises();
    expect(search.searchSubmittedQuery()).toBe('art');

    // Editing the input shouldn't change the "active" query until submit.
    search.handleSearchInput('music');
    expect(search.searchQuery()).toBe('music');
    expect(search.searchSubmittedQuery()).toBe('art');

    search.handleSearchSubmit();
    await flushPromises();
    expect(search.searchSubmittedQuery()).toBe('music');

    dispose();
  });

  it('surfaces the configured error copy on failure', async () => {
    mockSearchEvents.mockRejectedValue(new Error('boom'));

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({ consent: () => null });
    });

    search.handleSearchInput('music');
    search.handleSearchSubmit();

    await flushPromises();

    expect(search.searchError()).toBe(SEARCH_ERROR_MESSAGE);

    dispose();
  });

  it('submits telemetry on search submit', async () => {
    mockSearchEvents.mockResolvedValue({ events: [], count: 0, has_more: false });

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({ consent: () => null });
    });

    search.handleSearchInput('events');
    search.handleSearchSubmit();

    await flushPromises();

    expect(mockSubmitSearchTelemetry).toHaveBeenCalledWith(
      expect.objectContaining({ query: 'events' }),
      null
    );

    dispose();
  });

  it('keeps existing results while a new search is in flight', async () => {
    const firstResult = buildEvent('1');
    const nextResult = buildEvent('2');
    let resolveNext: ((value: { events: EventSummary[]; count: number; has_more: boolean }) => void) | null = null;

    mockSearchEvents
      .mockResolvedValueOnce({ events: [firstResult], count: 1, has_more: false })
      .mockImplementationOnce(
        () =>
          new Promise((resolve) => {
            resolveNext = resolve;
          })
      );

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({ consent: () => null });
    });

    search.handleSearchInput('art');
    search.handleSearchSubmit();
    await flushPromises();

    expect(search.searchResults()).toEqual([firstResult]);

    search.handleSearchInput('music');
    search.handleSearchSubmit();

    expect(search.searchLoading()).toBe(true);
    expect(search.searchResults()).toEqual([firstResult]);

    resolveNext!({ events: [nextResult], count: 1, has_more: false });
    await flushPromises();

    expect(search.searchResults()).toEqual([nextResult]);

    dispose();
  });

  it('toggles search animation after results arrive', async () => {
    vi.useFakeTimers();
    mockSearchEvents.mockResolvedValue({ events: [], count: 0, has_more: false });

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({ consent: () => null });
    });

    search.handleSearchInput('design');
    search.handleSearchSubmit();
    await flushPromises();

    expect(search.searchAnimating()).toBe(true);

    vi.advanceTimersByTime(SEARCH_RESULTS_ANIMATION_DURATION_MS);
    await flushPromises();

    expect(search.searchAnimating()).toBe(false);

    dispose();
    vi.useRealTimers();
  });

  it('allows filter-only searches (time intent) without a text query', async () => {
    mockSearchEvents.mockResolvedValue({ events: [], count: 0, has_more: false });

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({ consent: () => null });
    });

    search.handleSearchTimeIntentChange('today');
    search.handleSearchSubmit();
    await flushPromises();

    expect(mockSearchEvents).toHaveBeenCalledWith(
      expect.objectContaining({ query: '', time_intent: 'today', limit: SEARCH_RESULTS_LIMIT })
    );
    expect(mockSubmitSearchTelemetry).not.toHaveBeenCalled();

    dispose();
  });

  it('includes city context in API search when no explicit search city is set', async () => {
    mockSearchEvents.mockResolvedValue({ events: [], count: 0, has_more: false });

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({
        consent: () => null,
        cityContextCity: () => 'Amsterdam',
      });
    });

    search.handleSearchInput('art');
    search.handleSearchSubmit();
    await flushPromises();

    expect(mockSearchEvents).toHaveBeenCalledWith(
      expect.objectContaining({ query: 'art', city: 'Amsterdam', limit: SEARCH_RESULTS_LIMIT })
    );

    dispose();
  });

  it('re-runs active search when city context changes and no explicit city filter is set', async () => {
    mockSearchEvents.mockResolvedValue({ events: [], count: 0, has_more: false });

    let search!: ReturnType<typeof useLandingSearch>;
    let setCityContext!: (value: string | null) => void;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      const [cityContextCity, setValue] = createSignal<string | null>('Amsterdam');
      setCityContext = setValue;
      search = useLandingSearch({ consent: () => null, cityContextCity });
    });

    search.handleSearchInput('art');
    search.handleSearchSubmit();
    await flushPromises();
    expect(mockSearchEvents).toHaveBeenCalledTimes(1);

    setCityContext('Berlin');
    await flushPromises();

    expect(mockSearchEvents).toHaveBeenCalledTimes(2);
    expect(mockSearchEvents).toHaveBeenLastCalledWith(
      expect.objectContaining({ query: 'art', city: 'Berlin', limit: SEARCH_RESULTS_LIMIT })
    );

    dispose();
  });

  it('clears an active filter-only search when the last quick filter is deselected', async () => {
    mockSearchEvents.mockResolvedValue({ events: [], count: 0, has_more: false });

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({ consent: () => null });
    });

    // Submit a filter-only search.
    search.handleSearchTimeIntentChange('today');
    search.handleSearchSubmit();
    await flushPromises();

    expect(mockSearchEvents).toHaveBeenCalledTimes(1);

    // Deselecting the last filter should clear the active search instead of
    // triggering an invalid `{ query: '' }` request.
    search.handleSearchTimeIntentChange(null);
    await flushPromises();

    expect(mockSearchEvents).toHaveBeenCalledTimes(1);
    expect(search.searchActive()).toBe(false);
    expect(search.searchSubmittedQuery()).toBe('');
    expect(search.searchResults()).toEqual([]);

    dispose();
  });
});
