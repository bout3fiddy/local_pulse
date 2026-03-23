import { createSignal, Show } from 'solid-js';
import { Button } from '@/components/ui';
import {
  ACCEPTED_TYPES_STRING,
  MAX_IMAGE_FILE_SIZE_MB,
  MAX_MEDIA_FILES,
  MAX_VIDEO_FILE_SIZE_MB,
} from '@/utils/fileValidation';

interface DropZoneProps {
  onAddFiles: (files: File[]) => void;
  hasMedia: boolean;
}

function DropZone(props: DropZoneProps) {
  const [isDragging, setIsDragging] = createSignal(false);
  let fileInputRef: HTMLInputElement | undefined;

  const handleDrop = (e: DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    const files = Array.from(e.dataTransfer?.files ?? []);
    if (files.length > 0) props.onAddFiles(files);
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
    if (files.length > 0) props.onAddFiles(files);
    input.value = '';
  };

  const openFilePicker = () => fileInputRef?.click();

  const handleKeyDown = (e: KeyboardEvent) => {
    if (e.key === 'Enter' || e.key === ' ') {
      e.preventDefault();
      openFilePicker();
    }
  };

  return (
    <>
      <input
        ref={fileInputRef}
        type="file"
        accept={ACCEPTED_TYPES_STRING}
        multiple
        class="hidden"
        aria-label="Upload poster media"
        onChange={handleInputChange}
      />

      <Show when={!props.hasMedia}>
        <div
          role="button"
          tabIndex={0}
          aria-label="Drop poster media here or click to browse"
          class="flex flex-col items-center justify-center rounded-[12px] border-2 border-dashed py-12 px-6 gap-4 cursor-pointer transition-colors focus-visible:outline-2 focus-visible:outline-[var(--color-focus-ring)] focus-visible:outline-offset-2"
          classList={{
            'border-[var(--color-accent-cyan)] bg-[var(--color-accent-cyan-10)]': isDragging(),
            'border-[#1F181429] bg-[#1F181405] hover:border-[#1F181452]': !isDragging(),
          }}
          onDrop={handleDrop}
          onDragOver={handleDragOver}
          onDragLeave={handleDragLeave}
          onClick={openFilePicker}
          onKeyDown={handleKeyDown}
        >
          <svg class="size-6 text-[#857A70]" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
            <path d="M3 16.5v2.25A2.25 2.25 0 0 0 5.25 21h13.5A2.25 2.25 0 0 0 21 18.75V16.5m-13.5-9L12 3m0 0 4.5 4.5M12 3v13.5" />
          </svg>

          <div class="text-center">
            <p class="text-[16px] font-semibold leading-[130%] text-[#1F1814] font-sans">
              Drop your poster media here
            </p>
            <p class="text-[11px] leading-[16px] font-mono text-[#857A70] mt-1">
              or click to browse
            </p>
          </div>

          <p class="text-[11px] leading-[16px] font-mono text-[#857A70]">
            JPG, PNG, WebP up to {MAX_IMAGE_FILE_SIZE_MB}MB · MP4 up to {MAX_VIDEO_FILE_SIZE_MB}MB · {MAX_MEDIA_FILES} files max
          </p>

          <Button
            variant="primary"
            size="sm"
            onClick={(e) => {
              e.stopPropagation();
              openFilePicker();
            }}
          >
            Browse Files
          </Button>
        </div>
      </Show>
    </>
  );
}

export default DropZone;
