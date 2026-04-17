import { createSignal, createMemo, onCleanup } from 'solid-js';
import type { PosterMedia } from '@localpulse/api-contracts';
import { getAccessToken } from '@/stores/auth';
import { getMediaType } from '@/utils/fileValidation';

let nextLocalId = 0;

/**
 * Prefix for synthetic "poster URL seed" items representing the original poster_url.
 * These are display-only and excluded from server delete/sync operations.
 */
export const POSTER_URL_SEED_PREFIX = 'poster-seed:';

/** Check whether a media ID belongs to a synthetic poster-url seed item. */
export function isSeedId(id: string): boolean {
  return id.startsWith(POSTER_URL_SEED_PREFIX);
}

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
}) {
  const [items, setItems] = createSignal<MediaItem[]>([]);
  const [selectedId, setSelectedId] = createSignal<string | null>(null);

  // Server state at modal-open time
  const originalServerIds = new Set<string>();
  // Pending file uploads keyed by local temp ID
  const pendingFiles = new Map<string, File>();
  // When a local preview replaces a server item, keep the target server ID.
  const replacementTargets = new Map<string, string>();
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
    const previousPendingFiles = new Map(pendingFiles);
    const previousReplacementTargets = new Map(replacementTargets);
    const previousObjectUrls = new Map(objectUrls);

    setItems(media.map(toMediaItem));
    setSelectedId(null);
    pendingFiles.clear();
    replacementTargets.clear();
    originalServerIds.clear();
    objectUrls.clear();

    const retainedObjectUrlIds = new Set<string>();
    media.forEach((m) => {
      if (m.id.startsWith('local-')) {
        const pendingFile = previousPendingFiles.get(m.id);
        const objectUrl = previousObjectUrls.get(m.id);
        if (pendingFile && objectUrl) {
          pendingFiles.set(m.id, pendingFile);
          objectUrls.set(m.id, objectUrl);
          const replacementTarget = previousReplacementTargets.get(m.id);
          if (replacementTarget) {
            replacementTargets.set(m.id, replacementTarget);
          }
          retainedObjectUrlIds.add(m.id);
          return;
        }
      }
      if (!m.id.startsWith('local-') && !isSeedId(m.id)) {
        originalServerIds.add(m.id);
      }
    });

    for (const [id, url] of previousObjectUrls.entries()) {
      if (!retainedObjectUrlIds.has(id)) {
        URL.revokeObjectURL(url);
      }
    }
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
    const current = items().filter((c) => !isSeedId(c.id));
    const orig = props.media().filter((m) => !isSeedId(m.id));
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
    setItems((prev) => {
      const removed = prev.find((m) => m.id === id);
      const remaining = prev.filter((m) => m.id !== id);
      if (!removed || !removed.is_primary || remaining.length === 0) {
        return remaining;
      }
      return remaining.map((item, index) => ({
        ...item,
        is_primary: index === 0,
      }));
    });
    if (selectedId() === id) setSelectedId(null);
    if (pendingFiles.has(id)) {
      pendingFiles.delete(id);
      replacementTargets.delete(id);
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

    setItems((prev) => {
      const prevReal = prev.filter((m) => !isSeedId(m.id));
      const isPrimary = prevReal.length === 0;
      const updated = isPrimary ? prev.map((m) => ({ ...m, is_primary: false })) : prev;
      const nextOrder = prevReal.length > 0
        ? Math.max(...prevReal.map((m) => m.sort_order)) + 1
        : 0;
      return [...updated, {
        id: localId,
        src: previewUrl,
        media_type: mediaType,
        sort_order: nextOrder,
        is_primary: isPrimary,
      }];
    });
  }

  function replaceItem(id: string, file: File) {
    const mediaType = getMediaType(file);
    if (!mediaType) return;

    const existing = items().find((m) => m.id === id);
    if (!existing) return;
    const isSeed = isSeedId(id);
    const replacementTarget = replacementTargets.get(id) ?? (!id.startsWith('local-') && !isSeed ? id : null);

    // Clean up if replacing a pending upload
    if (pendingFiles.has(id)) {
      pendingFiles.delete(id);
      replacementTargets.delete(id);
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
    if (replacementTarget) {
      replacementTargets.set(localId, replacementTarget);
    }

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
    if (selectedId() === id) setSelectedId(localId);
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
    const snapshotReplacementTargets = new Map(replacementTargets);
    const snapshotPosterId = props.posterId();

    return async () => {
      const token = getAccessToken();
      if (!token) throw new Error('Not authenticated');

      const { deletePosterMedia, replacePosterMedia, uploadPosterMedia, syncPosterMedia } =
        await import('@/lib/api/events');

      const resolvedIds = new Map<string, string>();
      const currentIds = new Set(snapshotItems.map((item) => item.id));
      const replacementOriginalIds = new Set(snapshotReplacementTargets.values());

      // 1. Replace existing server items in place so failed uploads do not delete originals.
      const replacementOps = snapshotItems
        .filter((item) => snapshotFiles.has(item.id) && snapshotReplacementTargets.has(item.id))
        .map(async (item) => {
          const targetId = snapshotReplacementTargets.get(item.id)!;
          const response = await replacePosterMedia(snapshotPosterId, targetId, snapshotFiles.get(item.id)!, {
            media_type: item.media_type,
            sort_order: item.sort_order,
            is_primary: item.is_primary,
          }, token);
          resolvedIds.set(item.id, response.id);
        });
      await Promise.all(replacementOps);

      // 2. Delete server items that were explicitly removed (ignore already-missing rows).
      // Seed IDs (poster-seed:*) are never real DB rows — skip them entirely.
      const deleteOps = [...snapshotOriginalIds]
        .filter((origId) => !origId.startsWith('local-') && !isSeedId(origId) && !currentIds.has(origId) && !replacementOriginalIds.has(origId))
        .map((origId) =>
          deletePosterMedia(snapshotPosterId, origId, token).catch((err: unknown) => {
            if ((err as { status?: number })?.status === 404) return;
            throw err;
          }),
        );
      await Promise.all(deleteOps);

      // 3. Upload new additions after deletions have freed capacity.
      const uploadOps = snapshotItems
        .filter((item) => snapshotFiles.has(item.id) && !snapshotReplacementTargets.has(item.id))
        .map(async (item) => {
          const response = await uploadPosterMedia(snapshotPosterId, snapshotFiles.get(item.id)!, {
            media_type: item.media_type,
            sort_order: item.sort_order,
            is_primary: item.is_primary,
          }, token);
          resolvedIds.set(item.id, response.id);
        });
      await Promise.all(uploadOps);

      // 4. Sync the final order/primary against the exact desired snapshot.
      // Exclude seed items — they are not real poster_media rows.
      const syncItems = snapshotItems
        .map((item) => ({
          id: resolvedIds.get(item.id) ?? item.id,
          sort_order: item.sort_order,
          is_primary: item.is_primary,
        }))
        .filter((item) => !isSeedId(item.id));
      // If the seed was the only primary and got filtered out, promote the first real item.
      if (syncItems.length > 0 && !syncItems.some((item) => item.is_primary)) {
        syncItems[0].is_primary = true;
      }
      if (syncItems.length > 0) {
        await syncPosterMedia(snapshotPosterId, syncItems, token);
      }

    };
  }

  function reset() {
    revokeAllUrls();
    pendingFiles.clear();
    replacementTargets.clear();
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
