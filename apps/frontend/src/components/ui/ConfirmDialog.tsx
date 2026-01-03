import { Dialog } from '@kobalte/core/dialog';
import { Show } from 'solid-js';
import Button from './Button';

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
        return 'text-accent-gold';
      default:
        return 'text-accent-blue-green';
    }
  };

  const borderColor = () => {
    switch (variant()) {
      case 'danger':
        return 'border-accent-red';
      case 'warning':
        return 'border-accent-gold';
      default:
        return 'border-border';
    }
  };

  return (
    <Dialog open={props.open} onOpenChange={props.onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay class="fixed inset-0 bg-bg-primary/60 backdrop-blur-sm" style={{ "z-index": "var(--z-modal-nested)" }} />

        <div class="fixed inset-0 flex items-center justify-center p-4" style={{ "z-index": "var(--z-modal-nested)" }}>
          <Dialog.Content
            class={`w-full max-w-sm border bg-bg-primary shadow-soft-lg rounded p-6 ${borderColor()}`}
          >
            <div class="flex items-start gap-4">
              <Show when={variant() === 'danger'}>
                <div class={`flex-shrink-0 size-10 flex items-center justify-center border ${borderColor()} ${iconColor()}`}>
                  <svg class="size-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M12 9v2m0 4h.01m-6.938 4h13.856c1.54 0 2.502-1.667 1.732-3L13.732 4c-.77-1.333-2.694-1.333-3.464 0L3.34 16c-.77 1.333.192 3 1.732 3z"
                    />
                  </svg>
                </div>
              </Show>
              <Show when={variant() === 'warning'}>
                <div class={`flex-shrink-0 size-10 flex items-center justify-center border ${borderColor()} ${iconColor()}`}>
                  <svg class="size-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                    <path
                      stroke-linecap="round"
                      stroke-linejoin="round"
                      stroke-width="2"
                      d="M13 16h-1v-4h-1m1-4h.01M21 12a9 9 0 11-18 0 9 9 0 0118 0z"
                    />
                  </svg>
                </div>
              </Show>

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
              >
                <Show when={props.loading}>
                  <svg class="animate-spin -ml-1 mr-2 size-4" fill="none" viewBox="0 0 24 24">
                    <circle class="opacity-25" cx="12" cy="12" r="10" stroke="currentColor" stroke-width="4" />
                    <path class="opacity-75" fill="currentColor" d="M4 12a8 8 0 018-8V0C5.373 0 0 5.373 0 12h4zm2 5.291A7.962 7.962 0 014 12H0c0 3.042 1.135 5.824 3 7.938l3-2.647z" />
                  </svg>
                </Show>
                {confirmText()}
              </Button>
            </div>
          </Dialog.Content>
        </div>
      </Dialog.Portal>
    </Dialog>
  );
}

export default ConfirmDialog;
