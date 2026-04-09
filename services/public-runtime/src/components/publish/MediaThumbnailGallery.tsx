import { createSignal, For, Show } from 'solid-js';
import type { UploadMediaItem } from '@/components/UploadModal/types';
import { Button } from '@/components/ui';
import { ACCEPTED_TYPES_STRING, MAX_MEDIA_FILES } from '@/utils/fileValidation';

interface MediaThumbnailGalleryProps {
  media: UploadMediaItem[];
  onSetPrimary: (mediaId: string) => void;
  onRemove: (mediaId: string) => void;
  onAddFiles: (files: File[]) => void;
  onReplace: (mediaId: string, file: File) => void;
  onCrop?: (mediaId: string) => void;
}

function MediaThumbnailGallery(props: MediaThumbnailGalleryProps) {
  const [replaceTargetId, setReplaceTargetId] = createSignal<string | null>(null);
  let addInputRef: HTMLInputElement | undefined;
  let replaceInputRef: HTMLInputElement | undefined;

  const handleAddInputChange = (e: Event) => {
    const input = e.target as HTMLInputElement;
    const files = Array.from(input.files ?? []);
    if (files.length > 0) props.onAddFiles(files);
    input.value = '';
  };

  const handleReplaceInputChange = (e: Event) => {
    const input = e.target as HTMLInputElement;
    const file = input.files?.[0];
    const targetId = replaceTargetId();
    if (file && targetId) props.onReplace(targetId, file);
    input.value = '';
    setReplaceTargetId(null);
  };

  const triggerReplace = (mediaId: string) => {
    setReplaceTargetId(mediaId);
    replaceInputRef?.click();
  };

  const canAddMore = () => props.media.length < MAX_MEDIA_FILES;
  const showPrimaryBadge = () => props.media.length > 1;

  return (
    <Show when={props.media.length > 0}>
      <div class="flex flex-col gap-4">
        <input
          ref={addInputRef}
          type="file"
          accept={ACCEPTED_TYPES_STRING}
          multiple
          class="hidden"
          aria-label="Add more media"
          onChange={handleAddInputChange}
        />
        <input
          ref={replaceInputRef}
          type="file"
          accept={ACCEPTED_TYPES_STRING}
          class="hidden"
          aria-label="Replace media"
          onChange={handleReplaceInputChange}
        />

        <div
          class="flex gap-2 flex-wrap"
          role="listbox"
          aria-label="Uploaded media"
        >
          <For each={props.media}>
            {(media) => (
              <div
                role="option"
                tabIndex={0}
                aria-selected={media.isPrimary}
                aria-label={`${media.isPrimary ? 'Primary ' : ''}media ${media.file?.name ?? 'file'}`}
                class="relative w-[80px] h-[100px] rounded-[12px] overflow-hidden border-2 border-[#1F181414] cursor-pointer group focus-visible:outline-2 focus-visible:outline-[var(--color-focus-ring)] focus-visible:outline-offset-2"
                classList={{
                  'border-[var(--color-action-primary)]': media.isPrimary && showPrimaryBadge(),
                }}
                onClick={() => props.onSetPrimary(media.id)}
                onKeyDown={(e) => {
                  if (e.key === 'Enter' || e.key === ' ') {
                    e.preventDefault();
                    props.onSetPrimary(media.id);
                  }
                }}
              >
                <Show
                  when={media.mediaType === 'image'}
                  fallback={
                    <video
                      src={media.previewUrl ?? undefined}
                      class="size-full object-cover"
                      muted
                      playsinline
                      preload="metadata"
                    />
                  }
                >
                  <img
                    src={media.previewUrl ?? ''}
                    alt="Poster media"
                    class="size-full object-cover"
                  />
                </Show>

                <Show when={media.isPrimary && showPrimaryBadge()}>
                  <span class="absolute top-1 left-1 rounded px-1 py-[1px] bg-[#1F181499] text-white font-mono text-[7px] font-semibold uppercase tracking-[0.04em]">
                    Primary
                  </span>
                </Show>

                <Button
                  variant="icon"
                  size="icon-sm"
                  class="!absolute !top-1 !right-1 !size-[14px] !rounded-full !bg-[#1F181466] !text-white hover:!bg-[#1F181499]"
                  onClick={(e) => {
                    e.stopPropagation();
                    props.onRemove(media.id);
                  }}
                  aria-label="Remove media"
                >
                  <svg class="size-[8px]" viewBox="0 0 10 10" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
                    <line x1="2" y1="2" x2="8" y2="8" />
                    <line x1="8" y1="2" x2="2" y2="8" />
                  </svg>
                </Button>

              </div>
            )}
          </For>

          <Show when={canAddMore()}>
            <Button
              variant="ghost"
              class="!w-[80px] !h-[100px] !rounded-[12px] !border-2 !border-dashed !border-[#1F181429] !flex !flex-col !items-center !justify-center !gap-0.5 !text-[#857A70] hover:!border-[#1F181452]"
              onClick={() => addInputRef?.click()}
              aria-label="Add more media"
            >
              <span class="text-lg leading-none">+</span>
              <span class="font-mono text-[8px] uppercase">Add more</span>
            </Button>
          </Show>
        </div>

        <p class="text-[11px] leading-[16px] font-mono text-[#B8ADA3]">
          {props.media.length} of {MAX_MEDIA_FILES} files · Click thumbnail to set as primary
        </p>
      </div>
    </Show>
  );
}

export default MediaThumbnailGallery;
