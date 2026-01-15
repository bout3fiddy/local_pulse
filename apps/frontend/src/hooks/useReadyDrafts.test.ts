import { createRoot, createSignal } from 'solid-js';
import { describe, it, expect, vi, beforeEach, afterEach } from 'vitest';
import { useReadyDrafts } from './useReadyDrafts';
import { decrementModalCount, incrementModalCount, isModalOpen } from '@/stores/modal';

const fetchDraftsMock = vi.fn();
const getAccessTokenMock = vi.fn();

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => getAccessTokenMock(),
}));

describe('useReadyDrafts', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    fetchDraftsMock.mockReset();
    getAccessTokenMock.mockReturnValue('token-123');
    while (isModalOpen()) {
      decrementModalCount();
    }
  });

  afterEach(() => {
    vi.useRealTimers();
  });

  vi.mock('@/lib/api/drafts', () => ({
    fetchDrafts: () => fetchDraftsMock(),
  }));

  async function flushMicrotasks() {
    await Promise.resolve();
    await Promise.resolve();
  }

  it('counts ready and processing drafts by status', async () => {
    fetchDraftsMock.mockResolvedValue([
      { id: '1', status: 'ready', image_storage_path: 'img1' },
      { id: '2', status: 'processing', image_storage_path: 'img2' },
      { id: '3', status: 'failed', image_storage_path: 'img3' },
    ]);

    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const [auth, setAuth] = createSignal(true);
        const hook = useReadyDrafts(auth);

        setAuth(true);
        await flushMicrotasks();

        expect(hook.readyCount()).toBe(1);
        expect(hook.processingCount()).toBe(1);
        expect(hook.hasReadyDrafts()).toBe(true);

        dispose();
        resolve();
      });
    });
  });

  it('does not treat drafts without ready status as ready', async () => {
    fetchDraftsMock.mockResolvedValue([
      { id: '1', image_storage_path: 'img1' },
      { id: '2', image_storage_path: null },
    ]);

    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const [auth] = createSignal(true);
        const hook = useReadyDrafts(auth);
        await flushMicrotasks();

        expect(hook.readyCount()).toBe(0);
        expect(hook.processingCount()).toBe(0);

        dispose();
        resolve();
      });
    });
  });

  it('does not poll when unauthenticated', async () => {
    fetchDraftsMock.mockResolvedValue([]);
    getAccessTokenMock.mockReturnValue(null);
    const setIntervalSpy = vi.spyOn(globalThis, 'setInterval');

    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const [auth] = createSignal(false);
        useReadyDrafts(auth);
        await flushMicrotasks();
        expect(fetchDraftsMock).not.toHaveBeenCalled();
        expect(setIntervalSpy).not.toHaveBeenCalled();
        dispose();
        resolve();
      });
    });
  });

  it('does not poll when disabled', async () => {
    fetchDraftsMock.mockResolvedValue([]);
    const setIntervalSpy = vi.spyOn(globalThis, 'setInterval');

    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const [auth] = createSignal(true);
        const [enabled] = createSignal(false);
        useReadyDrafts(auth, enabled);
        await flushMicrotasks();
        expect(fetchDraftsMock).not.toHaveBeenCalled();
        expect(setIntervalSpy).not.toHaveBeenCalled();
        dispose();
        resolve();
      });
    });
  });

  it('does not fetch drafts while a modal is open', async () => {
    fetchDraftsMock.mockResolvedValue([
      { id: '1', status: 'ready', image_storage_path: 'img1' },
    ]);
    incrementModalCount();

    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const [auth] = createSignal(true);
        useReadyDrafts(auth);
        await flushMicrotasks();

        expect(fetchDraftsMock).not.toHaveBeenCalled();
        dispose();
        resolve();
      });
    });

    decrementModalCount();
  });
});
