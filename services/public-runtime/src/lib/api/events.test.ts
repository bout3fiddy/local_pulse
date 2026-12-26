import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  fetchEvents,
  fetchEventsOnDay,
  fetchEventDetail,
  fetchEventDetailBySlug,
  fetchEventDetailsBatch,
} from './events';

const apiMock = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
}));

const objectToQueryStringMock = vi.hoisted(() => vi.fn(() => '?limit=5'));

vi.mock('./client', () => ({
  api: apiMock,
}));

vi.mock('@/utils/url', () => ({
  objectToQueryString: () => objectToQueryStringMock(),
}));

describe('events api', () => {
  beforeEach(() => {
    apiMock.get.mockReset();
    apiMock.post.mockReset();
    objectToQueryStringMock.mockClear();
  });

  it('calls read-only event endpoints with expected payloads', async () => {
    apiMock.get.mockResolvedValue({});
    apiMock.post.mockResolvedValue({});

    await fetchEvents({ limit: 5 });
    expect(apiMock.get).toHaveBeenCalledWith('/events?limit=5');

    await fetchEventDetail('poster-1');
    expect(apiMock.get).toHaveBeenCalledWith('/events/poster-1', {});

    await fetchEventDetailsBatch(['a', 'b']);
    expect(apiMock.post).toHaveBeenCalledWith('/events/batch', { poster_ids: ['a', 'b'] });
  });

  it('reads every page of a day', async () => {
    apiMock.get
      .mockResolvedValueOnce({ events: [{ poster_id: 'matinee' }], has_more: true })
      .mockResolvedValueOnce({ events: [{ poster_id: 'late' }], has_more: false });

    const events = await fetchEventsOnDay('2026-12-27');
    expect(events.map((e) => e.poster_id)).toEqual(['matinee', 'late']);
    expect(apiMock.get).toHaveBeenCalledTimes(2);
  });

  it('fetches event detail with cache option', async () => {
    apiMock.get.mockResolvedValue({});

    await fetchEventDetail('poster-9', { cache: 'no-store' });

    expect(apiMock.get).toHaveBeenCalledWith('/events/poster-9', { cache: 'no-store' });
  });

  it('fetches event detail by slug with city', async () => {
    apiMock.get.mockResolvedValue({});

    await fetchEventDetailBySlug('event-slug--poster-1', {
      citySlug: 'amsterdam',
    });

    expect(apiMock.get).toHaveBeenCalledWith(
      '/events/by-slug/event-slug--poster-1?city_slug=amsterdam',
      {}
    );
  });

  it('fetches event detail by slug without city', async () => {
    apiMock.get.mockResolvedValue({});

    await fetchEventDetailBySlug('event-slug--poster-2');

    expect(apiMock.get).toHaveBeenCalledWith('/events/by-slug/event-slug--poster-2', {});
  });
});
