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
          class="grid gap-3"
          style={`grid-template-columns: repeat(${Math.min(props.media.length + (props.media.length < MAX_MEDIA_FILES ? 1 : 0), MAX_MEDIA_FILES)}, 1fr);`}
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
                class="relative aspect-[3/4] rounded-lg overflow-hidden border-2 border-[#1F181414] cursor-pointer group focus-visible:outline-2 focus-visible:outline-[var(--color-focus-ring)] focus-visible:outline-offset-2"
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
                  <span class="absolute top-2 left-2 rounded px-2 py-[3px] bg-[#1F181499] text-white font-mono text-[10px] font-semibold uppercase tracking-[0.04em]">
                    Primary
                  </span>
                </Show>

                <Button
                  variant="icon"
                  size="icon-sm"
                  class="!absolute !top-2 !right-2 !size-[18px] !rounded-full !bg-[#1F181466] !text-white hover:!bg-[#1F181499]"
                  onClick={(e) => {
                    e.stopPropagation();
                    props.onRemove(media.id);
                  }}
                  aria-label="Remove media"
                >
                  <svg class="size-[10px]" viewBox="0 0 10 10" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round">
                    <line x1="2" y1="2" x2="8" y2="8" />
                    <line x1="8" y1="2" x2="2" y2="8" />
                  </svg>
                </Button>

                {/* Visible on hover and focus-within for keyboard access */}
                <div class="absolute bottom-2 left-2 flex gap-1 opacity-0 group-hover:opacity-100 group-focus-within:opacity-100 transition-opacity">
                  <Show when={props.onCrop && media.mediaType === 'image'}>
                    <Button
                      variant="icon"
                      size="icon-sm"
                      class="!size-7 !rounded !bg-white/90 hover:!bg-white"
                      onClick={(e) => {
                        e.stopPropagation();
                        props.onCrop?.(media.id);
                      }}
                      aria-label="Crop image"
                    >
                      <svg class="size-[14px] text-[#1F1814]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round">
                        <path d="M6 2v4h12v12h4" />
                        <path d="M18 22v-4H6V6H2" />
                      </svg>
                    </Button>
                  </Show>
                  <Button
                    variant="icon"
                    size="icon-sm"
                    class="!size-7 !rounded !bg-white/90 hover:!bg-white"
                    onClick={(e) => {
                      e.stopPropagation();
                      triggerReplace(media.id);
                    }}
                    aria-label="Replace media"
                  >
                    <svg class="size-[14px] text-[#1F1814]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
                      <path d="M3 16.5v2.25A2.25 2.25 0 0 0 5.25 21h13.5A2.25 2.25 0 0 0 21 18.75V16.5m-13.5-9L12 3m0 0 4.5 4.5M12 3v13.5" />
                    </svg>
                  </Button>
                  <Button
                    variant="icon"
                    size="icon-sm"
                    class="!size-7 !rounded !bg-white/90 hover:!bg-white !text-[var(--color-accent-red)]"
                    onClick={(e) => {
                      e.stopPropagation();
                      props.onRemove(media.id);
                    }}
                    aria-label="Delete media"
                  >
                    <svg class="size-[14px]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round">
                      <polyline points="3,6 5,6 21,6" />
                      <path d="M19 6v14a2 2 0 01-2 2H7a2 2 0 01-2-2V6m3 0V4a2 2 0 012-2h4a2 2 0 012 2v2" />
                    </svg>
                  </Button>
                </div>
              </div>
            )}
          </For>

          <Show when={canAddMore()}>
            <Button
              variant="ghost"
              class="!aspect-[3/4] !w-full !rounded-lg !border-2 !border-dashed !border-[#1F181429] !flex !flex-col !items-center !justify-center !gap-1 !text-[#857A70] hover:!border-[#1F181452]"
              onClick={() => addInputRef?.click()}
              aria-label="Add more media"
            >
              <span class="text-2xl leading-none">+</span>
              <span class="font-mono text-[10px] uppercase">Add more</span>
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
