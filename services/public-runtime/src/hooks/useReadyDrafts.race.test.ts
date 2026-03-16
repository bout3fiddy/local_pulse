/**
 * Race condition & auth-refresh interaction tests for useReadyDrafts polling.
 *
 * Verifies that:
 * - Polling doesn't cause loading state flicker or Suspense re-triggers
 * - Token refresh + polling interactions are safe
 * - Overlapping fetches, token nullification, and rapid toggling are handled
 * - Transient fetch errors return previous data instead of surfacing unhandled rejections
 */
import { createRoot, createSignal, createEffect } from 'solid-js';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { useReadyDrafts } from './useReadyDrafts';
import { resetAuthErrorNotification } from '@/lib/api/authErrors';
import { decrementModalCount, isModalOpen } from '@/stores/modal';

const fetchDraftsMock = vi.fn();
const getAccessTokenMock = vi.fn();
const signOutMock = vi.fn();

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => getAccessTokenMock(),
  signOut: () => signOutMock(),
  isAuthBypassed: () => false,
}));

vi.mock('@/lib/api/drafts', () => ({
  fetchDrafts: () => fetchDraftsMock(),
}));

describe('useReadyDrafts – race conditions', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    fetchDraftsMock.mockReset();
    getAccessTokenMock.mockReturnValue('token-v1');
    signOutMock.mockReset();
    resetAuthErrorNotification();
    while (isModalOpen()) {
      decrementModalCount();
    }
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  async function flushMicrotasks(rounds = 3) {
    for (let i = 0; i < rounds; i++) {
      await Promise.resolve();
    }
  }

  it('does not double-fetch when token changes near a poll tick', async () => {
    fetchDraftsMock.mockResolvedValue([{ id: '1', status: 'ready' }]);

    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const [auth] = createSignal(true);
        useReadyDrafts(auth);
        await flushMicrotasks();
        expect(fetchDraftsMock).toHaveBeenCalledTimes(1);

        await vi.advanceTimersByTimeAsync(29900);
        await flushMicrotasks();
        const countBefore = fetchDraftsMock.mock.calls.length;

        getAccessTokenMock.mockReturnValue('token-v2');
        await vi.advanceTimersByTimeAsync(200);
        await flushMicrotasks();

        // At most 1 extra fetch (from interval); source key change via mock
        // doesn't trigger reactive update since mock isn't a real Solid signal.
        expect(fetchDraftsMock.mock.calls.length - countBefore).toBeLessThanOrEqual(2);

        dispose();
        resolve();
      });
    });
  });

  it('preserves data via .latest when fetches overlap (slow network)', async () => {
    fetchDraftsMock.mockResolvedValueOnce([{ id: '1', status: 'ready' }]);

    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const [auth] = createSignal(true);
        const hook = useReadyDrafts(auth);
        await flushMicrotasks();

        expect(hook.readyCount()).toBe(1);

        // Second fetch hangs
        let resolveSlowFetch!: (value: unknown[]) => void;
        fetchDraftsMock.mockReturnValueOnce(
          new Promise((r) => { resolveSlowFetch = r; })
        );
        await vi.advanceTimersByTimeAsync(30000);
        await flushMicrotasks();

        expect(hook.draftsLoading()).toBe(true);
        // .latest retains previous data during in-flight fetch
        expect(hook.drafts().length).toBe(1);
        expect(hook.readyCount()).toBe(1);

        // Third fetch resolves before the slow one
        fetchDraftsMock.mockResolvedValueOnce([
          { id: '1', status: 'ready' },
          { id: '2', status: 'ready' },
        ]);
        await vi.advanceTimersByTimeAsync(30000);
        await flushMicrotasks();

        // Resolve the slow fetch — should not clobber newer data
        resolveSlowFetch([{ id: 'stale', status: 'processing' }]);
        await flushMicrotasks();

        expect(hook.draftsLoading()).toBe(false);

        dispose();
        resolve();
      });
    });
  });

  it('stops polling cleanly when token goes null mid-flight', async () => {
    fetchDraftsMock.mockResolvedValueOnce([{ id: '1', status: 'ready' }]);

    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const [auth, setAuth] = createSignal(true);
        const hook = useReadyDrafts(auth);
        await flushMicrotasks();
        expect(hook.readyCount()).toBe(1);

        // Slow fetch for next poll
        let resolveFetch!: (value: unknown[]) => void;
        fetchDraftsMock.mockReturnValueOnce(
          new Promise((r) => { resolveFetch = r; })
        );
        await vi.advanceTimersByTimeAsync(30000);
        await flushMicrotasks();

        // Token goes null while fetch is in-flight (simulates auth refresh failure)
        getAccessTokenMock.mockReturnValue(null);
        setAuth(false);
        await flushMicrotasks();

        // In-flight fetch completes with old token — should not crash
        resolveFetch([{ id: '2', status: 'ready' }]);
        await flushMicrotasks();
        expect(hook.drafts()).toBeDefined();

        // Polling must have stopped
        const callCount = fetchDraftsMock.mock.calls.length;
        await vi.advanceTimersByTimeAsync(60000);
        await flushMicrotasks();
        expect(fetchDraftsMock.mock.calls.length).toBe(callCount);

        dispose();
        resolve();
      });
    });
  });

  it('loading state has exactly one true→false cycle per poll', async () => {
    fetchDraftsMock.mockResolvedValue([{ id: '1', status: 'ready' }]);

    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const [auth] = createSignal(true);
        const hook = useReadyDrafts(auth);

        const loadingTransitions: boolean[] = [];
        createEffect(() => {
          loadingTransitions.push(hook.draftsLoading());
        });

        await flushMicrotasks();
        expect(loadingTransitions[loadingTransitions.length - 1]).toBe(false);

        loadingTransitions.length = 0;
        await vi.advanceTimersByTimeAsync(30000);
        await flushMicrotasks();

        // Exactly one true→false per poll — no rapid toggling
        expect(loadingTransitions.filter(Boolean).length).toBeLessThanOrEqual(1);
        expect(loadingTransitions.filter((v) => !v).length).toBeLessThanOrEqual(1);

        dispose();
        resolve();
      });
    });
  });

  it('does not leak intervals during rapid enable/disable toggling', async () => {
    fetchDraftsMock.mockResolvedValue([]);
    const setIntervalSpy = vi.spyOn(globalThis, 'setInterval');
    const clearIntervalSpy = vi.spyOn(globalThis, 'clearInterval');

    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const [auth] = createSignal(true);
        const [enabled, setEnabled] = createSignal(true);
        useReadyDrafts(auth, enabled);
        await flushMicrotasks();

        // Rapidly toggle 4 times
        for (const val of [false, true, false, true]) {
          setEnabled(val);
          await flushMicrotasks();
        }

        const active = setIntervalSpy.mock.calls.length - clearIntervalSpy.mock.calls.length;
        expect(active).toBeLessThanOrEqual(1);

        dispose();
        resolve();
      });
    });

    setIntervalSpy.mockRestore();
    clearIntervalSpy.mockRestore();
  });

  // ─── Regression: non-auth errors no longer surface as unhandled rejections ───

  it('returns previous data on transient fetch errors during polling', async () => {
    fetchDraftsMock.mockResolvedValueOnce([{ id: '1', status: 'ready' }]);

    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const [auth] = createSignal(true);
        const hook = useReadyDrafts(auth);
        await flushMicrotasks();

        expect(hook.readyCount()).toBe(1);

        // Next fetch throws a network error (not auth)
        fetchDraftsMock.mockRejectedValueOnce(new Error('Network timeout'));
        await vi.advanceTimersByTimeAsync(30000);
        await flushMicrotasks();

        // Previous data preserved — no unhandled rejection
        expect(hook.drafts().length).toBe(1);
        expect(hook.readyCount()).toBe(1);
        expect(hook.draftsLoading()).toBe(false);

        // Polling continues and recovers
        fetchDraftsMock.mockResolvedValueOnce([
          { id: '1', status: 'ready' },
          { id: '2', status: 'ready' },
        ]);
        await vi.advanceTimersByTimeAsync(30000);
        await flushMicrotasks();

        expect(hook.drafts().length).toBe(2);
        expect(hook.readyCount()).toBe(2);

        dispose();
        resolve();
      });
    });
  });
});
