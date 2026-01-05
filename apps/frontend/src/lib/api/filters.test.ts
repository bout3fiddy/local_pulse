import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { fetchFilters, clearFilterOptionsCache, FILTERS_CACHE_TTL_MS } from './filters';

const apiMock = vi.hoisted(() => ({
  get: vi.fn(),
}));

vi.mock('./client', () => ({
  api: apiMock,
}));

const BASE_FILTERS = {
  cities: ['Amsterdam'],
  event_types: ['Concert'],
  genres: ['Jazz'],
  venues: ['Paradiso'],
};

describe('filters api', () => {
  beforeEach(() => {
    apiMock.get.mockReset();
    clearFilterOptionsCache();
    vi.useFakeTimers();
    vi.setSystemTime(new Date('2025-01-01T00:00:00Z'));
  });

  afterEach(() => {
    vi.useRealTimers();
    clearFilterOptionsCache();
  });

  it('caches filter options within TTL', async () => {
    apiMock.get.mockResolvedValueOnce(BASE_FILTERS);

    const first = await fetchFilters();
    const second = await fetchFilters();

    expect(first).toEqual(BASE_FILTERS);
    expect(second).toEqual(BASE_FILTERS);
    expect(apiMock.get).toHaveBeenCalledTimes(1);
  });

  it('busts cache when a bust token is provided', async () => {
    apiMock.get
      .mockResolvedValueOnce(BASE_FILTERS)
      .mockResolvedValueOnce({ ...BASE_FILTERS, cities: ['Utrecht'] });

    await fetchFilters();
    const refreshed = await fetchFilters({ bust: 123 });

    expect(refreshed.cities).toEqual(['Utrecht']);
    expect(apiMock.get).toHaveBeenNthCalledWith(2, '/filters?bust=123');
  });

  it('refreshes cache after TTL expiry', async () => {
    apiMock.get
      .mockResolvedValueOnce(BASE_FILTERS)
      .mockResolvedValueOnce({ ...BASE_FILTERS, cities: ['Rotterdam'] });

    await fetchFilters();
    vi.setSystemTime(new Date(Date.now() + FILTERS_CACHE_TTL_MS + 1));
    const refreshed = await fetchFilters();

    expect(refreshed.cities).toEqual(['Rotterdam']);
    expect(apiMock.get).toHaveBeenCalledTimes(2);
  });
});
