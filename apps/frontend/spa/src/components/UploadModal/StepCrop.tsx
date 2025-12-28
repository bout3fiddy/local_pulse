import { createSignal, onMount, onCleanup, Show } from 'solid-js';
import type { StepProps } from './types';
import { Button, ErrorMessage } from '@/components/ui';
import StepNavigation from './StepNavigation';

type CropperType = import('cropperjs').default;

interface StepCropProps extends StepProps {
  onSkip: () => void;
  onChangeImage?: () => void;
}

const POSTER_ASPECT_RATIO = 2 / 3;
const MOBILE_BREAKPOINT = 768;

function StepCrop(props: StepCropProps) {
  let imageRef: HTMLImageElement | undefined;
  let cropper: CropperType | undefined;

  const [isMobile, setIsMobile] = createSignal(false);
  const [cropperActive, setCropperActive] = createSignal(false);
  const [processing, setProcessing] = createSignal(false);
  const [loadingCropper, setLoadingCropper] = createSignal(false);

  const checkMobile = () => {
    setIsMobile(window.innerWidth < MOBILE_BREAKPOINT);
  };

  onMount(() => {
    checkMobile();
    window.addEventListener('resize', checkMobile);
  });

  onCleanup(() => {
    window.removeEventListener('resize', checkMobile);
    if (cropper) {
      cropper.destroy();
      cropper = undefined;
    }
  });

  const initCropper = async () => {
    if (!imageRef || cropper || loadingCropper()) return;

    setLoadingCropper(true);
    
    try {
      const [{ default: Cropper }] = await Promise.all([
        import('cropperjs'),
        import('cropperjs/dist/cropper.css'),
      ]);

      if (!imageRef) return;

      cropper = new Cropper(imageRef, {
        aspectRatio: POSTER_ASPECT_RATIO,
        viewMode: 1,
        dragMode: 'move',
        autoCropArea: 0.9,
        responsive: true,
        restore: false,
        guides: true,
        center: true,
        highlight: false,
        cropBoxMovable: true,
        cropBoxResizable: true,
        toggleDragModeOnDblclick: false,
      });

      setCropperActive(true);
    } finally {
      setLoadingCropper(false);
    }
  };

  const destroyCropper = () => {
    if (cropper) {
      cropper.destroy();
      cropper = undefined;
      setCropperActive(false);
    }
  };

  const handleEnableCrop = () => {
    void initCropper();
  };

  const handleDisableCrop = () => {
    destroyCropper();
    props.onUpdate({ croppedBlob: null });
  };

  const handleApplyCrop = async () => {
    if (!cropper) return;

    setProcessing(true);

    try {
      const canvas = cropper.getCroppedCanvas({
        maxWidth: 2000,
        maxHeight: 3000,
        imageSmoothingEnabled: true,
        imageSmoothingQuality: 'high',
      });

      const blob = await new Promise<Blob>((resolve, reject) => {
        canvas.toBlob(
          (b) => (b ? resolve(b) : reject(new Error('Failed to create blob'))),
          'image/jpeg',
          0.9
        );
      });

      props.onUpdate({ croppedBlob: blob });
      props.onNext();
    } catch (err) {
      props.onUpdate({ error: 'Failed to crop image. Please try again.' });
    } finally {
      setProcessing(false);
    }
  };

  const handleSkip = () => {
    destroyCropper();
    props.onUpdate({ croppedBlob: null });
    props.onSkip();
  };

  const handleChangeImage = () => {
    destroyCropper();
    if (props.onChangeImage) {
      props.onChangeImage();
    }
  };

  return (
    <div class="p-6">
      <Show
        when={props.state.previewUrl}
        fallback={
          <div class="relative bg-bg-secondary border border-border flex items-center justify-center h-64">
            <div class="text-center">
              <div class="size-12 mx-auto mb-3 border-2 border-dashed border-fg-tertiary flex items-center justify-center animate-pulse">
                <svg class="size-6 text-fg-tertiary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
                </svg>
              </div>
              <p class="font-mono text-sm text-fg-tertiary">Waiting for image...</p>
            </div>
          </div>
        }
      >
        <div class="relative bg-bg-secondary border border-border">
          <img
            ref={imageRef}
            src={props.state.previewUrl!}
            alt="Crop preview"
            class="max-h-[50vh] w-full object-contain"
            style={{ display: cropperActive() ? 'block' : 'block' }}
          />
        </div>
      </Show>

      <Show when={!isMobile()}>
        <div class="mt-4 flex items-center justify-center gap-4">
          <Show when={props.onChangeImage}>
            <Button variant="ghost" onClick={handleChangeImage}>
              <svg class="size-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
              </svg>
              Change Image
            </Button>
          </Show>
          <Show
            when={!cropperActive()}
            fallback={
              <Button variant="danger" onClick={handleDisableCrop}>
                <svg class="size-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                  <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
                </svg>
                Cancel Crop
              </Button>
            }
          >
            <Button variant="warning" onClick={handleEnableCrop} disabled={loadingCropper()}>
              <svg class="size-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M3 4a1 1 0 011-1h2.586a1 1 0 01.707.293l10.414 10.414a1 1 0 01.293.707V17a1 1 0 01-1 1h-2.586a1 1 0 01-.707-.293L3.293 7.293A1 1 0 013 6.586V4z" />
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M17 3v4m0 0h4m-4 0l4 4m-4-8l4 4" />
              </svg>
              {loadingCropper() ? 'Loading...' : 'Enable Cropping'}
            </Button>
          </Show>
        </div>
      </Show>

      <Show when={isMobile()}>
        <div class="mt-4 flex flex-col items-center gap-3">
          <p class="font-mono text-sm text-fg-tertiary text-center">
            Cropping is available on desktop only.
          </p>
          <Show when={props.onChangeImage}>
            <Button variant="ghost" size="sm" onClick={handleChangeImage}>
              <svg class="size-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
              </svg>
              Change Image
            </Button>
          </Show>
        </div>
      </Show>

      <ErrorMessage message={props.state.error} class="mt-4 text-center" />

      <StepNavigation
        onBack={props.onBack}
        onNext={cropperActive() ? handleApplyCrop : props.onNext}
        nextLabel={cropperActive() ? (processing() ? 'Processing...' : 'Apply & Continue') : 'Next'}
        nextDisabled={processing()}
        nextLoading={processing()}
        extraButtons={
          <Button variant="secondary" onClick={handleSkip}>
            Skip
          </Button>
        }
      />
    </div>
  );
}

export default StepCrop;
