import { createSignal } from 'solid-js';
import {
  ACCEPTED_TYPES_STRING,
  MAX_MEDIA_FILES,
  validateMediaFile,
  validateMediaSelection,
} from '@/utils/fileValidation';
import { showError } from '@/lib/toast/runtime';

interface MediaDropZoneProps {
  existingMediaCount: number;
  existingVideoCount: number;
  onFiles: (files: File[]) => void;
}

export default function MediaDropZone(props: MediaDropZoneProps) {
  const [isDragging, setIsDragging] = createSignal(false);
  let inputRef: HTMLInputElement | undefined;

  const processFiles = (files: FileList | null) => {
    if (!files || files.length === 0) return;
    const valid: File[] = [];
    for (const file of Array.from(files)) {
      const err = validateMediaFile(file);
      if (err) {
        showError(err);
      } else {
        valid.push(file);
      }
    }
    if (valid.length === 0) return;
    const selectionError = validateMediaSelection(
      valid,
      props.existingMediaCount,
      props.existingVideoCount,
    );
    if (selectionError) {
      showError(selectionError);
      return;
    }
    props.onFiles(valid);
  };

  const handleDrop = (e: DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
    processFiles(e.dataTransfer?.files ?? null);
  };

  const handleDragOver = (e: DragEvent) => {
    e.preventDefault();
    setIsDragging(true);
  };

  const handleDragLeave = (e: DragEvent) => {
    e.preventDefault();
    setIsDragging(false);
  };

  return (
    <label
      class="media-dropzone"
      classList={{ 'media-dropzone--active': isDragging() }}
      onDrop={handleDrop}
      onDragOver={handleDragOver}
      onDragLeave={handleDragLeave}
    >
      <input
        ref={inputRef}
        type="file"
        accept={ACCEPTED_TYPES_STRING}
        multiple
        style={{ display: 'none' }}
        onChange={(e) => {
          processFiles(e.currentTarget.files);
          e.currentTarget.value = '';
        }}
      />
      <svg class="media-dropzone-icon" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.5" stroke-linecap="round" stroke-linejoin="round">
        <rect x="3" y="3" width="18" height="18" rx="2" ry="2" />
        <circle cx="8.5" cy="8.5" r="1.5" />
        <polyline points="21 15 16 10 5 21" />
      </svg>
      <span class="media-dropzone-label">Drop images here or click to add</span>
      <span class="media-dropzone-hint">JPG, PNG, WebP, or MP4 &middot; max {MAX_MEDIA_FILES} files</span>
    </label>
  );
}
