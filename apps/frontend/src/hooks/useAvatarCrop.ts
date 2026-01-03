import { Accessor, createSignal, onCleanup } from 'solid-js';

type CropperType = import('cropperjs').default;

export interface UseAvatarCropOptions {
  /** Size of the output cropped image */
  outputSize?: number;
  /** JPEG quality (0-1) */
  quality?: number;
}

export interface UseAvatarCropReturn {
  // Reactive state (signals)
  croppedAvatarUrl: Accessor<string | null>;
  croppedAvatarFile: Accessor<File | null>;
  cropModalOpen: Accessor<boolean>;
  cropImageUrl: Accessor<string | null>;
  cropperReady: Accessor<boolean>;

  // Actions
  openFilePicker: () => void;
  handleFileSelect: (file: File) => void;
  saveCrop: () => Promise<boolean>;
  cancelCrop: () => void;
  removeAvatar: () => void;
  initCropper: (imageElement: HTMLImageElement) => Promise<void>;

  // For file input binding
  onFileInputChange: (event: Event) => void;
}

const DEFAULT_OUTPUT_SIZE = 512;
const DEFAULT_QUALITY = 0.92;

export function useAvatarCrop(options: UseAvatarCropOptions = {}): UseAvatarCropReturn {
  const outputSize = options.outputSize ?? DEFAULT_OUTPUT_SIZE;
  const quality = options.quality ?? DEFAULT_QUALITY;

  // Final cropped result state
  const [croppedAvatarUrl, setCroppedAvatarUrl] = createSignal<string | null>(null);
  const [croppedAvatarFile, setCroppedAvatarFile] = createSignal<File | null>(null);

  // Crop modal state
  const [cropModalOpen, setCropModalOpen] = createSignal(false);
  const [cropImageUrl, setCropImageUrl] = createSignal<string | null>(null);
  const [cropperReady, setCropperReady] = createSignal(false);

  let cropper: CropperType | undefined;
  let fileInputRef: HTMLInputElement | undefined;

  // Create hidden file input
  if (typeof document !== 'undefined') {
    fileInputRef = document.createElement('input');
    fileInputRef.type = 'file';
    fileInputRef.accept = 'image/*';
    fileInputRef.style.display = 'none';
    fileInputRef.addEventListener('change', (e) => {
      const target = e.target as HTMLInputElement;
      const file = target.files?.[0];
      if (file) {
        handleFileSelect(file);
      }
      // Reset so same file can be selected again
      target.value = '';
    });
    document.body.appendChild(fileInputRef);
  }

  onCleanup(() => {
    // Clean up cropper
    if (cropper) {
      cropper.destroy();
      cropper = undefined;
    }
    // Clean up URLs
    const cropUrl = cropImageUrl();
    if (cropUrl) {
      URL.revokeObjectURL(cropUrl);
    }
    const avatarUrl = croppedAvatarUrl();
    if (avatarUrl) {
      URL.revokeObjectURL(avatarUrl);
    }
    // Remove file input from DOM
    if (fileInputRef?.parentNode) {
      fileInputRef.parentNode.removeChild(fileInputRef);
    }
  });

  function destroyCropper(): void {
    if (cropper) {
      cropper.destroy();
      cropper = undefined;
    }
    setCropperReady(false);
  }

  function cleanupCropImageUrl(): void {
    const url = cropImageUrl();
    if (url) {
      URL.revokeObjectURL(url);
      setCropImageUrl(null);
    }
  }

  function openFilePicker(): void {
    fileInputRef?.click();
  }

  function handleFileSelect(file: File): void {
    // Destroy existing cropper (but DON'T close modal)
    destroyCropper();

    // Clean up old crop image URL
    cleanupCropImageUrl();

    // Create new URL for the selected file
    const url = URL.createObjectURL(file);
    setCropImageUrl(url);

    // Open modal if not already open
    setCropModalOpen(true);
  }

  // Handler for <input type="file" onChange={...} />
  function onFileInputChange(event: Event): void {
    const target = event.currentTarget as HTMLInputElement;
    const file = target.files?.[0];
    if (file) {
      handleFileSelect(file);
    }
    // Reset so same file can be selected again
    target.value = '';
  }

  async function initCropper(imageElement: HTMLImageElement): Promise<void> {
    // Don't initialize if already have a cropper
    if (cropper) return;

    const [{ default: Cropper }] = await Promise.all([
      import('cropperjs'),
      import('cropperjs/dist/cropper.css'),
    ]);

    // Create cropper and wait for it to be ready
    await new Promise<void>((resolve) => {
      cropper = new Cropper(imageElement, {
        aspectRatio: 1,
        viewMode: 1,
        autoCropArea: 0.8,
        responsive: true,
        guides: true,
        center: true,
        background: true,
        dragMode: 'move',
        cropBoxMovable: true,
        cropBoxResizable: true,
        highlight: true,
        modal: true,
        checkCrossOrigin: false, // Not needed for blob URLs
        ready: () => {
          resolve();
        },
      });
    });

    setCropperReady(true);
  }

  async function saveCrop(): Promise<boolean> {
    if (!cropper) {
      throw new Error('Cropper not initialized');
    }

    const canvas = cropper.getCroppedCanvas({
      width: outputSize,
      height: outputSize,
      imageSmoothingEnabled: true,
      imageSmoothingQuality: 'high',
    });

    if (!canvas) {
      throw new Error('Failed to get cropped canvas - image may not have loaded correctly');
    }

    const blob = await new Promise<Blob | null>((resolve) => {
      canvas.toBlob((result) => resolve(result), 'image/jpeg', quality);
    });

    if (!blob) {
      throw new Error('Failed to convert canvas to blob');
    }

    // Clean up old cropped avatar URL
    const oldUrl = croppedAvatarUrl();
    if (oldUrl) {
      URL.revokeObjectURL(oldUrl);
    }

    // Store the cropped result
    const file = new File([blob], 'avatar.jpg', { type: 'image/jpeg' });
    const previewUrl = URL.createObjectURL(blob);

    setCroppedAvatarFile(file);
    setCroppedAvatarUrl(previewUrl);

    // Close crop modal and cleanup
    destroyCropper();
    cleanupCropImageUrl();
    setCropModalOpen(false);

    return true;
  }

  function cancelCrop(): void {
    destroyCropper();
    cleanupCropImageUrl();
    setCropModalOpen(false);
  }

  function removeAvatar(): void {
    const url = croppedAvatarUrl();
    if (url) {
      URL.revokeObjectURL(url);
    }
    setCroppedAvatarUrl(null);
    setCroppedAvatarFile(null);
  }

  return {
    // Reactive state
    croppedAvatarUrl,
    croppedAvatarFile,
    cropModalOpen,
    cropImageUrl,
    cropperReady,

    // Actions
    openFilePicker,
    handleFileSelect,
    saveCrop,
    cancelCrop,
    removeAvatar,
    initCropper,
    onFileInputChange,
  };
}
