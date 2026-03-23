import { createSignal, onCleanup, Show } from 'solid-js';
import ModalShell from '@/components/ui/ModalShell';
import { Button } from '@/components/ui';
import { showError } from '@/lib/toast/runtime';

type CropperType = import('cropperjs').default;

interface CropDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  imageUrl: string;
  onCropApplied: (blob: Blob) => void;
}

const POSTER_ASPECT_RATIO = 2 / 3;

function CropDialog(props: CropDialogProps) {
  let imageRef: HTMLImageElement | undefined;
  let cropper: CropperType | undefined;
  let cancelled = false;

  const [processing, setProcessing] = createSignal(false);
  const [ready, setReady] = createSignal(false);

  onCleanup(() => {
    cancelled = true;
    if (cropper) {
      cropper.destroy();
      cropper = undefined;
    }
  });

  const initCropper = async () => {
    if (!imageRef || cropper) return;

    try {
      const [{ default: Cropper }] = await Promise.all([
        import('cropperjs'),
        import('cropperjs/dist/cropper.css'),
      ]);

      if (cancelled || !imageRef) return;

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
        ready() {
          if (!cancelled) setReady(true);
        },
      });
    } catch {
      showError('Failed to load image cropper');
    }
  };

  const destroyCropper = () => {
    if (cropper) {
      cropper.destroy();
      cropper = undefined;
    }
    setReady(false);
  };

  const handleApply = async () => {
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
          (b) => (b ? resolve(b) : reject(new Error('Failed to create cropped image'))),
          'image/jpeg',
          0.9,
        );
      });

      // Free the canvas pixel buffer immediately
      canvas.width = 0;
      canvas.height = 0;

      props.onCropApplied(blob);
      props.onOpenChange(false);
    } catch {
      showError('Failed to apply crop');
    } finally {
      setProcessing(false);
    }
  };

  const handleClose = () => {
    destroyCropper();
    props.onOpenChange(false);
  };

  const handleOpenChange = (open: boolean) => {
    if (open) {
      cancelled = false;
      // Defer init so the image element is mounted
      requestAnimationFrame(() => void initCropper());
    } else {
      destroyCropper();
    }
    props.onOpenChange(open);
  };

  return (
    <ModalShell
      open={props.open}
      onOpenChange={handleOpenChange}
      contentClass="modal-content max-w-2xl w-full"
      overlayClass="modal-overlay modal-overlay--dark"
    >
      <div class="flex flex-col gap-4 p-6">
        <h2 class="text-lg font-semibold text-[#1F1814] font-sans">Crop Image</h2>

        <div class="relative bg-[var(--color-bg-secondary)] border border-[#1F181414] rounded-lg overflow-hidden min-h-[300px] max-h-[60vh] flex items-center justify-center">
          <img
            ref={imageRef}
            src={props.imageUrl}
            alt="Crop preview"
            class="max-h-full max-w-full object-contain"
          />
          <Show when={!ready() && props.open}>
            <div class="absolute inset-0 flex flex-col items-center justify-center bg-[var(--color-bg-secondary)]/80">
              <div class="size-6 border-2 border-[var(--color-action-primary)] border-t-transparent rounded-full animate-spin" />
              <span class="font-mono text-[11px] text-[#857A70] mt-2">Loading cropper...</span>
            </div>
          </Show>
        </div>

        <div class="flex items-center justify-between">
          <Button variant="ghost" onClick={handleClose}>
            Cancel
          </Button>
          <Button
            variant="primary"
            onClick={() => void handleApply()}
            disabled={!ready() || processing()}
          >
            {processing() ? 'Applying...' : 'Apply Crop'}
          </Button>
        </div>
      </div>
    </ModalShell>
  );
}

export default CropDialog;
