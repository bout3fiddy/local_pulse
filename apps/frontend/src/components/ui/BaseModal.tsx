import { Dialog } from '@kobalte/core/dialog';
import { Show, type JSX } from 'solid-js';

type ModalSize = 'sm' | 'md' | 'lg' | 'xl';

interface BaseModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  titleSuffix?: string;
  description?: string;
  children: JSX.Element;
  footer?: JSX.Element;
  size?: ModalSize;
  scrollable?: boolean;
  onClose?: () => void;
}

const sizeClasses: Record<ModalSize, string> = {
  sm: 'max-w-sm',
  md: 'max-w-md',
  lg: 'max-w-lg',
  xl: 'max-w-xl',
};

function BaseModal(props: BaseModalProps) {
  const size = () => props.size ?? 'sm';
  const scrollable = () => props.scrollable ?? false;

  const handleClose = () => {
    if (props.onClose) {
      props.onClose();
    }
    props.onOpenChange(false);
  };

  const contentClasses = () => {
    const base = `w-full border border-border bg-bg-primary shadow-soft-lg rounded-lg ${sizeClasses[size()]}`;
    if (scrollable()) {
      return `${base} max-h-[90vh] flex flex-col overflow-hidden`;
    }
    return `${base} p-6`;
  };

  const headerClasses = () => {
    const base = 'flex items-center justify-between';
    if (scrollable()) {
      return `${base} px-5 py-4`;
    }
    return `${base} mb-4`;
  };

  return (
    <Dialog open={props.open} onOpenChange={props.onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay class="fixed inset-0 bg-bg-primary/60 backdrop-blur-sm" style={{ "z-index": "var(--z-modal)" }} />

        <div class="fixed inset-0 flex items-center justify-center p-4" style={{ "z-index": "var(--z-modal)" }}>
          <Dialog.Content class={contentClasses()}>
            <div class={headerClasses()}>
              <Dialog.Title class="font-mono text-sm font-bold uppercase tracking-wider text-accent-blue">
                {props.title}
                <Show when={props.titleSuffix}>
                  <span class="ml-2 font-normal normal-case text-fg-secondary">{props.titleSuffix}</span>
                </Show>
              </Dialog.Title>
              <Dialog.CloseButton
                onClick={handleClose}
                class="close-btn"
                aria-label="Close"
              />
            </div>

            <Show when={props.description}>
              <Dialog.Description class="px-5 pb-2 font-mono text-xs text-fg-tertiary">
                {props.description}
              </Dialog.Description>
            </Show>

            <Show when={scrollable()} fallback={props.children}>
              <div class="flex-1 overflow-y-auto">
                {props.children}
              </div>
            </Show>

            <Show when={props.footer}>
              <div class="flex-shrink-0">{props.footer}</div>
            </Show>
          </Dialog.Content>
        </div>
      </Dialog.Portal>
    </Dialog>
  );
}

export default BaseModal;
