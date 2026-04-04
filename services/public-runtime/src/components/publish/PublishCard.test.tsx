import type { JSX } from 'solid-js';
import { fireEvent, render, screen } from '@solidjs/testing-library';
import { describe, expect, it, vi } from 'vitest';
import type { PublishItem } from '@/pages/publish/publishTypes';

vi.mock('@solidjs/router', () => ({
  useNavigate: () => vi.fn(),
}));

vi.mock('@kobalte/core/dialog', () => {
  const Dialog = (props: { children: JSX.Element; open: boolean; onOpenChange: (open: boolean) => void; preventScroll?: boolean }) => (
    <div data-testid="dialog" data-open={props.open}>
      {props.children}
    </div>
  );
  const Portal = (props: { children: JSX.Element }) => <>{props.children}</>;
  const Overlay = (props: { class?: string; style?: string | Record<string, string> }) => <div data-testid="overlay" class={props.class} />;
  const Content = (props: { children: JSX.Element; class?: string; style?: string | Record<string, string> }) => (
    <div data-testid="content" class={props.class}>
      {props.children}
    </div>
  );
  const Title = (props: { children: JSX.Element; class?: string }) => <h2>{props.children}</h2>;
  const Description = (props: { children: JSX.Element; class?: string }) => <p>{props.children}</p>;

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

vi.mock('@/stores/modal', () => ({
  incrementModalCount: vi.fn(),
  decrementModalCount: vi.fn(),
}));

const { default: PublishCard } = await import('./PublishCard');

function makeDraftItem(overrides: Partial<PublishItem> = {}): PublishItem {
  return {
    id: 'draft-1',
    kind: 'draft',
    status: 'draft',
    posterUrl: 'https://example.com/poster.jpg',
    title: 'Test Draft',
    timeText: '2 hours ago',
    statusText: null,
    posterId: null,
    ...overrides,
  } as PublishItem;
}

function makePublishedItem(overrides: Partial<PublishItem> = {}): PublishItem {
  return {
    id: 'pub-1',
    kind: 'published',
    status: 'published',
    posterUrl: 'https://example.com/poster.jpg',
    title: 'Test Published',
    timeText: null,
    statusText: 'Live',
    poster: { id: 'p1', title: 'Test', slug: 'test' },
    ...overrides,
  } as PublishItem;
}

/** The card-level Delete/Remove button is the first; the confirm dialog button is the second. */
function getCardActionButton(name: string) {
  return screen.getAllByRole('button', { name })[0];
}

function getConfirmDialogButton(name: string) {
  const buttons = screen.getAllByRole('button', { name });
  return buttons[buttons.length - 1];
}

describe('PublishCard delete confirmation', () => {
  it('does not call onDelete immediately when clicking Delete', () => {
    const onDelete = vi.fn();

    render(() => (
      <PublishCard
        item={makeDraftItem()}
        onDelete={onDelete}
        onRetry={vi.fn()}
      />
    ));

    fireEvent.click(getCardActionButton('Delete'));

    expect(onDelete).not.toHaveBeenCalled();
  });

  it('shows confirmation dialog with danger title for drafts', () => {
    render(() => (
      <PublishCard
        item={makeDraftItem()}
        onDelete={vi.fn()}
        onRetry={vi.fn()}
      />
    ));

    expect(screen.getByText('Delete Poster')).toBeInTheDocument();
    expect(screen.getByText(/Are you sure you want to delete this poster/)).toBeInTheDocument();
  });

  it('shows "Remove Poster" title for published items', () => {
    render(() => (
      <PublishCard
        item={makePublishedItem()}
        onDelete={vi.fn()}
        onRetry={vi.fn()}
      />
    ));

    expect(screen.getByText('Remove Poster')).toBeInTheDocument();
    expect(screen.getByText(/Are you sure you want to remove this poster/)).toBeInTheDocument();
  });

  it('calls onDelete only after confirm button is clicked', () => {
    const onDelete = vi.fn();

    render(() => (
      <PublishCard
        item={makeDraftItem({ id: 'draft-42' })}
        onDelete={onDelete}
        onRetry={vi.fn()}
      />
    ));

    // Click the card-level Delete — should NOT trigger onDelete
    fireEvent.click(getCardActionButton('Delete'));
    expect(onDelete).not.toHaveBeenCalled();

    // Click the confirm dialog Delete — should trigger onDelete
    fireEvent.click(getConfirmDialogButton('Delete'));
    expect(onDelete).toHaveBeenCalledWith('draft-42');
  });

  it('does not call onDelete when cancel button is clicked', () => {
    const onDelete = vi.fn();

    render(() => (
      <PublishCard
        item={makeDraftItem()}
        onDelete={onDelete}
        onRetry={vi.fn()}
      />
    ));

    fireEvent.click(getCardActionButton('Delete'));
    fireEvent.click(screen.getByRole('button', { name: 'Cancel' }));

    expect(onDelete).not.toHaveBeenCalled();
  });
});
