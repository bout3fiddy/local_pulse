import { createSignal, onCleanup } from 'solid-js';
import type { CropData } from '@/components/UploadModal/types';

/**
 * Manages the crop-on-add flow: when files are selected, images are queued
 * through a crop dialog one by one; videos bypass cropping.
 */
export function useCropOnAdd(addFiles: (files: File[], cropData?: CropData) => void) {
  const [showCropDialog, setShowCropDialog] = createSignal(false);
  const [pendingCropFiles, setPendingCropFiles] = createSignal<File[]>([]);
  const [pendingCropUrl, setPendingCropUrl] = createSignal('');

  function revokePendingUrl() {
    const url = pendingCropUrl();
    if (url) URL.revokeObjectURL(url);
    setPendingCropUrl('');
  }

  function handleFilesWithCrop(files: File[]) {
    const videos = files.filter((f) => f.type.startsWith('video/'));
    const images = files.filter((f) => f.type.startsWith('image/'));

    if (videos.length > 0) addFiles(videos);

    if (images.length > 0) {
      revokePendingUrl();
      setPendingCropFiles(images);
      setPendingCropUrl(URL.createObjectURL(images[0]));
      setShowCropDialog(true);
    }
  }

  function handleCropApplied(cropData: CropData) {
    const pending = pendingCropFiles();
    const currentFile = pending[0];
    if (currentFile) addFiles([currentFile], cropData);
    revokePendingUrl();

    const remaining = pending.slice(1);
    if (remaining.length > 0) {
      setPendingCropFiles(remaining);
      setPendingCropUrl(URL.createObjectURL(remaining[0]));
      requestAnimationFrame(() => setShowCropDialog(true));
    } else {
      setPendingCropFiles([]);
    }
  }

  function reset() {
    revokePendingUrl();
    setPendingCropFiles([]);
    setShowCropDialog(false);
  }

  onCleanup(revokePendingUrl);

  return {
    showCropDialog,
    setShowCropDialog,
    pendingCropUrl,
    handleFilesWithCrop,
    handleCropApplied,
    reset,
  };
}
