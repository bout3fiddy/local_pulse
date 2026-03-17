import { createSignal, createMemo, onCleanup } from 'solid-js';
import type { PosterMedia } from '@/types/event';
import { getAccessToken } from '@/stores/auth';
import { getMediaType } from '@/utils/fileValidation';

let nextLocalId = 0;

export interface MediaItem {
  id: string;
  src: string;
  media_type: 'image' | 'video';
  sort_order: number;
  is_primary: boolean;
}

export function useMediaEditState(props: {
  posterId: () => string;
  media: () => PosterMedia[];
  onRefresh: () => void | Promise<void>;
}) {
  const [items, setItems] = createSignal<MediaItem[]>([]);
  const [selectedId, setSelectedId] = createSignal<string | null>(null);

  // Server state at modal-open time
  const originalServerIds = new Set<string>();
  // Pending file uploads keyed by local temp ID
  const pendingFiles = new Map<string, File>();
  // ObjectURLs for cleanup
  const objectUrls = new Map<string, string>();

  function toMediaItem(m: PosterMedia): MediaItem {
    return {
      id: m.id,
      src: m.media_url || m.preview_url || '',
      media_type: (m.media_type as 'image' | 'video') ?? 'image',
      sort_order: m.sort_order,
      is_primary: m.is_primary,
    };
  }

  function initFromProps() {
    const media = props.media();
    setItems(media.map(toMediaItem));
    setSelectedId(null);
    revokeAllUrls();
    pendingFiles.clear();
    originalServerIds.clear();
    media.forEach((m) => originalServerIds.add(m.id));
    setInitialized(true);
  }

  function revokeAllUrls() {
    for (const url of objectUrls.values()) URL.revokeObjectURL(url);
    objectUrls.clear();
  }

  // Track whether state has been initialized (modal opened at least once)
  const [initialized, setInitialized] = createSignal(false);

  const dirty = createMemo(() => {
    if (!initialized()) return false;
    const current = items();
    const orig = props.media();
    if (current.length !== orig.length) return true;
    for (const m of orig) {
      if (!current.some((c) => c.id === m.id)) return true;
    }
    for (const c of current) {
      if (!originalServerIds.has(c.id)) return true;
      const o = orig.find((m) => m.id === c.id);
      if (o && o.is_primary !== c.is_primary) return true;
    }
    return false;
  });

  function remove(id: string) {
    setItems((prev) => prev.filter((m) => m.id !== id));
    if (selectedId() === id) setSelectedId(null);
    if (pendingFiles.has(id)) {
      pendingFiles.delete(id);
      const url = objectUrls.get(id);
      if (url) {
        URL.revokeObjectURL(url);
        objectUrls.delete(id);
      }
    }
  }

  function addFile(file: File) {
    const mediaType = getMediaType(file);
    if (!mediaType) return;

    const localId = `local-${++nextLocalId}-${Date.now()}`;
    const previewUrl = URL.createObjectURL(file);
    objectUrls.set(localId, previewUrl);
    pendingFiles.set(localId, file);

    setItems((prev) => [
      ...prev,
      {
        id: localId,
        src: previewUrl,
        media_type: mediaType,
        sort_order: prev.length,
        is_primary: prev.length === 0,
      },
    ]);
  }

  function replaceItem(id: string, file: File) {
    const mediaType = getMediaType(file);
    if (!mediaType) return;

    const existing = items().find((m) => m.id === id);
    if (!existing) return;

    // Clean up if replacing a pending upload
    if (pendingFiles.has(id)) {
      pendingFiles.delete(id);
      const url = objectUrls.get(id);
      if (url) {
        URL.revokeObjectURL(url);
        objectUrls.delete(id);
      }
    }

    const localId = `local-${++nextLocalId}-${Date.now()}`;
    const previewUrl = URL.createObjectURL(file);
    objectUrls.set(localId, previewUrl);
    pendingFiles.set(localId, file);

    setItems((prev) =>
      prev.map((m) =>
        m.id === id
          ? {
              id: localId,
              src: previewUrl,
              media_type: mediaType,
              sort_order: existing.sort_order,
              is_primary: existing.is_primary,
            }
          : m,
      ),
    );
  }

  function setPrimary(id: string) {
    setItems((prev) => prev.map((m) => ({ ...m, is_primary: m.id === id })));
  }

  /**
   * Snapshot the current state into a standalone commit function.
   * The returned async function captures all data it needs — items, files,
   * original IDs — so it works even if the modal state is reset afterwards.
   */
  function createCommitFn(): () => Promise<void> {
    const snapshotItems = [...items()];
    const snapshotOriginalIds = new Set(originalServerIds);
    const snapshotFiles = new Map(pendingFiles);
    const snapshotPosterId = props.posterId();

    return async () => {
      const token = getAccessToken();
      if (!token) throw new Error('Not authenticated');

      const { deletePosterMedia, uploadPosterMedia, syncPosterMedia } =
        await import('@/lib/api/events');

      // 1. Delete server items that were removed or replaced (skip local-* IDs, ignore 404s)
      const currentIds = new Set(snapshotItems.map((i) => i.id));
      const deleteOps = [...snapshotOriginalIds]
        .filter((origId) => !origId.startsWith('local-') && !currentIds.has(origId))
        .map((origId) =>
          deletePosterMedia(snapshotPosterId, origId, token).catch((err: unknown) => {
            if ((err as { status?: number })?.status === 404) return;
            throw err;
          }),
        );
      await Promise.all(deleteOps);

      // 2. Upload new files
      const uploadOps = snapshotItems
        .filter((item) => snapshotFiles.has(item.id))
        .map((item) =>
          uploadPosterMedia(snapshotPosterId, snapshotFiles.get(item.id)!, {
            media_type: item.media_type,
            sort_order: item.sort_order,
            is_primary: item.is_primary,
          }, token),
        );
      await Promise.all(uploadOps);

      // 3. Refresh to pick up server-assigned IDs
      await props.onRefresh();

      // 4. Sync primary for surviving server items if changed
      const desiredPrimary = snapshotItems.find((i) => i.is_primary);
      if (desiredPrimary && snapshotOriginalIds.has(desiredPrimary.id)) {
        const refreshed = props.media();
        const serverPrimary = refreshed.find((m) => m.is_primary);
        if (!serverPrimary || serverPrimary.id !== desiredPrimary.id) {
          const syncList = refreshed.map((m) => ({
            id: m.id,
            sort_order: m.sort_order,
            is_primary: m.id === desiredPrimary.id,
          }));
          await syncPosterMedia(snapshotPosterId, syncList, token);
          await props.onRefresh();
        }
      }
    };
  }

  function reset() {
    revokeAllUrls();
    pendingFiles.clear();
    originalServerIds.clear();
    setItems([]);
    setSelectedId(null);
    setInitialized(false);
  }

  onCleanup(revokeAllUrls);

  return {
    items,
    selectedId,
    setSelectedId,
    dirty,
    remove,
    addFile,
    replaceItem,
    setPrimary,
    createCommitFn,
    reset,
    initFromProps,
  };
}
