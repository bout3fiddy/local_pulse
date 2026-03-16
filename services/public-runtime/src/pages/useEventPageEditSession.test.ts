import { describe, it, expect, vi, beforeEach } from 'vitest';
import { createRoot } from 'solid-js';
import { useEventPageEditSession } from './useEventPageEditSession';

vi.mock('@/stores/auth', () => ({
  getAccessToken: vi.fn(() => 'test-token'),
}));

vi.mock('@/lib/api/events', () => ({
  patchEventDetail: vi.fn(() => Promise.resolve({})),
}));

describe('useEventPageEditSession', () => {
  function createSession(detail: () => any = () => null) {
    let session!: ReturnType<typeof useEventPageEditSession>;
    createRoot((dispose) => {
      session = useEventPageEditSession(
        detail,
        () => 'test-poster-id',
        () => {},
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
});
