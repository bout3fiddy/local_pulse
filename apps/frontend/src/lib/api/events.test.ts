import { beforeEach, describe, expect, it, vi } from 'vitest';
import {
  fetchEvents,
  searchEvents,
  fetchEventDetail,
  fetchEventDetailsBatch,
  checkCanEdit,
  savePulseScript,
  fetchUserPosters,
  deleteUserPoster,
} from './events';

const apiMock = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  put: vi.fn(),
  delete: vi.fn(),
}));

const optionalAuthHeadersFromTokenMock = vi.hoisted(() =>
  vi.fn((token?: string) => (token ? { Authorization: `Bearer ${token}` } : undefined))
);
const requireAuthHeadersFromTokenMock = vi.hoisted(() =>
  vi.fn((token: string) => ({ Authorization: `Bearer ${token}` }))
);

const objectToQueryStringMock = vi.hoisted(() => vi.fn(() => '?limit=5'));

vi.mock('./client', () => ({
  api: apiMock,
}));

vi.mock('./session', () => ({
  optionalAuthHeadersFromToken: (token?: string) => optionalAuthHeadersFromTokenMock(token),
  requireAuthHeadersFromToken: (token: string) => requireAuthHeadersFromTokenMock(token),
}));

vi.mock('@/utils/url', () => ({
  objectToQueryString: () => objectToQueryStringMock(),
}));

describe('events api', () => {
  beforeEach(() => {
    apiMock.get.mockReset();
    apiMock.post.mockReset();
    apiMock.put.mockReset();
    apiMock.delete.mockReset();
    optionalAuthHeadersFromTokenMock.mockClear();
    requireAuthHeadersFromTokenMock.mockClear();
    objectToQueryStringMock.mockClear();
  });

  it('calls event endpoints with expected payloads', async () => {
    apiMock.get.mockResolvedValue({});
    apiMock.post.mockResolvedValue({});
    apiMock.put.mockResolvedValue({});
    apiMock.delete.mockResolvedValue({});

    await fetchEvents({ limit: 5 });
    expect(apiMock.get).toHaveBeenCalledWith('/events?limit=5');

    await searchEvents({ query: 'dance', limit: 2 });
    expect(apiMock.post).toHaveBeenCalledWith('/events/search', { query: 'dance', limit: 2 });

    await fetchEventDetail('poster-1', 'token-1');
    expect(apiMock.get).toHaveBeenCalledWith('/events/poster-1', {
      headers: { Authorization: 'Bearer token-1' },
    });

    await fetchEventDetailsBatch(['a', 'b']);
    expect(apiMock.post).toHaveBeenCalledWith('/events/batch', { poster_ids: ['a', 'b'] });

    await checkCanEdit('poster-2', 'token-2');
    expect(apiMock.get).toHaveBeenCalledWith('/poster/poster-2/can-edit', {
      headers: { Authorization: 'Bearer token-2' },
    });

    await savePulseScript('poster-3', 'content', 'token-3');
    expect(apiMock.put).toHaveBeenCalledWith(
      '/events/poster-3/pulse-script',
      { compiled_pulse_script: 'content' },
      { headers: { Authorization: 'Bearer token-3' }, timeout: 60000 }
    );

    await fetchUserPosters('token-4');
    expect(apiMock.get).toHaveBeenCalledWith('/my-posters', {
      headers: { Authorization: 'Bearer token-4' },
    });

    await deleteUserPoster('poster-4', 'token-5');
    expect(apiMock.delete).toHaveBeenCalledWith('/poster/poster-4', {
      headers: { Authorization: 'Bearer token-5' },
    });
    expect(requireAuthHeadersFromTokenMock).toHaveBeenCalledWith('token-2');
    expect(requireAuthHeadersFromTokenMock).toHaveBeenCalledWith('token-3');
    expect(requireAuthHeadersFromTokenMock).toHaveBeenCalledWith('token-4');
    expect(requireAuthHeadersFromTokenMock).toHaveBeenCalledWith('token-5');
    expect(optionalAuthHeadersFromTokenMock).toHaveBeenCalledWith('token-1');
  });

  it('fetches event detail without token', async () => {
    apiMock.get.mockResolvedValue({});

    await fetchEventDetail('poster-9');

    expect(apiMock.get).toHaveBeenCalledWith('/events/poster-9', { headers: undefined });
    expect(optionalAuthHeadersFromTokenMock).toHaveBeenCalledWith(undefined);
  });
});
