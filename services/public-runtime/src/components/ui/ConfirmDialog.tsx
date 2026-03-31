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

  const iconBg = () => {
    switch (variant()) {
      case 'danger':
        return 'bg-accent-red/[0.08]';
      case 'warning':
        return 'bg-action-primary/[0.08]';
      default:
        return 'bg-accent-cyan/[0.08]';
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
            <div class={`flex-shrink-0 size-10 rounded-[10px] flex items-center justify-center ${iconBg()} ${iconColor()}`}>
              <svg class="size-[22px]" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v3.75m9-.75a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-9 3.75h.008v.008H12v-.008Z" />
              </svg>
            </div>
          </Match>
          <Match when={variant() === 'warning'}>
            <div class={`flex-shrink-0 size-10 rounded-[10px] flex items-center justify-center ${iconBg()} ${iconColor()}`}>
              <svg class="size-[22px]" fill="none" stroke="currentColor" stroke-width="1.5" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" d="M12 9v3.75m9-.75a9 9 0 1 1-18 0 9 9 0 0 1 18 0Zm-9 3.75h.008v.008H12v-.008Z" />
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

      <div class="mt-4 flex gap-3 justify-end">
        <Button
          variant="ghost"
          size="md"
          onClick={handleCancel}
          disabled={props.loading}
        >
          {cancelText()}
        </Button>
        <Button
          variant={variant() === 'danger' ? 'danger' : 'primary'}
          size="md"
          onClick={handleConfirm}
          disabled={props.loading}
          loading={props.loading}
          class={variant() === 'danger' ? 'bg-accent-red text-bg-primary border-accent-red hover:bg-accent-red-hover' : undefined}
        >
          {confirmText()}
        </Button>
      </div>
    </ModalShell>
  );
}

export default ConfirmDialog;
