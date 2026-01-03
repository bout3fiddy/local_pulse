import { describe, expect, it, vi, beforeEach } from 'vitest';
import {
  searchEvents,
  trackProductTelemetry,
  deleteTelemetry,
  checkCanEdit,
  fetchUserPosters,
  deleteUserPoster,
} from './events';

const apiMock = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  delete: vi.fn(),
}));

vi.mock('./client', () => ({
  api: apiMock,
}));

describe('events api', () => {
  beforeEach(() => {
    apiMock.get.mockReset();
    apiMock.post.mockReset();
    apiMock.delete.mockReset();
  });

  it('attaches auth header for search events', async () => {
    apiMock.post.mockResolvedValueOnce({ events: [], count: 0, has_more: false });

    await searchEvents({ query: 'jazz', limit: 10 }, 'token-123');

    expect(apiMock.post).toHaveBeenCalledWith(
      '/events/search',
      { query: 'jazz', limit: 10 },
      expect.objectContaining({
        headers: { Authorization: 'Bearer token-123' },
      })
    );
  });

  it('attaches auth header for telemetry', async () => {
    apiMock.post.mockResolvedValueOnce(undefined);

    await trackProductTelemetry({
      event_name: 'search_submitted',
      route: '/',
    }, 'token-456');

    expect(apiMock.post).toHaveBeenCalledWith(
      '/events/telemetry',
      expect.objectContaining({ event_name: 'search_submitted' }),
      expect.objectContaining({
        headers: { Authorization: 'Bearer token-456' },
      })
    );
  });

  it('attaches auth header for telemetry delete', async () => {
    apiMock.post.mockResolvedValueOnce(undefined);

    await deleteTelemetry({ anon_id: 'anon-123' }, 'token-delete');

    expect(apiMock.post).toHaveBeenCalledWith(
      '/events/telemetry/delete',
      { anon_id: 'anon-123' },
      expect.objectContaining({
        headers: { Authorization: 'Bearer token-delete' },
      })
    );
  });

  it('attaches auth header for can-edit check', async () => {
    apiMock.get.mockResolvedValueOnce({ can_edit: false, reason: 'no' });

    await checkCanEdit('poster-1', 'token-789');

    expect(apiMock.get).toHaveBeenCalledWith(
      '/poster/poster-1/can-edit',
      expect.objectContaining({
        headers: { Authorization: 'Bearer token-789' },
      })
    );
  });

  it('attaches auth header for user posters and delete', async () => {
    apiMock.get.mockResolvedValueOnce([]);
    apiMock.delete.mockResolvedValueOnce({ status: 'success', poster_id: 'poster-2' });

    await fetchUserPosters('token-abc');
    await deleteUserPoster('poster-2', 'token-abc');

    expect(apiMock.get).toHaveBeenCalledWith(
      '/my-posters',
      expect.objectContaining({
        headers: { Authorization: 'Bearer token-abc' },
      })
    );
    expect(apiMock.delete).toHaveBeenCalledWith(
      '/poster/poster-2',
      expect.objectContaining({
        headers: { Authorization: 'Bearer token-abc' },
      })
    );
  });
});
