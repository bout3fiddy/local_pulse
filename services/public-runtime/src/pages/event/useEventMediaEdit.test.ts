import { describe, it, expect, vi, beforeEach } from 'vitest';
import { createRoot, createSignal, type Resource } from 'solid-js';
import type { EventDetail, PosterMedia } from '@localpulse/api-contracts';
import { useEventMediaEdit } from './useEventMediaEdit';
import type { EventPageEditSession } from './useEditSession';

vi.mock('@/stores/auth', () => ({
  getAccessToken: vi.fn(() => 'test-token'),
}));

function makeEditSession(isEditing: () => boolean): EventPageEditSession {
  return {
    isEditing,
    draft: () => ({}),
    dirty: () => false,
    status: () => 'idle',
    errorMessage: () => null,
    enterEditMode: () => {},
    exitEditMode: () => {},
    updateDraft: () => {},
    save: async () => {},
    markDirty: vi.fn(),
    registerPreSaveHook: vi.fn(),
  };
}

function makeDetail(): Resource<EventDetail | null> {
  const fn = (() => ({
    event: { title: 'Test' },
    poster: { poster_id: 'p1' },
    poster_url: 'https://example.com/p.jpg',
    poster_media: [],
    entities: [],
  } as unknown as EventDetail)) as unknown as Resource<EventDetail | null>;
  return fn;
}

// `createEffect` runs on the microtask queue; wait for the next microtask
// so `initFromProps()` has populated `items` before we assert on it.
const flushEffects = () => new Promise<void>((r) => queueMicrotask(() => r()));

describe('useEventMediaEdit', () => {
  beforeEach(() => vi.clearAllMocks());

  it('registers a pre-save hook on the edit session', () => {
    createRoot((dispose) => {
      const session = makeEditSession(() => false);
      const [media] = createSignal<PosterMedia[]>([]);
      useEventMediaEdit({
        detail: makeDetail(),
        editSession: session,
        posterMedia: media,
      });
      expect(session.registerPreSaveHook).toHaveBeenCalledTimes(1);
      dispose();
    });
  });

  it('projects inline media items into the UploadMediaItem shape once editing starts', async () => {
    const [isEditing, setIsEditing] = createSignal(false);
    let items!: ReturnType<ReturnType<typeof useEventMediaEdit>['inlineMediaItems']>;
    let dispose!: () => void;
    await new Promise<void>((resolve) => {
      createRoot(async (d) => {
        dispose = d;
        const session = makeEditSession(isEditing);
        const [media] = createSignal<PosterMedia[]>([
          {
            id: 'm1',
            poster_id: 'p1',
            media_type: 'image',
            sort_order: 0,
            is_primary: true,
            width: null,
            height: null,
            duration_seconds: null,
            media_url: 'https://example.com/a.jpg',
            preview_url: null,
          },
        ]);
        const result = useEventMediaEdit({
          detail: makeDetail(),
          editSession: session,
          posterMedia: media,
        });
        setIsEditing(true);
        await flushEffects();
        items = result.inlineMediaItems();
        resolve();
      });
    });
    expect(items.length).toBe(1);
    expect(items[0]?.previewUrl).toBe('https://example.com/a.jpg');
    expect(items[0]?.isPrimary).toBe(true);
    dispose();
  });

  it('selects the primary media item for edit preview', async () => {
    const [isEditing, setIsEditing] = createSignal(false);
    let primaryId: string | undefined;
    let dispose!: () => void;
    await new Promise<void>((resolve) => {
      createRoot(async (d) => {
        dispose = d;
        const session = makeEditSession(isEditing);
        const [media] = createSignal<PosterMedia[]>([
          {
            id: 'm1',
            poster_id: 'p1',
            media_type: 'image',
            sort_order: 0,
            is_primary: false,
            width: null,
            height: null,
            duration_seconds: null,
            media_url: 'https://example.com/a.jpg',
            preview_url: null,
          },
          {
            id: 'm2',
            poster_id: 'p1',
            media_type: 'image',
            sort_order: 1,
            is_primary: true,
            width: null,
            height: null,
            duration_seconds: null,
            media_url: 'https://example.com/b.jpg',
            preview_url: null,
          },
        ]);
        const result = useEventMediaEdit({
          detail: makeDetail(),
          editSession: session,
          posterMedia: media,
        });
        setIsEditing(true);
        await flushEffects();
        primaryId = result.editPrimaryMedia()?.id;
        resolve();
      });
    });
    expect(primaryId).toBe('m2');
    dispose();
  });
});
