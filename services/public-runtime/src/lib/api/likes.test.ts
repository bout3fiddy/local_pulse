import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fetchLikeStatus, toggleLike } from './likes';

const apiMock = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
}));

const authHeadersFromOptionalTokenMock = vi.hoisted(() =>
  vi.fn((token?: string) => (token ? { Authorization: `Bearer ${token}` } : {}))
);
const requireAuthHeadersFromTokenMock = vi.hoisted(() =>
  vi.fn((token: string) => ({ Authorization: `Bearer ${token}` }))
);

vi.mock('./client', () => ({
  api: apiMock,
}));

vi.mock('./session', () => ({
  authHeadersFromOptionalToken: (token?: string) => authHeadersFromOptionalTokenMock(token),
  requireAuthHeadersFromToken: (token: string) => requireAuthHeadersFromTokenMock(token),
}));

describe('likes api', () => {
  beforeEach(() => {
    apiMock.get.mockReset();
    apiMock.post.mockReset();
    authHeadersFromOptionalTokenMock.mockClear();
    requireAuthHeadersFromTokenMock.mockClear();
  });

  it('fetches like status', async () => {
    apiMock.get.mockResolvedValueOnce({ liked: false, count: 0 });

    const result = await fetchLikeStatus('poster-1', null);

    expect(apiMock.get).toHaveBeenCalledWith('/events/poster-1/like', {
      headers: {},
    });
    expect(authHeadersFromOptionalTokenMock).toHaveBeenCalledWith(null);
    expect(result.count).toBe(0);
  });

  it('toggles like', async () => {
    apiMock.post.mockResolvedValueOnce({ liked: true, count: 1 });

    await toggleLike('poster-2', 'token-1');

    expect(apiMock.post).toHaveBeenCalledWith(
      '/events/poster-2/like',
      undefined,
      { headers: { Authorization: 'Bearer token-1' } }
    );
    expect(requireAuthHeadersFromTokenMock).toHaveBeenCalledWith('token-1');
  });
});
