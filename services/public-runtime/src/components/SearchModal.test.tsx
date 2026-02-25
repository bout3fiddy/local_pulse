import type { JSX } from 'solid-js';
import { render, screen, fireEvent } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import SearchModal from './SearchModal';

vi.mock('@kobalte/core/dialog', () => {
  const Dialog = (props: { children: JSX.Element; open: boolean }) => (
    <div data-testid="dialog" data-open={props.open}>
      {props.children}
    </div>
  );
  const Portal = (props: { children: JSX.Element }) => <>{props.children}</>;
  const Overlay = (props: { class?: string }) => (
    <div data-testid="overlay" class={props.class} />
  );
  const Content = (props: { children: JSX.Element; class?: string }) => (
    <div data-testid="content" class={props.class}>
      {props.children}
    </div>
  );

  const DialogComponent = Dialog as typeof Dialog & {
    Portal: typeof Portal;
    Overlay: typeof Overlay;
    Content: typeof Content;
  };

  DialogComponent.Portal = Portal;
  DialogComponent.Overlay = Overlay;
  DialogComponent.Content = Content;

  return { Dialog: DialogComponent };
});

vi.mock('@/components/icons', () => ({
  ArrowRightIcon: () => <span data-testid="arrow-icon" />,
  CloseIcon: () => <span data-testid="close-icon" />,
}));

describe('SearchModal', () => {
  it('renders input and buttons when open', () => {
    render(() => (
      <SearchModal
        open={true}
        query=""
        timeIntent={null}
        onTimeIntentChange={vi.fn()}
        city={null}
        cityOptions={[]}
        onCityChange={vi.fn()}
        onOpenChange={vi.fn()}
        onInput={vi.fn()}
        onClear={vi.fn()}
        onSubmit={vi.fn()}
        submitDisabled={false}
      />
    ));

    expect(screen.getByLabelText(/search events/i)).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /submit search/i })).toBeInTheDocument();
    expect(screen.getByRole('button', { name: /close search/i })).toBeInTheDocument();
  });

  it('calls onInput when typing', () => {
    const onInput = vi.fn();
    render(() => (
      <SearchModal
        open={true}
        query=""
        timeIntent={null}
        onTimeIntentChange={vi.fn()}
        city={null}
        cityOptions={[]}
        onCityChange={vi.fn()}
        onOpenChange={vi.fn()}
        onInput={onInput}
        onClear={vi.fn()}
        onSubmit={vi.fn()}
        submitDisabled={false}
      />
    ));

    const input = screen.getByLabelText(/search events/i) as HTMLInputElement;
    fireEvent.input(input, { target: { value: 'techno' } });

    expect(onInput).toHaveBeenCalledWith('techno');
  });

  it('submits on enter when enabled', () => {
    const onSubmit = vi.fn();
    render(() => (
      <SearchModal
        open={true}
        query="house"
        timeIntent={null}
        onTimeIntentChange={vi.fn()}
        city={null}
        cityOptions={[]}
        onCityChange={vi.fn()}
        onOpenChange={vi.fn()}
        onInput={vi.fn()}
        onClear={vi.fn()}
        onSubmit={onSubmit}
        submitDisabled={false}
      />
    ));

    const input = screen.getByLabelText(/search events/i);
    fireEvent.keyDown(input, { key: 'Enter' });

    expect(onSubmit).toHaveBeenCalledTimes(1);
  });

  it('does not submit on enter when disabled', () => {
    const onSubmit = vi.fn();
    render(() => (
      <SearchModal
        open={true}
        query="house"
        timeIntent={null}
        onTimeIntentChange={vi.fn()}
        city={null}
        cityOptions={[]}
        onCityChange={vi.fn()}
        onOpenChange={vi.fn()}
        onInput={vi.fn()}
        onClear={vi.fn()}
        onSubmit={onSubmit}
        submitDisabled={true}
      />
    ));

    const input = screen.getByLabelText(/search events/i);
    fireEvent.keyDown(input, { key: 'Enter' });

    expect(onSubmit).not.toHaveBeenCalled();
  });

  it('shows clear button and triggers clear', () => {
    const onClear = vi.fn();
    render(() => (
      <SearchModal
        open={true}
        query="festival"
        timeIntent={null}
        onTimeIntentChange={vi.fn()}
        city={null}
        cityOptions={[]}
        onCityChange={vi.fn()}
        onOpenChange={vi.fn()}
        onInput={vi.fn()}
        onClear={onClear}
        onSubmit={vi.fn()}
        submitDisabled={false}
      />
    ));

    fireEvent.click(screen.getByRole('button', { name: /clear search/i }));
    expect(onClear).toHaveBeenCalledTimes(1);
  });

  it('closes when close button is clicked', () => {
    const onOpenChange = vi.fn();
    render(() => (
      <SearchModal
        open={true}
        query=""
        timeIntent={null}
        onTimeIntentChange={vi.fn()}
        city={null}
        cityOptions={[]}
        onCityChange={vi.fn()}
        onOpenChange={onOpenChange}
        onInput={vi.fn()}
        onClear={vi.fn()}
        onSubmit={vi.fn()}
        submitDisabled={false}
      />
    ));

    fireEvent.click(screen.getByRole('button', { name: /close search/i }));
    expect(onOpenChange).toHaveBeenCalledWith(false);
  });
});
