import { render, screen } from '@solidjs/testing-library';
import { Suspense } from 'solid-js';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import type { Draft } from '@/lib/api/drafts';
import DraftListItem from './DraftListItem';

const fetchDraftMediaMock = vi.fn();
const getDraftImageUrlMock = vi.fn();

vi.mock('@/lib/api/drafts', () => ({
  fetchDraftMedia: (draftId: string) => fetchDraftMediaMock(draftId),
  getDraftImageUrl: (draftId: string) => getDraftImageUrlMock(draftId),
}));

describe('DraftListItem', () => {
  const baseDraft: Draft = {
    id: 'draft-1',
    user_email: 'test@example.com',
    image_storage_path: null,
    urls: [],
    ticket_url: null,
    location_hint: null,
    extra_context: null,
    status: 'processing' as const,
    error_message: null,
    metadata: null,
    created_at: '2024-01-01T00:00:00Z',
    updated_at: '2024-01-02T00:00:00Z',
  };

  const buildDraft = (overrides: Partial<Draft> = {}) => ({
    ...baseDraft,
    ...overrides,
  });

  beforeEach(() => {
    fetchDraftMediaMock.mockReset();
    getDraftImageUrlMock.mockReset();
    fetchDraftMediaMock.mockResolvedValue([]);
    getDraftImageUrlMock.mockResolvedValue('');
  });

  it('does not suspend while preview is loading', () => {
    const pendingPreview = new Promise<never>(() => {});
    fetchDraftMediaMock.mockReturnValue(pendingPreview);
    getDraftImageUrlMock.mockReturnValue(pendingPreview);

    render(() => (
      <Suspense fallback={<div data-testid="fallback">Loading</div>}>
        <DraftListItem
          draft={buildDraft({ location_hint: 'Test draft' })}
          isSelected={false}
          onClick={() => undefined}
          onDelete={() => undefined}
          onRetry={() => undefined}
        />
      </Suspense>
    ));

    expect(screen.queryByTestId('fallback')).not.toBeInTheDocument();
  });

  it('prefers metadata event title over location hint', () => {
    render(() => (
      <DraftListItem
        draft={buildDraft({
          location_hint: 'Venue fallback',
          metadata: { event_title: 'Metadata Event Title' },
        })}
        isSelected={false}
        onClick={() => undefined}
        onDelete={() => undefined}
      />
    ));

    expect(screen.getByText('Metadata Event Title')).toBeInTheDocument();
    expect(screen.queryByText('Venue fallback')).not.toBeInTheDocument();
  });

  it('uses metadata title key fallback when event_title is absent', () => {
    render(() => (
      <DraftListItem
        draft={buildDraft({
          metadata: { title: 'Legacy Metadata Title' },
        })}
        isSelected={false}
        onClick={() => undefined}
        onDelete={() => undefined}
      />
    ));

    expect(screen.getByText('Legacy Metadata Title')).toBeInTheDocument();
    expect(screen.queryByText('Untitled draft')).not.toBeInTheDocument();
  });

  it('uses metadata poster_url fallback when media and image path are unavailable', async () => {
    fetchDraftMediaMock.mockResolvedValue([]);

    render(() => (
      <DraftListItem
        draft={buildDraft({
          image_storage_path: null,
          metadata: { poster_url: 'https://example.com/metadata-poster.jpg' },
        })}
        isSelected={false}
        onClick={() => undefined}
        onDelete={() => undefined}
      />
    ));

    const preview = await screen.findByAltText('Draft');
    expect(preview).toHaveAttribute('src', 'https://example.com/metadata-poster.jpg');
    expect(getDraftImageUrlMock).not.toHaveBeenCalled();
  });
});
