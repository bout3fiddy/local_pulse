import { createEffect, createSignal, on, onCleanup, Show } from 'solid-js';
import ModalShell from '@/design-system/primitives/ModalShell';
import { showError } from '@/lib/toast/runtime';
import type { CropData } from '@/components/UploadModal/types';

type CropperType = import('cropperjs').default;

interface CropDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  imageUrl: string;
  onCropApplied: (cropData: CropData) => void;
}

const POSTER_ASPECT_RATIO = 2 / 3;

function CropDialog(props: CropDialogProps) {
  let imageRef: HTMLImageElement | undefined;
  let cropper: CropperType | undefined;
  let cancelled = false;

  const [ready, setReady] = createSignal(false);

  onCleanup(() => {
    cancelled = true;
    if (cropper) {
      cropper.destroy();
      cropper = undefined;
    }
  });

  const initCropper = async (img: HTMLImageElement) => {
    if (cropper) return;

    try {
      const [{ default: Cropper }] = await Promise.all([
        import('cropperjs'),
        import('cropperjs/dist/cropper.css'),
      ]);

      if (cancelled || !img) return;

      cropper = new Cropper(img, {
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

  const handleApply = () => {
    if (!cropper || !imageRef) return;

    const data = cropper.getData(true);
    const imageData = cropper.getImageData();

    props.onCropApplied({
      x: data.x,
      y: data.y,
      width: data.width,
      height: data.height,
      naturalWidth: imageData.naturalWidth,
      naturalHeight: imageData.naturalHeight,
    });
    props.onOpenChange(false);
  };

  const handleClose = () => {
    destroyCropper();
    props.onOpenChange(false);
  };

  // Clean up cropper when dialog closes
  createEffect(
    on(
      () => props.open,
      (open) => {
        if (!open) {
          destroyCropper();
        } else {
          cancelled = false;
        }
      },
    ),
  );

  return (
    <ModalShell
      open={props.open}
      onOpenChange={(open) => {
        if (!open) handleClose();
      }}
      overlayClass="modal-overlay"
      overlayProps={{ onClick: handleClose }}
      contentClass="modal-content avatar-crop-dialog"
      contentProps={{
        'aria-label': 'Crop poster image',
        onKeyDown: (event: KeyboardEvent) => {
          if (event.key === 'Escape') {
            event.preventDefault();
            handleClose();
          }
        },
      }}
    >
      <div class="avatar-crop-header">
        <div class="avatar-crop-title">Crop Poster</div>
        <button
          type="button"
          class="avatar-crop-close"
          onClick={handleClose}
          aria-label="Close"
        >
          ×
        </button>
      </div>

      <div class="avatar-crop-body">
        <div class="avatar-crop-container">
          <Show when={props.imageUrl}>
            <img
              ref={imageRef}
              src={props.imageUrl}
              alt="Image to crop"
              onLoad={() => {
                if (imageRef) void initCropper(imageRef);
              }}
            />
          </Show>
        </div>
      </div>

      <div class="avatar-crop-footer">
        <button
          type="button"
          class="avatar-crop-btn avatar-crop-btn--ghost"
          onClick={handleClose}
        >
          Cancel
        </button>
        <button
          type="button"
          class="avatar-crop-btn skeuo-btn-primary"
          onClick={handleApply}
          disabled={!ready()}
        >
          Apply Crop
        </button>
      </div>
    </ModalShell>
  );
}

export default CropDialog;
