import { Dialog } from '@kobalte/core/dialog';
import { Show, Switch, Match } from 'solid-js';
import Button from './Button';
import ModalShell from './ModalShell';
import { MODAL_SIZE_CLASS, MODAL_SURFACE_BASE_CLASS } from './modalPrimitives';

interface ConfirmDialogProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  description?: string;
  confirmText?: string;
  cancelText?: string;
  variant?: 'danger' | 'warning' | 'default';
  onConfirm: () => void;
  onCancel?: () => void;
  loading?: boolean;
}

function ConfirmDialog(props: ConfirmDialogProps) {
  const variant = () => props.variant ?? 'default';
  const confirmText = () => props.confirmText ?? 'Confirm';
  const cancelText = () => props.cancelText ?? 'Cancel';

  const handleCancel = () => {
    props.onCancel?.();
    props.onOpenChange(false);
  };

  const handleConfirm = () => {
    props.onConfirm();
    if (!props.loading) {
      props.onOpenChange(false);
    }
  };

  const iconColor = () => {
    switch (variant()) {
      case 'danger':
        return 'text-accent-red';
      case 'warning':
        return 'text-action-primary';
      default:
        return 'text-accent-cyan';
    }
  };

  const borderColor = () => {
    switch (variant()) {
      case 'danger':
        return 'border-accent-red';
      case 'warning':
        return 'border-action-primary';
      default:
        return 'border-border';
    }
  };

  return (
    <ModalShell
      open={props.open}
      onOpenChange={props.onOpenChange}
      contentClass={`${MODAL_SURFACE_BASE_CLASS} modal-content--sheet ${MODAL_SIZE_CLASS.sm} p-6 ${borderColor()}`}
      zIndexVar="--z-modal-nested"
    >
      <div class="modal-sheet-handle" aria-hidden="true" />
      <div class="flex items-start gap-4">
        <Switch>
          <Match when={variant() === 'danger'}>
            <div class={`flex-shrink-0 size-10 flex items-center justify-center border ${borderColor()} ${iconColor()}`}>
              <svg class="size-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z" />
              </svg>
            </div>
          </Match>
          <Match when={variant() === 'warning'}>
            <div class={`flex-shrink-0 size-10 flex items-center justify-center border ${borderColor()} ${iconColor()}`}>
              <svg class="size-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z" />
              </svg>
            </div>
          </Match>
        </Switch>

        <div class="flex-1">
          <Dialog.Title class={`font-mono text-base font-bold uppercase tracking-wider ${iconColor()}`}>
            {props.title}
          </Dialog.Title>
          <Show when={props.description}>
            <Dialog.Description class="mt-2 font-mono text-sm text-fg-secondary">
              {props.description}
            </Dialog.Description>
          </Show>
        </div>
      </div>

      <div class="mt-6 flex gap-3 justify-end">
        <Button
          variant="ghost"
          size="sm"
          onClick={handleCancel}
          disabled={props.loading}
        >
          {cancelText()}
        </Button>
        <Button
          variant={variant() === 'danger' ? 'danger' : 'primary'}
          size="sm"
          onClick={handleConfirm}
          disabled={props.loading}
          loading={props.loading}
        >
          {confirmText()}
        </Button>
      </div>
    </ModalShell>
  );
}

export default ConfirmDialog;
