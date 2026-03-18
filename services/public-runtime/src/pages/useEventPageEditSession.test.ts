import { describe, it, expect, vi, beforeEach } from 'vitest';
import { createRoot } from 'solid-js';
import { useEventPageEditSession } from './useEventPageEditSession';
import { patchEventDetail } from '@/lib/api/events';

vi.mock('@/stores/auth', () => ({
  getAccessToken: vi.fn(() => 'test-token'),
}));

vi.mock('@/lib/api/events', () => ({
  patchEventDetail: vi.fn(() => Promise.resolve({})),
}));

describe('useEventPageEditSession', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  function createSession(detail: () => any = () => null) {
    let session!: ReturnType<typeof useEventPageEditSession>;
    createRoot((dispose) => {
      session = useEventPageEditSession(
        detail,
        () => 'test-poster-id',
        { onSaveSuccess: () => {} },
      );
      dispose();
    });
    return session;
  }

  it('starts in non-editing mode', () => {
    const session = createSession();
    expect(session.isEditing()).toBe(false);
    expect(session.dirty()).toBe(false);
    expect(session.status()).toBe('idle');
  });

  it('enters and exits edit mode', () => {
    const session = createSession();
    session.enterEditMode();
    expect(session.isEditing()).toBe(true);
    session.exitEditMode();
    expect(session.isEditing()).toBe(false);
  });

  it('tracks draft changes and dirty state', () => {
    const session = createSession();
    session.enterEditMode();
    expect(session.dirty()).toBe(false);
    session.updateDraft('title', 'New Title');
    expect(session.dirty()).toBe(true);
    expect(session.draft().title).toBe('New Title');
  });

  it('clears draft on exit', () => {
    const session = createSession();
    session.enterEditMode();
    session.updateDraft('title', 'Draft');
    session.exitEditMode();
    expect(session.draft().title).toBeUndefined();
    expect(session.dirty()).toBe(false);
  });

  it('does not dispatch concurrent saves while one is already in flight', async () => {
    let resolveSave!: () => void;
    const mockedPatchEventDetail = patchEventDetail as ReturnType<typeof vi.fn>;
    mockedPatchEventDetail.mockImplementationOnce(
      () => new Promise((resolve) => { resolveSave = () => resolve({} as any); })
    );

    const session = createSession();
    session.enterEditMode();
    session.updateDraft('title', 'New Title');

    const firstSave = session.save();
    const secondSave = session.save();

    expect(patchEventDetail).toHaveBeenCalledTimes(1);

    resolveSave();
    await Promise.all([firstSave, secondSave]);
  });

  it('runs the cancel callback before leaving edit mode on Escape', () => {
    const onCancel = vi.fn();
    let session!: ReturnType<typeof useEventPageEditSession>;
    let dispose!: () => void;

    createRoot((rootDispose) => {
      dispose = rootDispose;
      session = useEventPageEditSession(
        () => null,
        () => 'test-poster-id',
        { onSaveSuccess: () => {}, onCancel },
      );
    });

    session.enterEditMode();
    document.dispatchEvent(new KeyboardEvent('keydown', { key: 'Escape' }));

    expect(onCancel).toHaveBeenCalledTimes(1);
    expect(session.isEditing()).toBe(false);

    dispose();
  });
});
