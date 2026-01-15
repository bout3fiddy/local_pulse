import { render, screen, fireEvent } from '@solidjs/testing-library';
import type { JSX } from 'solid-js';
import { describe, expect, it, vi } from 'vitest';
import type { Draft } from '@/lib/api/drafts';
import DraftListItem from './DraftListItem';

vi.mock('@/lib/api/drafts', () => ({
  getDraftImageUrl: vi.fn().mockResolvedValue('https://example.com/draft.jpg'),
  fetchDraftMedia: vi.fn().mockResolvedValue([]),
}));

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => 'token',
}));

vi.mock('@/components/ui', () => ({
  ConfirmDialog: (props: { onConfirm?: () => void }) => (
    <div data-testid="confirm-dialog">
      <button aria-label="confirm-delete" onClick={() => props.onConfirm?.()}>
        Confirm
      </button>
    </div>
  ),
  Button: (props: { onClick?: (event: MouseEvent) => void; children?: JSX.Element }) => (
    <button onClick={(event) => props.onClick?.(event)}>{props.children}</button>
  ),
}));

describe('DraftListItem', () => {
  const baseDraft: Draft = {
    id: 'draft-1',
    image_storage_path: 'img',
    urls: [],
    ticket_url: null,
    location_hint: 'Venue',
    extra_context: null,
    user_email: 'user@example.com',
    created_at: '2026-01-01T00:00:00Z',
    updated_at: '2026-01-01T00:00:00Z',
  };

  it('renders failed state with retry and friendly status copy', () => {
    const onRetry = vi.fn();
    const onDelete = vi.fn();

    render(() => (
      <DraftListItem
        draft={{ ...baseDraft, status: 'failed', error_message: 'Processing error' }}
        isSelected={false}
        onClick={() => {}}
        onDelete={onDelete}
        onRetry={onRetry}
      />
    ));

    expect(screen.getByText('Needs retry')).toBeInTheDocument();
    fireEvent.click(screen.getByText('Retry'));
    expect(onRetry).toHaveBeenCalled();
    fireEvent.click(screen.getByLabelText('Delete draft'));
    fireEvent.click(screen.getByLabelText('confirm-delete'));
    expect(onDelete).toHaveBeenCalled();
  });

  it('shows processing label without retry button', () => {
    render(() => (
      <DraftListItem
        draft={{ ...baseDraft, status: 'processing' }}
        isSelected={false}
        onClick={() => {}}
        onDelete={() => {}}
      />
    ));

    expect(screen.getByText('Processing…')).toBeInTheDocument();
    expect(screen.queryByText('Retry')).toBeNull();
  });
});
