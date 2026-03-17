import { createRoot, createSignal } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { PosterMedia } from '@/types/event';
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
      const onRefresh = vi.fn().mockResolvedValue(undefined);
      const state = useMediaEditState({
        posterId: () => 'poster-1',
        media,
        onRefresh,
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
      expect(onRefresh).toHaveBeenCalledTimes(1);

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
      const onRefresh = vi.fn().mockResolvedValue(undefined);
      const state = useMediaEditState({
        posterId: () => 'poster-1',
        media,
        onRefresh,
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
      expect(onRefresh).toHaveBeenCalledTimes(1);

      dispose();
    });
  });
});
