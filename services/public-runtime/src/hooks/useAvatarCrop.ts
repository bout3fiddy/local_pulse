import { createSignal, onCleanup, type Accessor } from 'solid-js';

type CropperType = import('cropperjs').default;
type GetCroppedCanvasOptions = Parameters<CropperType['getCroppedCanvas']>[0];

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

let cropperModulePromise: Promise<[{ default: typeof import('cropperjs').default }, unknown]> | null = null;

export function prefetchCropper(): void {
  if (!cropperModulePromise) {
    cropperModulePromise = Promise.all([
      import('cropperjs'),
      import('cropperjs/dist/cropper.css'),
    ]);
    // Reset cache on failure so a subsequent attempt can retry the import
    cropperModulePromise.catch(() => {
      cropperModulePromise = null;
    });
  }
}

/** @internal Test-only: reset the cached module promise */
export function _resetPrefetchCache(): void {
  cropperModulePromise = null;
}

interface AvatarFilePickerAdapter {
  openFilePicker: () => void;
  onFileInputChange: (event: Event) => void;
  cleanup: () => void;
}

interface AvatarCropperController {
  cropperReady: Accessor<boolean>;
  hasCropper: () => boolean;
  initCropper: (imageElement: HTMLImageElement) => Promise<void>;
  destroyCropper: () => void;
  getCroppedCanvas: (options: GetCroppedCanvasOptions) => ReturnType<CropperType['getCroppedCanvas']> | null;
}

function readInputFile(target: HTMLInputElement | null | undefined): File | null {
  return target?.files?.[0] ?? null;
}

function resetInput(target: HTMLInputElement | null | undefined): void {
  if (target) {
    target.value = '';
  }
}

function createAvatarFilePickerAdapter(onFileSelected: (file: File) => void): AvatarFilePickerAdapter {
  let fileInputRef: HTMLInputElement | undefined;
  let domChangeHandler: ((event: Event) => void) | undefined;

  const handleInput = (input: HTMLInputElement | null | undefined) => {
    const file = readInputFile(input);
    if (file) {
      onFileSelected(file);
    }
    resetInput(input);
  };

  if (typeof document !== 'undefined') {
    fileInputRef = document.createElement('input');
    fileInputRef.type = 'file';
    fileInputRef.accept = 'image/*';
    fileInputRef.style.display = 'none';

    domChangeHandler = (event: Event) => {
      handleInput(event.currentTarget as HTMLInputElement | null);
    };

    fileInputRef.addEventListener('change', domChangeHandler);
    document.body.appendChild(fileInputRef);
  }

  return {
    openFilePicker: () => {
      fileInputRef?.click();
    },
    onFileInputChange: (event: Event) => {
      handleInput(event.currentTarget as HTMLInputElement | null);
    },
    cleanup: () => {
      if (fileInputRef && domChangeHandler) {
        fileInputRef.removeEventListener('change', domChangeHandler);
      }
      if (fileInputRef?.parentNode) {
        fileInputRef.parentNode.removeChild(fileInputRef);
      }
      fileInputRef = undefined;
      domChangeHandler = undefined;
    },
  };
}

function createAvatarCropperController(): AvatarCropperController {
  const [cropperReady, setCropperReady] = createSignal(false);
  let cropper: CropperType | undefined;

  const destroyCropper = () => {
    if (cropper) {
      cropper.destroy();
      cropper = undefined;
    }
    setCropperReady(false);
  };

  const initCropper = async (imageElement: HTMLImageElement): Promise<void> => {
    if (cropper) return;

    prefetchCropper();
    const [{ default: Cropper }] = await cropperModulePromise!;

    await new Promise<void>((resolve) => {
      cropper = new Cropper(imageElement, {
        aspectRatio: 1,
        viewMode: 1,
        autoCropArea: 0.8,
        responsive: true,
        guides: false,
        center: true,
        background: true,
        dragMode: 'move',
        cropBoxMovable: true,
        cropBoxResizable: true,
        highlight: true,
        modal: true,
        checkCrossOrigin: false,
        ready: () => resolve(),
      });
    });

    setCropperReady(true);
  };

  const getCroppedCanvas = (options: GetCroppedCanvasOptions): ReturnType<CropperType['getCroppedCanvas']> | null => {
    if (!cropper) return null;
    return cropper.getCroppedCanvas(options);
  };

  return {
    cropperReady,
    hasCropper: () => Boolean(cropper),
    initCropper,
    destroyCropper,
    getCroppedCanvas,
  };
}

export function useAvatarCrop(options: UseAvatarCropOptions = {}): UseAvatarCropReturn {
  const outputSize = options.outputSize ?? DEFAULT_OUTPUT_SIZE;
  const quality = options.quality ?? DEFAULT_QUALITY;

  // Final cropped result state
  const [croppedAvatarUrl, setCroppedAvatarUrl] = createSignal<string | null>(null);
  const [croppedAvatarFile, setCroppedAvatarFile] = createSignal<File | null>(null);

  // Crop modal state
  const [cropModalOpen, setCropModalOpen] = createSignal(false);
  const [cropImageUrl, setCropImageUrl] = createSignal<string | null>(null);
  const cropperController = createAvatarCropperController();
  const filePicker = createAvatarFilePickerAdapter(handleFileSelect);

  function cleanupCropImageUrl(): void {
    const url = cropImageUrl();
    if (url) {
      URL.revokeObjectURL(url);
      setCropImageUrl(null);
    }
  }

  function cleanupCroppedAvatarUrl(): void {
    const url = croppedAvatarUrl();
    if (url) {
      URL.revokeObjectURL(url);
      setCroppedAvatarUrl(null);
    }
  }

  function handleFileSelect(file: File): void {
    // Destroy existing cropper (but DON'T close modal)
    cropperController.destroyCropper();

    // Clean up old crop image URL
    cleanupCropImageUrl();

    // Create new URL for the selected file
    const url = URL.createObjectURL(file);
    setCropImageUrl(url);

    // Open modal if not already open
    setCropModalOpen(true);
  }

  async function saveCrop(): Promise<boolean> {
    if (!cropperController.hasCropper()) {
      throw new Error('Cropper not initialized');
    }

    const canvas = cropperController.getCroppedCanvas({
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
    cleanupCroppedAvatarUrl();

    // Store the cropped result
    const file = new File([blob], 'avatar.jpg', { type: 'image/jpeg' });
    const previewUrl = URL.createObjectURL(blob);

    setCroppedAvatarFile(file);
    setCroppedAvatarUrl(previewUrl);

    // Close crop modal and cleanup
    cropperController.destroyCropper();
    cleanupCropImageUrl();
    setCropModalOpen(false);

    return true;
  }

  function cancelCrop(): void {
    cropperController.destroyCropper();
    cleanupCropImageUrl();
    setCropModalOpen(false);
  }

  function removeAvatar(): void {
    cleanupCroppedAvatarUrl();
    setCroppedAvatarFile(null);
  }

  onCleanup(() => {
    cropperController.destroyCropper();
    cleanupCropImageUrl();
    cleanupCroppedAvatarUrl();
    filePicker.cleanup();
  });

  return {
    // Reactive state
    croppedAvatarUrl,
    croppedAvatarFile,
    cropModalOpen,
    cropImageUrl,
    cropperReady: cropperController.cropperReady,

    // Actions
    openFilePicker: filePicker.openFilePicker,
    handleFileSelect,
    saveCrop,
    cancelCrop,
    removeAvatar,
    initCropper: cropperController.initCropper,
    onFileInputChange: filePicker.onFileInputChange,
  };
}
