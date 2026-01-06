import { beforeEach, describe, expect, it, vi } from 'vitest';
import { fetchLikeStatus, toggleLike, removeLike } from './likes';

const apiMock = vi.hoisted(() => ({
  get: vi.fn(),
  post: vi.fn(),
  delete: vi.fn(),
}));

const buildAuthHeadersMock = vi.hoisted(() =>
  vi.fn((token?: string) => (token ? { Authorization: `Bearer ${token}` } : {}))
);

vi.mock('./client', () => ({
  api: apiMock,
}));

vi.mock('./auth', () => ({
  buildAuthHeaders: (token?: string) => buildAuthHeadersMock(token),
}));

describe('likes api', () => {
  beforeEach(() => {
    apiMock.get.mockReset();
    apiMock.post.mockReset();
    apiMock.delete.mockReset();
    buildAuthHeadersMock.mockClear();
  });

  it('fetches like status', async () => {
    apiMock.get.mockResolvedValueOnce({ liked: false, count: 0 });

    const result = await fetchLikeStatus('poster-1', null);

    expect(apiMock.get).toHaveBeenCalledWith('/events/poster-1/like', {
      headers: {},
    });
    expect(result.count).toBe(0);
  });

  it('toggles and removes likes', async () => {
    apiMock.post.mockResolvedValueOnce({ liked: true, count: 1 });
    apiMock.delete.mockResolvedValueOnce({ deleted: true, count: 0 });

    await toggleLike('poster-2', 'token-1');
    await removeLike('poster-2', 'token-1');

    expect(apiMock.post).toHaveBeenCalledWith(
      '/events/poster-2/like',
      undefined,
      { headers: { Authorization: 'Bearer token-1' } }
    );
    expect(apiMock.delete).toHaveBeenCalledWith('/events/poster-2/like', {
      headers: { Authorization: 'Bearer token-1' },
    });
  });
});
