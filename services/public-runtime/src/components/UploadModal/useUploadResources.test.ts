import { createRoot, createSignal } from 'solid-js';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import type { Draft } from '@/lib/api/drafts';
import { useUploadResources } from './useUploadResources';

const fetchDraftsMock = vi.fn();
const fetchUserPostersMock = vi.fn();

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => 'token-123',
  isAuthBypassed: () => false,
}));

vi.mock('@/lib/api/drafts', () => ({
  fetchDrafts: () => fetchDraftsMock(),
}));

vi.mock('@/lib/api/events', () => ({
  fetchUserPosters: (token: string) => fetchUserPostersMock(token),
}));

const buildDraft = (id: string, overrides: Partial<Draft> = {}): Draft => ({
  id,
  user_email: 'user@example.com',
  urls: [],
  ticket_url: null,
  location_hint: null,
  extra_context: null,
  status: 'processing',
  error_message: null,
  metadata: null,
  created_at: '2026-01-01T00:00:00Z',
  updated_at: '2026-01-01T00:00:00Z',
  ...overrides,
});

const flushEffects = async () => {
  await Promise.resolve();
  await Promise.resolve();
};

describe('useUploadResources', () => {
  beforeEach(() => {
    fetchDraftsMock.mockReset();
    fetchUserPostersMock.mockReset();
    fetchDraftsMock.mockReturnValue(new Promise(() => {}));
    fetchUserPostersMock.mockReturnValue(new Promise(() => {}));
  });

  it('provides initial empty values while loading', async () => {
    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const [open] = createSignal(true);
        const [isAuthenticated] = createSignal(true);

        const resources = useUploadResources(open, isAuthenticated);

        await Promise.resolve();
        expect(resources.drafts()).toEqual([]);
        expect(resources.draftsLoading()).toBe(true);
        expect(resources.publishedPosters()).toEqual([]);
        expect(resources.publishedLoading()).toBe(true);

        dispose();
        resolve();
      });
    });
  });

  it('keeps unchanged draft object references when one draft is deleted', async () => {
    const firstDraft = buildDraft('draft-1');
    const secondDraft = buildDraft('draft-2', { updated_at: '2026-01-02T00:00:00Z' });

    fetchDraftsMock
      .mockResolvedValueOnce([firstDraft, secondDraft])
      .mockResolvedValueOnce([{ ...secondDraft }]);
    fetchUserPostersMock.mockResolvedValue([]);

    await new Promise<void>((resolve) => {
      createRoot(async (dispose) => {
        const [open] = createSignal(true);
        const [isAuthenticated] = createSignal(true);

        const resources = useUploadResources(open, isAuthenticated);

        await flushEffects();
        const initialDrafts = resources.drafts();
        expect(initialDrafts).toHaveLength(2);
        const retainedReference = initialDrafts[1];

        await resources.refetchDrafts();
        await flushEffects();

        expect(resources.drafts()).toHaveLength(1);
        expect(resources.drafts()[0]).toBe(retainedReference);
        expect(fetchDraftsMock).toHaveBeenCalledTimes(2);

        dispose();
        resolve();
      });
    });
  });
});
