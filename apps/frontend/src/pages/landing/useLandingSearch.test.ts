import { createRoot } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { useLandingSearch } from './useLandingSearch';
import { SEARCH_ERROR_MESSAGE, SEARCH_RESULTS_LIMIT } from './searchConstants';

const mockSearchEvents = vi.fn();
const mockSubmitSearchTelemetry = vi.fn().mockResolvedValue(undefined);
const mockRequestLocationSnapshot = vi.fn().mockResolvedValue(null);

vi.mock('@/lib/api', () => ({
  searchEvents: (args: { query: string; limit: number }, token?: string) =>
    mockSearchEvents(args, token),
}));

vi.mock('@/lib/telemetry', () => ({
  submitSearchTelemetry: (...args: unknown[]) => mockSubmitSearchTelemetry(...args),
}));

vi.mock('@/lib/location', () => ({
  requestLocationSnapshot: () => mockRequestLocationSnapshot(),
}));

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => null,
}));

const flushPromises = async () => {
  await new Promise((resolve) => setTimeout(resolve, 0));
};

describe('useLandingSearch', () => {
  beforeEach(() => {
    mockSearchEvents.mockReset();
    mockSubmitSearchTelemetry.mockReset();
    mockRequestLocationSnapshot.mockReset();
  });

  it('only searches after submit', async () => {
    mockSearchEvents.mockResolvedValue({ events: [], count: 0, has_more: false });
    mockRequestLocationSnapshot.mockResolvedValue(null);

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
      { query: 'art', limit: SEARCH_RESULTS_LIMIT },
      undefined
    );
    expect(mockSubmitSearchTelemetry).toHaveBeenCalledWith(
      expect.objectContaining({ query: 'art', status: 'success' }),
      null,
      false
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
    expect(search.searchActive()).toBe(false);
    expect(search.searchResults().length).toBe(0);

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

  it('requests location on search submit', async () => {
    mockSearchEvents.mockResolvedValue({ events: [], count: 0, has_more: false });
    mockRequestLocationSnapshot.mockResolvedValue({ latitude: 40.7, longitude: -74.0 });

    let search!: ReturnType<typeof useLandingSearch>;
    let dispose: () => void = () => {};

    createRoot((cleanup) => {
      dispose = cleanup;
      search = useLandingSearch({ consent: () => null });
    });

    search.handleSearchInput('events');
    search.handleSearchSubmit();

    await flushPromises();

    expect(mockRequestLocationSnapshot).toHaveBeenCalledTimes(1);
    expect(mockSubmitSearchTelemetry).toHaveBeenCalledWith(
      expect.objectContaining({ query: 'events' }),
      null,
      true
    );

    dispose();
  });
});
