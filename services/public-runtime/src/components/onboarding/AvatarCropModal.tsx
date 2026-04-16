import { Show } from 'solid-js';
import ModalShell from '@/design-system/primitives/ModalShell';
import { useAvatarCrop } from '@/hooks/useAvatarCrop';

type AvatarCropState = ReturnType<typeof useAvatarCrop>;

interface AvatarCropModalProps {
  avatarCrop: AvatarCropState;
  onSaveCrop: () => void;
}

function AvatarCropModal(props: AvatarCropModalProps) {
  let cropImageRef: HTMLImageElement | undefined;

  return (
    <ModalShell
      open={props.avatarCrop.cropModalOpen()}
      onOpenChange={() => {
        // The crop modal is closed explicitly via cancel/save handlers.
      }}
      zIndexVar="--z-modal-nested"
      overlayClass="modal-overlay"
      overlayProps={{ onClick: () => props.avatarCrop.cancelCrop() }}
      contentClass="modal-content avatar-crop-dialog"
      contentProps={{
        'aria-label': 'Crop avatar',
        onKeyDown: (event: KeyboardEvent) => {
          if (event.key === 'Escape') {
            event.preventDefault();
            props.avatarCrop.cancelCrop();
          }
        },
      }}
    >
      <div class="avatar-crop-header">
        <div class="avatar-crop-title">Crop Avatar</div>
        <button
          type="button"
          class="avatar-crop-close"
          onClick={() => props.avatarCrop.cancelCrop()}
          aria-label="Close"
        >
          ×
        </button>
      </div>

      <div class="avatar-crop-body">
        <div class="avatar-crop-container">
          <Show when={props.avatarCrop.cropImageUrl()}>
            <img
              ref={cropImageRef}
              src={props.avatarCrop.cropImageUrl()!}
              alt="Image to crop"
              onLoad={() => {
                if (cropImageRef) {
                  void props.avatarCrop.initCropper(cropImageRef);
                }
              }}
            />
          </Show>
        </div>
      </div>

      <div class="avatar-crop-footer">
        <button
          type="button"
          class="avatar-crop-btn avatar-crop-btn--ghost"
          onClick={() => props.avatarCrop.openFilePicker()}
        >
          Change
        </button>
        <button
          type="button"
          class="avatar-crop-btn skeuo-btn-primary"
          onClick={props.onSaveCrop}
          disabled={!props.avatarCrop.cropperReady()}
        >
          Save
        </button>
      </div>
    </ModalShell>
  );
}

export default AvatarCropModal;
