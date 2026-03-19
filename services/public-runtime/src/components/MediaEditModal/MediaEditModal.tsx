import { Show, For, createEffect, on } from 'solid-js';
import type { PosterMedia } from '@/types/event';
import ModalShell from '@/components/ui/ModalShell';
import { MODAL_SURFACE_MD_SCROLLABLE, ModalHeader } from '@/components/ui/modalPrimitives';
import {
  MAX_MEDIA_FILES,
  ACCEPTED_TYPES_STRING,
  validateMediaFile,
  validateMediaSelection,
} from '@/utils/fileValidation';
import { showError } from '@/lib/toast/runtime';
import { useMediaEditState, isSeedId } from './useMediaEditState';
import MediaDropZone from './MediaDropZone';
import MediaThumbnail from './MediaThumbnail';

interface MediaEditModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  posterId: string;
  media: PosterMedia[];
  onMediaDirty: () => void;
  registerCommit: (commit: () => Promise<void>) => void;
  onStagePreview: (items: PosterMedia[]) => void;
  onClearPreview: () => void;
}

export default function MediaEditModal(props: MediaEditModalProps) {
  const state = useMediaEditState({
    posterId: () => props.posterId,
    media: () => props.media,
  });

  // Track whether we closed via Done (preserve state) vs Cancel (reset state)
  let closedViaDone = false;

  // Sync local state when the modal opens
  createEffect(on(() => props.open, (open) => {
    if (open) {
      closedViaDone = false;
      state.initFromProps();
    }
  }, { defer: false }));

  /** Convert local MediaItems to PosterMedia-compatible objects for the gallery preview. */
  const itemsAsPreview = (): PosterMedia[] =>
    state.items().map((item) => ({
        id: item.id,
        poster_id: props.posterId,
        media_type: item.media_type,
        sort_order: item.sort_order,
        is_primary: item.is_primary,
        width: null,
        height: null,
        duration_seconds: null,
        media_url: item.src,
        preview_url: null,
      }));

  const nonSeedItems = () => state.items().filter((m) => !isSeedId(m.id));
  const currentVideoCount = () => nonSeedItems().filter((item) => item.media_type === 'video').length;

  const handleFiles = (files: File[]) => {
    const valid: File[] = [];
    for (const file of files) {
      const err = validateMediaFile(file);
      if (err) {
        showError(err);
      } else {
        valid.push(file);
      }
    }
    if (valid.length === 0) return;
    const selectionError = validateMediaSelection(valid, nonSeedItems().length, currentVideoCount());
    if (selectionError) {
      showError(selectionError);
      return;
    }
    valid.forEach((file) => state.addFile(file));
  };

  const handleDone = () => {
    if (state.dirty()) {
      props.registerCommit(state.createCommitFn());
      props.onMediaDirty();
      // Stage the current items as a preview so the poster gallery updates immediately
      props.onStagePreview(itemsAsPreview());
    }
    closedViaDone = true;
    props.onOpenChange(false);
  };

  const handleCancel = () => {
    state.reset();
    props.onClearPreview();
    props.onOpenChange(false);
  };

  return (
    <ModalShell
      open={props.open}
      onOpenChange={(open) => {
        if (!open && !closedViaDone) {
          state.reset();
        }
        props.onOpenChange(open);
      }}
      contentClass={MODAL_SURFACE_MD_SCROLLABLE}
    >
      <div class="media-edit-modal">
        <ModalHeader
          title="Edit media"
          onClose={handleCancel}
          class="media-edit-header"
        />

        <div class="media-edit-body">
          <Show when={state.items().length > 0} fallback={
            <MediaDropZone
              existingMediaCount={state.items().length}
              existingVideoCount={currentVideoCount()}
              onFiles={handleFiles}
            />
          }>
            <div class="media-edit-grid">
              <For each={state.items()}>
                {(item) => (
                  <MediaThumbnail
                    item={item}
                    isSelected={state.selectedId() === item.id}
                    multipleItems={state.items().length > 1}
                    isSeed={isSeedId(item.id)}
                    onSetPrimary={() => state.setPrimary(item.id)}
                    onReplace={(file) => state.replaceItem(item.id, file)}
                    onDelete={() => state.remove(item.id)}
                    onSelect={() => state.setSelectedId(item.id)}
                  />
                )}
              </For>
            </div>

            {/* Add media button */}
            <Show when={nonSeedItems().length < MAX_MEDIA_FILES}>
              <label class="media-edit-add">
                <input
                  type="file"
                  accept={ACCEPTED_TYPES_STRING}
                  style={{ display: 'none' }}
                  onChange={(e) => {
                    const file = e.currentTarget.files?.[0];
                    if (file) handleFiles([file]);
                    e.currentTarget.value = '';
                  }}
                />
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style={{ width: '14px', height: '14px' }}>
                  <line x1="12" y1="5" x2="12" y2="19" />
                  <line x1="5" y1="12" x2="19" y2="12" />
                </svg>
                <span>Add media</span>
                <span class="media-edit-counter">{nonSeedItems().length} / {MAX_MEDIA_FILES}</span>
              </label>
            </Show>
          </Show>

          {/* Mobile persistent toolbar — hidden when a seed item is selected */}
          <Show when={state.selectedId() && !isSeedId(state.selectedId()!)}>
            <div class="media-edit-mobile-toolbar">
              <label class="media-edit-mobile-btn">
                <input
                  type="file"
                  accept={ACCEPTED_TYPES_STRING}
                  style={{ display: 'none' }}
                  onChange={(e) => {
                    const file = e.currentTarget.files?.[0];
                    const id = state.selectedId();
                    if (file && id) state.replaceItem(id, file);
                    e.currentTarget.value = '';
                  }}
                />
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style={{ width: '16px', height: '16px' }}>
                  <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
                  <polyline points="17 8 12 3 7 8" />
                  <line x1="12" y1="3" x2="12" y2="15" />
                </svg>
                Replace
              </label>
              <button
                type="button"
                class="media-edit-mobile-btn media-edit-mobile-btn--delete"
                onClick={() => {
                  const id = state.selectedId();
                  if (id) state.remove(id);
                }}
              >
                <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style={{ width: '16px', height: '16px' }}>
                  <polyline points="3 6 5 6 21 6" />
                  <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
                </svg>
                Delete
              </button>
            </div>
          </Show>
        </div>

        {/* Footer */}
        <div class="media-edit-footer">
          <button
            type="button"
            class="media-edit-cancel"
            onClick={handleCancel}
          >
            Cancel
          </button>
          <button
            type="button"
            class="media-edit-save"
            onClick={handleDone}
          >
            Done
          </button>
        </div>
      </div>
    </ModalShell>
  );
}
