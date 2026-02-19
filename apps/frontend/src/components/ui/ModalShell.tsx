import { Dialog } from '@kobalte/core/dialog';
import { createEffect, onCleanup, untrack, type JSX } from 'solid-js';
import { decrementModalCount, incrementModalCount, isModalOpen } from '@/stores/modal';

const DEFAULT_OVERLAY_CLASS = 'modal-overlay';
const DEFAULT_CONTAINER_CLASS = 'modal-container';
const DEFAULT_CONTENT_CLASS = 'modal-content';

interface ModalShellProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  forceMount?: boolean;
  overlayClass?: string | null;
  overlayProps?: JSX.HTMLAttributes<HTMLDivElement>;
  containerClass?: string;
  contentClass?: string | null;
  contentProps?: JSX.HTMLAttributes<HTMLDivElement>;
  zIndexVar?: string;
  lockScroll?: boolean;
  restoreFocusOnClose?: boolean;
  containerProps?: JSX.HTMLAttributes<HTMLDivElement>;
  children: JSX.Element;
}

function ModalShell(props: ModalShellProps) {
  const zIndex = () => `var(${props.zIndexVar ?? '--z-modal'})`;
  const lockScroll = () => props.lockScroll ?? true;
  const restoreFocusOnClose = () => props.restoreFocusOnClose ?? true;
  const overlayProps = () => props.overlayProps ?? {};
  const overlayClassName = () => {
    if (props.overlayClass === null) return null;
    const baseClass = props.overlayClass ?? DEFAULT_OVERLAY_CLASS;
    const extraClass = overlayProps().class;
    return extraClass ? `${baseClass} ${extraClass}` : baseClass;
  };
  const overlayStyle = () => {
    const style = overlayProps().style;
    if (typeof style === 'string') {
      return `z-index: ${zIndex()}; ${style}`;
    }
    return { 'z-index': zIndex(), ...(style ?? {}) };
  };
  const overlayRestProps = () => {
    const { class: _class, style: _style, ...rest } = overlayProps();
    return rest;
  };
  const contentProps = () => props.contentProps ?? {};
  const contentClassName = () => {
    const extraClass = contentProps().class;
    if (props.contentClass === null) return extraClass ?? '';
    const baseClass = props.contentClass ?? DEFAULT_CONTENT_CLASS;
    return extraClass ? `${baseClass} ${extraClass}` : baseClass;
  };
  const contentStyle = () => {
    const style = contentProps().style;
    if (typeof style === 'string') {
      return style;
    }
    return style ?? {};
  };
  const contentRestProps = () => {
    const { class: _class, style: _style, ...rest } = contentProps();
    return rest;
  };

  createEffect(() => {
    if (!lockScroll() || !props.open || typeof document === 'undefined') {
      return;
    }

    // Avoid layout-shift "jank" when we disable body scrolling on desktop (scrollbar disappears).
    if (untrack(() => !isModalOpen()) && typeof window !== 'undefined') {
      const scrollbarWidth = window.innerWidth - document.documentElement.clientWidth;
      if (scrollbarWidth > 0) {
        document.body.style.paddingRight = `${scrollbarWidth}px`;
      }
    }

    incrementModalCount();
    document.body.classList.add('modal-open');

    onCleanup(() => {
      decrementModalCount();
      if (untrack(() => !isModalOpen())) {
        document.body.classList.remove('modal-open');
        document.body.style.removeProperty('padding-right');
      }
    });
  });

  return (
    <Dialog
      open={props.open}
      onOpenChange={props.onOpenChange}
      forceMount={props.forceMount}
      // When force-mounting, ensure scroll is only locked while the modal is actually open.
      preventScroll={lockScroll() && props.open}
    >
      <Dialog.Portal>
        {overlayClassName() && (
          <Dialog.Overlay
            class={overlayClassName()!}
            style={overlayStyle()}
            data-force-mount={props.forceMount ? '' : undefined}
            {...overlayRestProps()}
          />
        )}
        <div
          class={props.containerClass ?? DEFAULT_CONTAINER_CLASS}
          style={{ 'z-index': zIndex() }}
          data-expanded={props.open ? '' : undefined}
          data-closed={props.open ? undefined : ''}
          data-force-mount={props.forceMount ? '' : undefined}
          {...props.containerProps}
        >
          <Dialog.Content
            class={contentClassName()}
            style={contentStyle()}
            data-force-mount={props.forceMount ? '' : undefined}
            onCloseAutoFocus={(event) => {
              if (!restoreFocusOnClose()) {
                event.preventDefault();
              }
            }}
            {...contentRestProps()}
          >
            {props.children}
          </Dialog.Content>
        </div>
      </Dialog.Portal>
    </Dialog>
  );
}

export default ModalShell;
