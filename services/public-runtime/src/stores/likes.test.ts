import { describe, expect, it, vi, beforeEach } from 'vitest';
import {
  clearLikeStates,
  ensureLikeState,
  ensureLikeStates,
  getLikeState,
  getLikeStates,
  mergeLikeStates,
  setLikeState,
} from './likes';

const fetchLikeStatusMock = vi.hoisted(() => vi.fn());
const fetchLikeStatusBatchMock = vi.hoisted(() => vi.fn());

vi.mock('@/lib/api/likes', () => ({
  fetchLikeStatus: (...args: unknown[]) => fetchLikeStatusMock(...args),
  fetchLikeStatusBatch: (...args: unknown[]) => fetchLikeStatusBatchMock(...args),
}));

describe('likes store', () => {
  beforeEach(() => {
    clearLikeStates();
    fetchLikeStatusMock.mockReset();
    fetchLikeStatusBatchMock.mockReset();
  });

  describe('getLikeState / setLikeState', () => {
    it('returns undefined for unknown poster', () => {
      expect(getLikeState('unknown')).toBeUndefined();
    });

    it('stores and retrieves a like state', () => {
      setLikeState('poster-1', { liked: true, count: 5 });
      expect(getLikeState('poster-1')).toEqual({ liked: true, count: 5 });
    });

    it('removes a like state when set to null', () => {
      setLikeState('poster-1', { liked: true, count: 1 });
      setLikeState('poster-1', null);
      expect(getLikeState('poster-1')).toBeUndefined();
    });

    it('does not mutate state when removing non-existent key', () => {
      const before = getLikeStates();
      setLikeState('nonexistent', null);
      expect(getLikeStates()).toBe(before);
    });
  });

  describe('getLikeStates', () => {
    it('returns empty record initially', () => {
      expect(getLikeStates()).toEqual({});
    });

    it('returns all stored states', () => {
      setLikeState('a', { liked: true, count: 1 });
      setLikeState('b', { liked: false, count: 0 });
      expect(getLikeStates()).toEqual({
        a: { liked: true, count: 1 },
        b: { liked: false, count: 0 },
      });
    });
  });

  describe('mergeLikeStates', () => {
    it('merges new states into existing', () => {
      setLikeState('a', { liked: true, count: 1 });
      mergeLikeStates({ b: { liked: false, count: 0 } });
      expect(getLikeState('a')).toEqual({ liked: true, count: 1 });
      expect(getLikeState('b')).toEqual({ liked: false, count: 0 });
    });

    it('overwrites existing state on merge', () => {
      setLikeState('a', { liked: true, count: 1 });
      mergeLikeStates({ a: { liked: false, count: 10 } });
      expect(getLikeState('a')).toEqual({ liked: false, count: 10 });
    });

    it('no-ops when given an empty object', () => {
      setLikeState('a', { liked: true, count: 1 });
      const before = getLikeStates();
      mergeLikeStates({});
      expect(getLikeStates()).toBe(before);
    });
  });

  describe('clearLikeStates', () => {
    it('clears all stored states', () => {
      setLikeState('a', { liked: true, count: 1 });
      setLikeState('b', { liked: false, count: 2 });
      clearLikeStates();
      expect(getLikeStates()).toEqual({});
    });
  });

  describe('ensureLikeState', () => {
    it('fetches and stores like status for a poster', async () => {
      fetchLikeStatusMock.mockResolvedValueOnce({ liked: true, count: 3 });

      const result = await ensureLikeState('poster-1', 'token-abc');

      expect(fetchLikeStatusMock).toHaveBeenCalledWith('poster-1', 'token-abc');
      expect(result).toEqual({ liked: true, count: 3 });
      expect(getLikeState('poster-1')).toEqual({ liked: true, count: 3 });
    });

    it('returns cached state without fetching when already present', async () => {
      setLikeState('poster-1', { liked: false, count: 0 });

      const result = await ensureLikeState('poster-1', 'token-abc');

      expect(fetchLikeStatusMock).not.toHaveBeenCalled();
      expect(result).toEqual({ liked: false, count: 0 });
    });

    it('re-fetches when force option is set', async () => {
      setLikeState('poster-1', { liked: false, count: 0 });
      fetchLikeStatusMock.mockResolvedValueOnce({ liked: true, count: 1 });

      const result = await ensureLikeState('poster-1', 'token-abc', { force: true });

      expect(fetchLikeStatusMock).toHaveBeenCalledWith('poster-1', 'token-abc');
      expect(result).toEqual({ liked: true, count: 1 });
    });

    it('deduplicates concurrent requests for the same poster and token', async () => {
      let resolveRequest!: (v: { liked: boolean; count: number }) => void;
      fetchLikeStatusMock.mockReturnValueOnce(
        new Promise((resolve) => {
          resolveRequest = resolve;
        }),
      );

      const p1 = ensureLikeState('poster-1', 'tok');
      const p2 = ensureLikeState('poster-1', 'tok');

      expect(fetchLikeStatusMock).toHaveBeenCalledTimes(1);

      resolveRequest({ liked: true, count: 2 });

      const [r1, r2] = await Promise.all([p1, p2]);
      expect(r1).toEqual({ liked: true, count: 2 });
      expect(r2).toEqual({ liked: true, count: 2 });
    });

    it('allows new request after previous one completes', async () => {
      fetchLikeStatusMock
        .mockResolvedValueOnce({ liked: false, count: 0 })
        .mockResolvedValueOnce({ liked: true, count: 1 });

      await ensureLikeState('poster-1', 'tok', { force: true });
      await ensureLikeState('poster-1', 'tok', { force: true });

      expect(fetchLikeStatusMock).toHaveBeenCalledTimes(2);
    });
  });

  describe('ensureLikeStates', () => {
    it('returns empty for empty input', async () => {
      const result = await ensureLikeStates([], 'token');
      expect(result).toEqual({});
      expect(fetchLikeStatusBatchMock).not.toHaveBeenCalled();
    });

    it('skips posters already in the store', async () => {
      setLikeState('a', { liked: true, count: 1 });
      fetchLikeStatusBatchMock.mockResolvedValueOnce({
        items: [{ poster_id: 'b', liked: false, count: 0 }],
      });

      await ensureLikeStates(['a', 'b'], 'token');

      expect(fetchLikeStatusBatchMock).toHaveBeenCalledWith(['b'], 'token');
    });

    it('returns empty when all posters are already cached', async () => {
      setLikeState('a', { liked: true, count: 1 });
      setLikeState('b', { liked: false, count: 0 });

      const result = await ensureLikeStates(['a', 'b'], 'token');

      expect(result).toEqual({});
      expect(fetchLikeStatusBatchMock).not.toHaveBeenCalled();
    });

    it('fetches and merges batch like states', async () => {
      fetchLikeStatusBatchMock.mockResolvedValueOnce({
        items: [
          { poster_id: 'a', liked: true, count: 3 },
          { poster_id: 'b', liked: false, count: 0 },
        ],
      });

      const result = await ensureLikeStates(['a', 'b'], 'token');

      expect(result).toEqual({
        a: { liked: true, count: 3 },
        b: { liked: false, count: 0 },
      });
      expect(getLikeState('a')).toEqual({ liked: true, count: 3 });
      expect(getLikeState('b')).toEqual({ liked: false, count: 0 });
    });

    it('respects limit option', async () => {
      fetchLikeStatusBatchMock.mockResolvedValueOnce({
        items: [{ poster_id: 'a', liked: true, count: 1 }],
      });

      await ensureLikeStates(['a', 'b', 'c'], 'token', { limit: 1 });

      expect(fetchLikeStatusBatchMock).toHaveBeenCalledWith(['a'], 'token');
    });

    it('deduplicates poster ids in input', async () => {
      fetchLikeStatusBatchMock.mockResolvedValueOnce({
        items: [{ poster_id: 'a', liked: true, count: 1 }],
      });

      await ensureLikeStates(['a', 'a', 'a'], 'token');

      expect(fetchLikeStatusBatchMock).toHaveBeenCalledWith(['a'], 'token');
    });

    it('skips merge when shouldApply returns false', async () => {
      fetchLikeStatusBatchMock.mockResolvedValueOnce({
        items: [{ poster_id: 'a', liked: true, count: 5 }],
      });

      const result = await ensureLikeStates(['a'], 'token', {
        shouldApply: () => false,
      });

      expect(result).toEqual({});
      expect(getLikeState('a')).toBeUndefined();
    });

    it('deduplicates concurrent batch requests with same key', async () => {
      let resolveBatch!: (v: { items: Array<{ poster_id: string; liked: boolean; count: number }> }) => void;
      fetchLikeStatusBatchMock.mockReturnValueOnce(
        new Promise((resolve) => {
          resolveBatch = resolve;
        }),
      );

      const p1 = ensureLikeStates(['a'], 'token');
      const p2 = ensureLikeStates(['a'], 'token');

      expect(fetchLikeStatusBatchMock).toHaveBeenCalledTimes(1);

      resolveBatch({ items: [{ poster_id: 'a', liked: true, count: 1 }] });

      const [r1, r2] = await Promise.all([p1, p2]);
      expect(r1).toEqual({ a: { liked: true, count: 1 } });
      expect(r2).toEqual({ a: { liked: true, count: 1 } });
    });

    it('uses shouldFetch to control which posters are fetched', async () => {
      setLikeState('a', { liked: true, count: 1 });
      fetchLikeStatusBatchMock.mockResolvedValueOnce({
        items: [
          { poster_id: 'a', liked: false, count: 10 },
          { poster_id: 'b', liked: false, count: 0 },
        ],
      });

      await ensureLikeStates(['a', 'b'], 'token', {
        shouldFetch: () => true,
      });

      // Both should be fetched since shouldFetch always returns true
      expect(fetchLikeStatusBatchMock).toHaveBeenCalledWith(['a', 'b'], 'token');
    });
  });
});
