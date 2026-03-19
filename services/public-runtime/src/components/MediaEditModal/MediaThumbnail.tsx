import { Show } from 'solid-js';
import type { MediaItem } from './useMediaEditState';
import { ACCEPTED_TYPES_STRING } from '@/utils/fileValidation';

interface MediaThumbnailProps {
  item: MediaItem;
  isSelected: boolean;
  multipleItems: boolean;
  isSeed?: boolean;
  onSetPrimary: () => void;
  onReplace: (file: File) => void;
  onDelete: () => void;
  onSelect: () => void;
}

export default function MediaThumbnail(props: MediaThumbnailProps) {
  const isVideo = () => props.item.media_type === 'video';

  return (
    <div
      class="media-thumb"
      classList={{
        'media-thumb--primary': props.item.is_primary,
        'media-thumb--selected': props.isSelected,
      }}
      onClick={() => {
        if (!props.isSeed && !props.item.is_primary && props.multipleItems) {
          props.onSetPrimary();
        }
        props.onSelect();
      }}
    >
      <Show when={isVideo()} fallback={
        <img class="media-thumb-img" src={props.item.src} alt="" loading="lazy" />
      }>
        <video class="media-thumb-img" src={props.item.src} preload="metadata" muted playsinline />
      </Show>

      <Show when={props.item.is_primary && props.multipleItems}>
        <span class="media-thumb-badge">PRIMARY</span>
      </Show>

      {/* Desktop hover toolbar — hidden for seed items */}
      <Show when={!props.isSeed}>
      <div class="media-thumb-toolbar" onClick={(e) => e.stopPropagation()}>
        <label class="media-thumb-btn" title="Replace">
          <input
            type="file"
            accept={ACCEPTED_TYPES_STRING}
            style={{ display: 'none' }}
            onClick={(e) => e.stopPropagation()}
            onChange={(e) => {
              const file = e.currentTarget.files?.[0];
              if (file) props.onReplace(file);
              e.currentTarget.value = '';
            }}
          />
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style={{ width: '14px', height: '14px' }}>
            <path d="M21 15v4a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2v-4" />
            <polyline points="17 8 12 3 7 8" />
            <line x1="12" y1="3" x2="12" y2="15" />
          </svg>
          Replace
        </label>
        <button
          type="button"
          class="media-thumb-btn media-thumb-btn--delete"
          title="Delete"
          onClick={(e) => { e.stopPropagation(); props.onDelete(); }}
        >
          <svg viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" style={{ width: '14px', height: '14px' }}>
            <polyline points="3 6 5 6 21 6" />
            <path d="M19 6v14a2 2 0 0 1-2 2H7a2 2 0 0 1-2-2V6m3 0V4a2 2 0 0 1 2-2h4a2 2 0 0 1 2 2v2" />
          </svg>
          Delete
        </button>
      </div>
      </Show>
    </div>
  );
}
