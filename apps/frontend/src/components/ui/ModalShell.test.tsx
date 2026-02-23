import type { JSX } from 'solid-js';
import { render } from '@solidjs/testing-library';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { decrementModalCount, isModalOpen } from '@/stores/modal';
import ModalShell from './ModalShell';

vi.mock('@kobalte/core/dialog', () => {
  const DialogRoot = (props: {
    children: JSX.Element;
    open: boolean;
    onOpenChange: (open: boolean) => void;
  }) => (
    <div data-testid="dialog-root" data-open={props.open}>
      {props.children}
    </div>
  );

  const Portal = (props: { children: JSX.Element }) => <>{props.children}</>;
  const Overlay = (props: { class?: string; style?: JSX.CSSProperties }) => (
    <div data-testid="dialog-overlay" class={props.class} style={props.style} />
  );
  const Content = (props: {
    children: JSX.Element;
    class?: string;
    style?: JSX.CSSProperties;
  }) => (
    <div data-testid="dialog-content" class={props.class} style={props.style}>
      {props.children}
    </div>
  );

  const Dialog = DialogRoot as typeof DialogRoot & {
    Portal: typeof Portal;
    Overlay: typeof Overlay;
    Content: typeof Content;
  };

  Dialog.Portal = Portal;
  Dialog.Overlay = Overlay;
  Dialog.Content = Content;

  return { Dialog };
});

function resetModalStore() {
  while (isModalOpen()) {
    decrementModalCount();
  }
}

describe('ModalShell', () => {
  beforeEach(() => {
    resetModalStore();
    document.body.classList.remove('modal-open');
    document.body.style.removeProperty('padding-right');
  });

  afterEach(() => {
    resetModalStore();
    document.body.classList.remove('modal-open');
    document.body.style.removeProperty('padding-right');
  });

  it('tracks modal-open state via store while mounted', () => {
    const view = render(() => (
      <ModalShell open={true} onOpenChange={() => {}}>
        <div>Modal body</div>
      </ModalShell>
    ));

    expect(isModalOpen()).toBe(true);

    view.unmount();

    expect(isModalOpen()).toBe(false);
  });

  it('does not mutate body padding/class for scroll lock compensation', () => {
    const view = render(() => (
      <ModalShell open={true} onOpenChange={() => {}}>
        <div>Modal body</div>
      </ModalShell>
    ));

    expect(document.body.classList.contains('modal-open')).toBe(false);
    expect(document.body.style.paddingRight).toBe('');

    view.unmount();
  });

  it('does not track modal-open state when lockScroll is disabled', () => {
    const view = render(() => (
      <ModalShell open={true} onOpenChange={() => {}} lockScroll={false}>
        <div>Modal body</div>
      </ModalShell>
    ));

    expect(isModalOpen()).toBe(false);

    view.unmount();
  });
});
