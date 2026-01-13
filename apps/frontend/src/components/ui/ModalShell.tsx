import { Dialog } from '@kobalte/core/dialog';
import { createEffect, onCleanup, type JSX } from 'solid-js';

const DEFAULT_OVERLAY_CLASS = 'fixed inset-0 bg-bg-primary/60 backdrop-blur-sm';
const DEFAULT_CONTAINER_CLASS = 'fixed inset-0 flex items-center justify-center p-4';

let openModalCount = 0;

interface ModalShellProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  overlayClass?: string | null;
  containerClass?: string;
  contentClass?: string;
  zIndexVar?: string;
  lockScroll?: boolean;
  containerProps?: JSX.HTMLAttributes<HTMLDivElement>;
  children: JSX.Element;
}

function ModalShell(props: ModalShellProps) {
  const zIndex = () => `var(${props.zIndexVar ?? '--z-modal'})`;
  const lockScroll = () => props.lockScroll ?? true;

  createEffect(() => {
    if (!lockScroll() || !props.open || typeof document === 'undefined') {
      return;
    }

    openModalCount += 1;
    document.body.classList.add('modal-open');

    onCleanup(() => {
      openModalCount = Math.max(0, openModalCount - 1);
      if (openModalCount === 0) {
        document.body.classList.remove('modal-open');
      }
    });
  });

  return (
    <Dialog open={props.open} onOpenChange={props.onOpenChange}>
      <Dialog.Portal>
        {props.overlayClass !== null && (
          <Dialog.Overlay
            class={props.overlayClass ?? DEFAULT_OVERLAY_CLASS}
            style={{ 'z-index': zIndex() }}
          />
        )}
        <div
          class={props.containerClass ?? DEFAULT_CONTAINER_CLASS}
          style={{ 'z-index': zIndex() }}
          {...props.containerProps}
        >
          <Dialog.Content class={props.contentClass ?? ''}>
            {props.children}
          </Dialog.Content>
        </div>
      </Dialog.Portal>
    </Dialog>
  );
}

export default ModalShell;
