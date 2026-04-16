import {
  type Accessor,
  type Resource,
  createEffect,
  createMemo,
} from 'solid-js';
import type { EventDetail, PosterMedia } from '@/types/event';
import type { UploadMediaItem } from '@/components/UploadModal/types';
import type { MediaItem } from '@/components/MediaEditModal/useMediaEditState';
import { useMediaEditState } from '@/components/MediaEditModal/useMediaEditState';
import { useCropOnAdd } from '@/hooks/useCropOnAdd';
import type { EventPageEditSession } from './useEditSession';
import { mediaItemToUpload } from './eventPageUtils';

/**
 * Inline media-edit state for the event hero. Owns:
 *  - the `useMediaEditState` hook bound to the current poster's media,
 *  - the `useCropOnAdd` crop-dialog pipeline for added files,
 *  - a pre-save hook that flushes pending media to the server,
 *  - the init-on-enter / reset-on-exit edit-mode effect,
 *  - `editPrimaryMedia` (the currently-primary item, or first) and the
 *    `UploadMediaItem[]` projection for the thumbnail gallery.
 */
export function useEventMediaEdit(args: {
  detail: Resource<EventDetail | null>;
  editSession: EventPageEditSession;
  posterMedia: Accessor<PosterMedia[]>;
}) {
  const inlineMedia = useMediaEditState({
    posterId: () => args.detail()?.poster.poster_id ?? '',
    media: args.posterMedia,
  });

  const crop = useCropOnAdd((files) => {
    for (const f of files) inlineMedia.addFile(f);
    args.editSession.markDirty();
  });

  // (Re)init inline media when entering edit mode; reset on exit so the
  // next edit session starts from a clean snapshot.
  createEffect(() => {
    if (args.editSession.isEditing()) {
      inlineMedia.initFromProps();
    } else {
      inlineMedia.reset();
    }
  });

  // Flush pending media uploads as part of `editSession.save()`.
  args.editSession.registerPreSaveHook(async () => {
    if (inlineMedia.dirty()) {
      const commit = inlineMedia.createCommitFn();
      await commit();
    }
  });

  const inlineMediaItems = createMemo<UploadMediaItem[]>(() =>
    inlineMedia.items().map(mediaItemToUpload),
  );

  const editPrimaryMedia = createMemo<MediaItem | null>(() => {
    const items = inlineMedia.items();
    return items.find((m) => m.is_primary) ?? items[0] ?? null;
  });

  return {
    inlineMedia,
    crop,
    inlineMediaItems,
    editPrimaryMedia,
  };
}
