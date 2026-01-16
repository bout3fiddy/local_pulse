import { createRoot, createSignal } from 'solid-js';
import { describe, expect, it, vi, beforeEach } from 'vitest';
import { useUploadResources } from './useUploadResources';

const fetchDraftsMock = vi.fn();
const fetchUserPostersMock = vi.fn();

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => 'token-123',
}));

vi.mock('@/lib/api/drafts', () => ({
  fetchDrafts: () => fetchDraftsMock(),
}));

vi.mock('@/lib/api/events', () => ({
  fetchUserPosters: (token: string) => fetchUserPostersMock(token),
}));

describe('useUploadResources', () => {
  beforeEach(() => {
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
});
