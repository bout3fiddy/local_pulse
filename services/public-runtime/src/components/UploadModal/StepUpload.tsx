import { createSignal, For, Show } from 'solid-js';
import type { StepProps } from './types';
import { Button, ErrorMessage } from '@/components/ui';
import StepNavigation from './StepNavigation';
import {
  ACCEPTED_TYPES_STRING,
  MAX_IMAGE_FILE_SIZE_MB,
  MAX_MEDIA_FILES,
  MAX_VIDEO_FILE_SIZE_MB,
  MAX_VIDEO_FILES,
} from '@/utils/fileValidation';

interface StepUploadProps extends StepProps {
  onAddMedia: (files: File[]) => void;
  onSetPrimaryMedia: (mediaId: string) => void;
  onRemoveMedia: (mediaId: string) => void;
  onMoveMedia: (mediaId: string, direction: 'backward' | 'forward') => void;
  onCancel?: () => void;
}

function StepUpload(props: StepUploadProps) {
  const [isDragging, setIsDragging] = createSignal(false);

  const handleDrop = (e: DragEvent) => {
    e.preventDefault();
    setIsDragging(false);

    const files = Array.from(e.dataTransfer?.files ?? []);
    if (files.length > 0) {
      props.onAddMedia(files);
    }
  };

  const handleDragOver = (e: DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
  };

  const handleInputChange = (e: Event) => {
    const input = e.target as HTMLInputElement;
    const files = Array.from(input.files ?? []);
    if (files.length > 0) {
      props.onAddMedia(files);
    }
    input.value = '';
  };

  const canProceed = () => props.state.media.length > 0;

  return (
    <div class="p-6">
      <input
        type="file"
        id="poster-upload"
        accept={ACCEPTED_TYPES_STRING}
        multiple
        class="hidden"
        onChange={handleInputChange}
      />

      <label
        for="poster-upload"
        class={`block cursor-pointer border-2 border-dashed rounded p-6 text-center transition-all ${
          isDragging()
            ? 'border-accent-blue bg-accent-blue/10'
            : props.state.media.length > 0
            ? 'border-accent-green bg-accent-green/5'
            : 'border-fg-tertiary hover:border-accent-blue hover:bg-accent-blue/5'
        }`}
        onDrop={handleDrop}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
      >
        <Show
          when={props.state.media.length > 0}
          fallback={
            <div class="space-y-4">
              <div class="mx-auto size-16 border-2 border-fg-tertiary flex items-center justify-center">
                <svg class="size-8 text-fg-tertiary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
                </svg>
              </div>
              <div>
                <p class="font-mono text-fg-primary font-bold">
                  Drop your poster media here
                </p>
                <p class="font-mono text-sm text-fg-tertiary mt-1">
                  or click to browse
                </p>
              </div>
              <p class="font-mono text-xs text-fg-tertiary">
                JPG, PNG, WebP up to {MAX_IMAGE_FILE_SIZE_MB}MB · MP4 up to {MAX_VIDEO_FILE_SIZE_MB}MB
              </p>
              <p class="font-mono text-xs text-fg-tertiary">
                {MAX_MEDIA_FILES} files total, {MAX_VIDEO_FILES} video max
              </p>
            </div>
          }
        >
          <div class="space-y-4">
            <div class="grid grid-cols-3 gap-3">
              <For each={props.state.media}>
                {(media, index) => (
                  <div class="relative group border border-border bg-bg-tertiary rounded overflow-hidden">
                    <Show
                      when={media.mediaType === 'image'}
                      fallback={
                        <video
                          src={media.previewUrl ?? undefined}
                          class="h-24 w-full object-cover"
                          muted
                          playsinline
                          preload="metadata"
                        />
                      }
                    >
                      <img
                        src={media.previewUrl ?? ''}
                        alt={media.file?.name || 'Poster media'}
                        class="h-24 w-full object-cover"
                      />
                    </Show>

                    <Show when={media.isPrimary}>
                      <span class="absolute top-2 left-2 rounded bg-bg-primary/80 px-2 py-0.5 text-[10px] font-mono uppercase text-fg-primary">
                        Primary
                      </span>
                    </Show>

                    <button
                      type="button"
                      class="absolute top-2 right-2 rounded bg-bg-primary/80 p-1 text-xs text-fg-primary hover:bg-bg-primary"
                      onClick={(e) => {
                        e.preventDefault();
                        props.onRemoveMedia(media.id);
                      }}
                      aria-label="Remove media"
                    >
                      ✕
                    </button>

                    <button
                      type="button"
                      class="absolute bottom-2 right-2 rounded bg-bg-primary/80 px-2 py-0.5 text-[10px] font-mono uppercase text-fg-primary hover:bg-bg-primary"
                      onClick={(e) => {
                        e.preventDefault();
                        props.onSetPrimaryMedia(media.id);
                      }}
                      disabled={media.isPrimary}
                    >
                      {media.isPrimary ? 'Primary' : 'Set primary'}
                    </button>

                    <div class="absolute bottom-2 left-2 flex gap-1">
                      <button
                        type="button"
                        class="rounded bg-bg-primary/80 p-1 text-xs text-fg-primary hover:bg-bg-primary disabled:opacity-50 disabled:cursor-not-allowed"
                        onClick={(e) => {
                          e.preventDefault();
                          e.stopPropagation();
                          props.onMoveMedia(media.id, 'backward');
                        }}
                        aria-label="Move media left"
                        disabled={index() === 0}
                      >
                        <svg class="size-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M15 19l-7-7 7-7" />
                        </svg>
                      </button>
                      <button
                        type="button"
                        class="rounded bg-bg-primary/80 p-1 text-xs text-fg-primary hover:bg-bg-primary disabled:opacity-50 disabled:cursor-not-allowed"
                        onClick={(e) => {
                          e.preventDefault();
                          e.stopPropagation();
                          props.onMoveMedia(media.id, 'forward');
                        }}
                        aria-label="Move media right"
                        disabled={index() === props.state.media.length - 1}
                      >
                        <svg class="size-3" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M9 5l7 7-7 7" />
                        </svg>
                      </button>
                    </div>
                  </div>
                )}
              </For>
            </div>
            <p class="font-mono text-xs text-fg-tertiary">
              Click or drag to add more (up to {MAX_MEDIA_FILES} total)
            </p>
          </div>
        </Show>
      </label>

      <ErrorMessage message={props.state.error} class="mt-4" />

      <StepNavigation
        showBack={false}
        onNext={props.onNext}
        nextDisabled={!canProceed()}
        extraButtons={
          <Button variant="secondary" onClick={props.onCancel ?? props.onClose}>
            Cancel
          </Button>
        }
      />
    </div>
  );
}

export default StepUpload;
