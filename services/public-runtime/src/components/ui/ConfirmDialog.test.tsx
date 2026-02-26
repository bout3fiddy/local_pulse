import type { JSX } from 'solid-js';
import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import ConfirmDialog from './ConfirmDialog';

vi.mock('@kobalte/core/dialog', () => {
  const Dialog = (props: { children: JSX.Element; open: boolean; onOpenChange: (open: boolean) => void }) => (
    <div data-testid="dialog" data-open={props.open}>
      {props.children}
    </div>
  );
  const Portal = (props: { children: JSX.Element }) => <>{props.children}</>;
  const Overlay = (props: { class?: string }) => <div data-testid="overlay" class={props.class} />;
  const Content = (props: { children: JSX.Element; class?: string }) => (
    <div data-testid="content" class={props.class}>
      {props.children}
    </div>
  );
  const Title = (props: { children: JSX.Element }) => <h2>{props.children}</h2>;
  const Description = (props: { children: JSX.Element }) => <p>{props.children}</p>;

  const DialogComponent = Dialog as typeof Dialog & {
    Portal: typeof Portal;
    Overlay: typeof Overlay;
    Content: typeof Content;
    Title: typeof Title;
    Description: typeof Description;
  };

  DialogComponent.Portal = Portal;
  DialogComponent.Overlay = Overlay;
  DialogComponent.Content = Content;
  DialogComponent.Title = Title;
  DialogComponent.Description = Description;

  return { Dialog: DialogComponent };
});

vi.mock('./Button', () => ({
  default: (props: { children: JSX.Element; onClick?: () => void; disabled?: boolean }) => (
    <button type="button" onClick={() => props.onClick?.()} disabled={props.disabled}>
      {props.children}
    </button>
  ),
}));

describe('ConfirmDialog', () => {
  it('confirms and closes when not loading', () => {
    const onOpenChange = vi.fn();
    const onConfirm = vi.fn();

    render(() => (
      <ConfirmDialog
        open={true}
        onOpenChange={onOpenChange}
        title="Delete item"
        onConfirm={onConfirm}
      />
    ));

    fireEvent.click(screen.getByRole('button', { name: 'Confirm' }));

    expect(onConfirm).toHaveBeenCalled();
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });

  it('cancels and shows description', () => {
    const onOpenChange = vi.fn();
    const onCancel = vi.fn();

    render(() => (
      <ConfirmDialog
        open={true}
        onOpenChange={onOpenChange}
        title="Warning"
        description="Are you sure?"
        variant="warning"
        onConfirm={vi.fn()}
        onCancel={onCancel}
      />
    ));

    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));

    expect(onCancel).toHaveBeenCalled();
    expect(onOpenChange).toHaveBeenCalledWith(false);
    expect(screen.getByText('Are you sure?')).toBeInTheDocument();
  });
});
