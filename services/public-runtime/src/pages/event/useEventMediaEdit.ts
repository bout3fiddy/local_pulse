import {
  type Accessor,
  type Resource,
  createEffect,
  createMemo,
} from 'solid-js';
import type { EventDetail, PosterMedia } from '@localpulse/api-contracts';
import type { UploadMediaItem } from '@/components/UploadModal/types';
import type { MediaItem } from '@/components/MediaEditModal/useMediaEditState';
import { useMediaEditState } from '@/components/MediaEditModal/useMediaEditState';
import { useCropOnAdd } from '@/hooks/useCropOnAdd';
import type { EventPageEditSession } from './useEditSession';
import { mediaItemToUpload } from './eventPageUtils';

/**
 * Inline media-edit state for the event hero. The `markDirty`-wrapped
 * `setPrimary`, `remove`, and `replace` callbacks are exposed alongside
 * the underlying hook so call sites don't have to re-implement the
 * "mutate + mark the edit session dirty" pairing.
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

  createEffect(() => {
    if (args.editSession.isEditing()) {
      inlineMedia.initFromProps();
    } else {
      inlineMedia.reset();
    }
  });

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

  const setPrimary = (id: string) => {
    inlineMedia.setPrimary(id);
    args.editSession.markDirty();
  };
  const remove = (id: string) => {
    inlineMedia.remove(id);
    args.editSession.markDirty();
  };
  const replace = (id: string, file: File) => {
    inlineMedia.replaceItem(id, file);
    args.editSession.markDirty();
  };

  return {
    inlineMedia,
    crop,
    inlineMediaItems,
    editPrimaryMedia,
    setPrimary,
    remove,
    replace,
  };
}
