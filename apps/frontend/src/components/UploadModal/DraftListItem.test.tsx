import { render, screen } from '@solidjs/testing-library';
import { Suspense } from 'solid-js';
import { describe, expect, it, vi } from 'vitest';
import DraftListItem from './DraftListItem';

const pendingPreview = new Promise<never>(() => {});

vi.mock('@/lib/api/drafts', () => ({
  fetchDraftMedia: () => pendingPreview,
  getDraftImageUrl: () => pendingPreview,
}));

describe('DraftListItem', () => {
  it('does not suspend while preview is loading', () => {
    const draft = {
      id: 'draft-1',
      user_email: 'test@example.com',
      image_storage_path: null,
      urls: [],
      ticket_url: null,
      location_hint: 'Test draft',
      extra_context: null,
      status: 'processing' as const,
      error_message: null,
      metadata: null,
      created_at: '2024-01-01T00:00:00Z',
      updated_at: '2024-01-02T00:00:00Z',
    };

    render(() => (
      <Suspense fallback={<div data-testid="fallback">Loading</div>}>
        <DraftListItem
          draft={draft}
          isSelected={false}
          onClick={() => undefined}
          onDelete={() => undefined}
          onRetry={() => undefined}
        />
      </Suspense>
    ));

    expect(screen.queryByTestId('fallback')).not.toBeInTheDocument();
  });
});
