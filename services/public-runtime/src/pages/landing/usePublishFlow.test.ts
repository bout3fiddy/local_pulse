import { createRoot, createSignal } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import { usePublishFlow } from './usePublishFlow';

const setAuthIntentMock = vi.fn();
const clearAuthIntentMock = vi.fn();
const consumeAuthIntentMock = vi.fn();

vi.mock('@/utils/authIntent', () => ({
  setAuthIntent: (intent: string) => setAuthIntentMock(intent),
  clearAuthIntent: () => clearAuthIntentMock(),
  consumeAuthIntent: () => consumeAuthIntentMock(),
}));

describe('usePublishFlow', () => {
  beforeEach(() => {
    setAuthIntentMock.mockReset();
    clearAuthIntentMock.mockReset();
    consumeAuthIntentMock.mockReset();
    window.history.replaceState({}, '', '/');
  });

  it('opens login modal and sets intent for guests', () => {
    createRoot((dispose) => {
      const [user] = createSignal(null);
      const flow = usePublishFlow(user);

      flow.handlePublishClick();

      expect(setAuthIntentMock).toHaveBeenCalledWith('upload');
      expect(flow.showLoginModal()).toBe(true);
      expect(flow.showUploadModal()).toBe(false);

      dispose();
    });
  });

  it('opens upload modal for authenticated users', () => {
    createRoot((dispose) => {
      const [user] = createSignal({ id: 'user-1' });
      const flow = usePublishFlow(user);

      flow.handlePublishClick();

      expect(flow.showUploadModal()).toBe(true);
      expect(setAuthIntentMock).not.toHaveBeenCalled();

      dispose();
    });
  });

  it('clears intent when login modal closes for guests', () => {
    createRoot((dispose) => {
      const [user] = createSignal(null);
      const flow = usePublishFlow(user);

      flow.handleLoginModalChange(false);

      expect(clearAuthIntentMock).toHaveBeenCalled();

      dispose();
    });
  });

  it('opens upload modal when upload intent is consumed after login', async () => {
    consumeAuthIntentMock.mockReturnValue('upload');

    await createRoot(async (dispose) => {
      const [user, setUser] = createSignal<{ id: string } | null>(null);
      const flow = usePublishFlow(user);

      setUser({ id: 'user-1' });
      await Promise.resolve();

      expect(flow.showUploadModal()).toBe(true);

      dispose();
    });
  });

  it('opens upload modal when deep-link intent is present', async () => {
    window.history.replaceState({}, '', '/?upload=1');
    await createRoot(async (dispose) => {
      const [user] = createSignal({ id: 'user-1' });
      const flow = usePublishFlow(user);

      await Promise.resolve();
      expect(flow.showUploadModal()).toBe(true);
      expect(window.location.search).toBe('');

      dispose();
    });
  });

  it('sets auth intent and draft id for deep-link when unauthenticated', async () => {
    window.history.replaceState({}, '', '/?draftId=draft-123');
    await createRoot(async (dispose) => {
      const [user] = createSignal(null);
      const flow = usePublishFlow(user);

      await Promise.resolve();
      expect(flow.showLoginModal()).toBe(true);
      expect(setAuthIntentMock).toHaveBeenCalledWith('upload');
      expect(flow.initialDraftId()).toBe('draft-123');

      dispose();
    });
  });

  it('opens upload modal for a specific review draft', () => {
    createRoot((dispose) => {
      const [user] = createSignal({ id: 'user-1' });
      const flow = usePublishFlow(user);

      flow.openUploadModalForDraft('draft-789');

      expect(flow.showUploadModal()).toBe(true);
      expect(flow.initialDraftId()).toBe('draft-789');

      dispose();
    });
  });

  it('clears initial draft id when upload modal closes', () => {
    createRoot((dispose) => {
      const [user] = createSignal({ id: 'user-1' });
      const flow = usePublishFlow(user);

      flow.openUploadModalForDraft('draft-789');
      flow.setShowUploadModal(false);

      expect(flow.showUploadModal()).toBe(false);
      expect(flow.initialDraftId()).toBeNull();

      dispose();
    });
  });
});
