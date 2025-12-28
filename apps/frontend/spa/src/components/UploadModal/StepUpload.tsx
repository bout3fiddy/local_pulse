import { createSignal } from 'solid-js';
import type { StepProps } from './types';
import { Button, ErrorMessage } from '@/components/ui';
import StepNavigation from './StepNavigation';

const ACCEPTED_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
const MAX_SIZE_MB = 10;
const MAX_SIZE_BYTES = MAX_SIZE_MB * 1024 * 1024;

function StepUpload(props: StepProps) {
  const [isDragging, setIsDragging] = createSignal(false);
  const [error, setError] = createSignal<string | null>(null);

  const validateFile = (file: File): string | null => {
    if (!ACCEPTED_TYPES.includes(file.type)) {
      return 'Invalid file type. Please upload a JPG, PNG, or WebP image.';
    }
    if (file.size > MAX_SIZE_BYTES) {
      return `File too large. Maximum size is ${MAX_SIZE_MB}MB.`;
    }
    return null;
  };

  const handleFile = (file: File) => {
    const validationError = validateFile(file);
    if (validationError) {
      setError(validationError);
      return;
    }

    setError(null);

    if (props.state.previewUrl && !props.state.previewUrl.startsWith('http')) {
      URL.revokeObjectURL(props.state.previewUrl);
    }

    const previewUrl = URL.createObjectURL(file);
    props.onUpdate({
      file,
      previewUrl,
      croppedBlob: null,
      error: null,
    });
  };

  const handleDrop = (e: DragEvent) => {
    e.preventDefault();
    setIsDragging(false);

    const file = e.dataTransfer?.files[0];
    if (file) {
      handleFile(file);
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
    const file = input.files?.[0];
    if (file) {
      handleFile(file);
    }
  };

  const canProceed = () => !!props.state.file;

  return (
    <div class="p-6">
      <input
        type="file"
        id="poster-upload"
        accept={ACCEPTED_TYPES.join(',')}
        class="hidden"
        onChange={handleInputChange}
      />

      <label
        for="poster-upload"
        class={`block cursor-pointer border-2 border-dashed p-8 text-center transition-all ${
          isDragging()
            ? 'border-accent-cyan bg-accent-cyan/10'
            : props.state.previewUrl
            ? 'border-accent-green bg-accent-green/5'
            : 'border-fg-tertiary hover:border-accent-cyan hover:bg-accent-cyan/5'
        }`}
        onDrop={handleDrop}
        onDragOver={handleDragOver}
        onDragLeave={handleDragLeave}
      >
        {props.state.previewUrl ? (
          <div class="space-y-4">
            <img
              src={props.state.previewUrl}
              alt="Preview"
              class="mx-auto max-h-48 object-contain"
            />
            <p class="font-mono text-sm text-accent-green">
              {props.state.file?.name}
            </p>
            <p class="font-mono text-xs text-fg-tertiary">
              Click or drag to replace
            </p>
          </div>
        ) : (
          <div class="space-y-4">
            <div class="mx-auto size-16 border-2 border-fg-tertiary flex items-center justify-center">
              <svg class="size-8 text-fg-tertiary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
              </svg>
            </div>
            <div>
              <p class="font-mono text-fg-primary font-bold">
                Drop your poster here
              </p>
              <p class="font-mono text-sm text-fg-tertiary mt-1">
                or click to browse
              </p>
            </div>
            <p class="font-mono text-xs text-fg-tertiary">
              JPG, PNG, WebP up to {MAX_SIZE_MB}MB
            </p>
          </div>
        )}
      </label>

      <ErrorMessage message={error()} class="mt-4" />

      <StepNavigation
        showBack={false}
        onNext={props.onNext}
        nextDisabled={!canProceed()}
        extraButtons={
          <Button variant="secondary" onClick={props.onClose}>
            Cancel
          </Button>
        }
      />
    </div>
  );
}

export default StepUpload;
