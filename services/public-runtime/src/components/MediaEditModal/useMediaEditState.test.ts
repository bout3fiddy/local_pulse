import { createRoot, createSignal } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { PosterMedia } from '@localpulse/api-contracts';
import { useMediaEditState } from './useMediaEditState';

const replacePosterMediaMock = vi.fn();
const uploadPosterMediaMock = vi.fn();
const syncPosterMediaMock = vi.fn();
const deletePosterMediaMock = vi.fn();

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => 'token-123',
}));

vi.mock('@/utils/fileValidation', () => ({
  getMediaType: () => 'image',
}));

vi.mock('@/lib/api/events', () => ({
  replacePosterMedia: (...args: unknown[]) => replacePosterMediaMock(...args),
  uploadPosterMedia: (...args: unknown[]) => uploadPosterMediaMock(...args),
  syncPosterMedia: (...args: unknown[]) => syncPosterMediaMock(...args),
  deletePosterMedia: (...args: unknown[]) => deletePosterMediaMock(...args),
}));

describe('useMediaEditState', () => {
  const originalCreateObjectURL = URL.createObjectURL;
  const originalRevokeObjectURL = URL.revokeObjectURL;

  beforeEach(() => {
    replacePosterMediaMock.mockReset();
    uploadPosterMediaMock.mockReset();
    syncPosterMediaMock.mockReset();
    deletePosterMediaMock.mockReset();
    replacePosterMediaMock.mockResolvedValue({
      id: 'server-1',
      poster_id: 'poster-1',
      media_type: 'image',
      sort_order: 0,
      is_primary: true,
      width: null,
      height: null,
      duration_seconds: null,
      media_url: '/replaced.jpg',
      preview_url: null,
    });
    uploadPosterMediaMock.mockResolvedValue({
      id: 'server-2',
      poster_id: 'poster-1',
      media_type: 'image',
      sort_order: 1,
      is_primary: false,
      width: null,
      height: null,
      duration_seconds: null,
      media_url: '/uploaded.jpg',
      preview_url: null,
    });
    syncPosterMediaMock.mockResolvedValue(undefined);
    deletePosterMediaMock.mockResolvedValue(undefined);
    URL.createObjectURL = vi.fn(() => 'blob:preview');
    URL.revokeObjectURL = vi.fn();
  });

  afterEach(() => {
    URL.createObjectURL = originalCreateObjectURL;
    URL.revokeObjectURL = originalRevokeObjectURL;
  });

  it('replaces server media in place after reopening the modal', async () => {
    await createRoot(async (dispose) => {
      const [media, setMedia] = createSignal<PosterMedia[]>([
        {
          id: 'server-1',
          poster_id: 'poster-1',
          media_type: 'image',
          sort_order: 0,
          is_primary: true,
          width: null,
          height: null,
          duration_seconds: null,
          media_url: '/original.jpg',
          preview_url: null,
        },
      ]);
      const state = useMediaEditState({
        posterId: () => 'poster-1',
        media,
      });

      state.initFromProps();
      state.replaceItem('server-1', new File(['replacement'], 'replacement.jpg', { type: 'image/jpeg' }));

      const previewItems = state.items().map((item) => ({
        id: item.id,
        poster_id: 'poster-1',
        media_type: item.media_type,
        sort_order: item.sort_order,
        is_primary: item.is_primary,
        width: null,
        height: null,
        duration_seconds: null,
        media_url: item.src,
        preview_url: null,
      }));
      setMedia(previewItems);

      state.initFromProps();
      await state.createCommitFn()();

      expect(replacePosterMediaMock).toHaveBeenCalledTimes(1);
      expect(replacePosterMediaMock).toHaveBeenCalledWith(
        'poster-1',
        'server-1',
        expect.any(File),
        {
          media_type: 'image',
          sort_order: 0,
          is_primary: true,
        },
        'token-123',
      );
      expect(uploadPosterMediaMock).not.toHaveBeenCalled();
      expect(deletePosterMediaMock).not.toHaveBeenCalled();
      expect(syncPosterMediaMock).toHaveBeenCalledWith(
        'poster-1',
        [{ id: 'server-1', sort_order: 0, is_primary: true }],
        'token-123',
      );

      dispose();
    });
  });

  it('promotes new file to primary with sort_order 0 when only a seed item is present', () => {
    createRoot((dispose) => {
      const seedItem: PosterMedia = {
        id: 'poster-seed:original',
        poster_id: 'poster-1',
        media_type: 'image',
        sort_order: 0,
        is_primary: true,
        width: null,
        height: null,
        duration_seconds: null,
        media_url: '/image.jpg',
        preview_url: null,
      };
      const [media] = createSignal<PosterMedia[]>([seedItem]);
      const state = useMediaEditState({ posterId: () => 'poster-1', media });
      state.initFromProps();
      state.addFile(new File(['img'], 'img.jpg', { type: 'image/jpeg' }));

      const newItem = state.items().find((i) => i.id.startsWith('local-'));
      expect(newItem?.is_primary).toBe(true);
      expect(newItem?.sort_order).toBe(0);
      const seed = state.items().find((i) => i.id === 'poster-seed:original');
      expect(seed?.is_primary).toBe(false);

      dispose();
    });
  });

  it('uploads new file added alongside a seed with sort_order 0 and is_primary true', async () => {
    await createRoot(async (dispose) => {
      const seedItem: PosterMedia = {
        id: 'poster-seed:original',
        poster_id: 'poster-1',
        media_type: 'image',
        sort_order: 0,
        is_primary: true,
        width: null,
        height: null,
        duration_seconds: null,
        media_url: '/image.jpg',
        preview_url: null,
      };
      const [media] = createSignal<PosterMedia[]>([seedItem]);
      const state = useMediaEditState({ posterId: () => 'poster-1', media });
      state.initFromProps();
      state.addFile(new File(['img'], 'img.jpg', { type: 'image/jpeg' }));
      await state.createCommitFn()();

      expect(uploadPosterMediaMock).toHaveBeenCalledTimes(1);
      expect(uploadPosterMediaMock).toHaveBeenCalledWith(
        'poster-1',
        expect.any(File),
        { media_type: 'image', sort_order: 0, is_primary: true },
        'token-123',
      );
      expect(deletePosterMediaMock).not.toHaveBeenCalled();
      expect(syncPosterMediaMock).toHaveBeenCalledWith(
        'poster-1',
        [{ id: 'server-2', sort_order: 0, is_primary: true }],
        'token-123',
      );

      dispose();
    });
  });

  it('dirty() is false when props contain a seed item alongside a real item and nothing has changed', () => {
    createRoot((dispose) => {
      const [media] = createSignal<PosterMedia[]>([
        {
          id: 'poster-seed:original',
          poster_id: 'poster-1',
          media_type: 'image',
          sort_order: -1,
          is_primary: false,
          width: null,
          height: null,
          duration_seconds: null,
          media_url: '/img.jpg',
          preview_url: null,
        },
        {
          id: 'server-1',
          poster_id: 'poster-1',
          media_type: 'image',
          sort_order: 0,
          is_primary: true,
          width: null,
          height: null,
          duration_seconds: null,
          media_url: '/primary.jpg',
          preview_url: null,
        },
      ]);
      const state = useMediaEditState({ posterId: () => 'poster-1', media });
      state.initFromProps();
      expect(state.dirty()).toBe(false);

      dispose();
    });
  });

  it('promotes another item to primary when deleting the current primary', async () => {
    await createRoot(async (dispose) => {
      const [media] = createSignal<PosterMedia[]>([
        {
          id: 'server-1',
          poster_id: 'poster-1',
          media_type: 'image',
          sort_order: 0,
          is_primary: true,
          width: null,
          height: null,
          duration_seconds: null,
          media_url: '/primary.jpg',
          preview_url: null,
        },
        {
          id: 'server-2',
          poster_id: 'poster-1',
          media_type: 'image',
          sort_order: 1,
          is_primary: false,
          width: null,
          height: null,
          duration_seconds: null,
          media_url: '/secondary.jpg',
          preview_url: null,
        },
      ]);
      const state = useMediaEditState({
        posterId: () => 'poster-1',
        media,
      });

      state.initFromProps();
      state.remove('server-1');

      expect(state.items()).toEqual([
        {
          id: 'server-2',
          src: '/secondary.jpg',
          media_type: 'image',
          sort_order: 1,
          is_primary: true,
        },
      ]);

      await state.createCommitFn()();

      expect(deletePosterMediaMock).toHaveBeenCalledWith('poster-1', 'server-1', 'token-123');
      expect(syncPosterMediaMock).toHaveBeenCalledWith(
        'poster-1',
        [{ id: 'server-2', sort_order: 1, is_primary: true }],
        'token-123',
      );

      dispose();
    });
  });
});
