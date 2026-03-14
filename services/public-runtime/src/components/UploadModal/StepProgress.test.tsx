import { render, waitFor } from '@solidjs/testing-library';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import StepProgress from './StepProgress';
import type { UploadMediaItem } from './types';

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => 'token-123',
  isAuthBypassed: () => false,
}));

vi.mock('@/lib/api/drafts', () => ({
  deleteDraft: vi.fn(),
}));

vi.mock('@/utils/posterEvents', () => ({
  dispatchPosterPublished: vi.fn(),
}));

vi.mock('@/lib/telemetry', () => ({
  submitUploadCompletedTelemetry: vi.fn(),
  submitUploadStartedTelemetry: vi.fn(),
}));

vi.mock('@/components/ui', () => ({
  Button: (props: { onClick?: () => void; children: string }) => (
    <button type="button" onClick={props.onClick}>
      {props.children}
    </button>
  ),
}));

vi.mock('./EnrichmentProgress', () => ({
  default: () => <div data-testid="enrichment-progress" />,
}));

describe('StepProgress', () => {
  beforeEach(() => {
    vi.useFakeTimers();
    const fetchMock = vi.fn();
    globalThis.fetch = fetchMock as typeof fetch;
  });

  afterEach(() => {
    vi.useRealTimers();
    vi.restoreAllMocks();
  });

  it('surfaces failed enrichment status and stops polling', async () => {
    const onUpdate = vi.fn();

    const fetchMock = globalThis.fetch as unknown as ReturnType<typeof vi.fn>;
    fetchMock
      .mockResolvedValueOnce({
        ok: true,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => ({ poster_id: 'poster-1' }),
      })
      .mockResolvedValueOnce({
        ok: true,
        headers: new Headers({ 'content-type': 'application/json' }),
        json: async () => ({
          poster_id: 'poster-1',
          status: 'failed',
          is_ready: false,
          is_processing: false,
          is_rejected: false,
          rejection_reason: null,
          is_failed: true,
          failed_reason: 'Pre-enrichment failed',
          title: null,
        }),
      });

    const file = new File(['image'], 'poster.png', { type: 'image/png' });
    const media: UploadMediaItem[] = [
      {
        id: 'media-1',
        file,
        previewUrl: 'blob:preview',
        storagePath: null,
        mediaType: 'image',
        sortOrder: 0,
        isPrimary: true,
        draftMediaId: null,
      },
    ];

    render(() => (
      <StepProgress
        state={{
          media,
          primaryMediaId: 'media-1',
          file,
          croppedBlob: null,
          previewUrl: null,
          urls: [],
          ticketUrl: '',
          locationHint: '',
          venuePlaceId: null,
          extraContext: '',
          uploading: true,
          progress: 0,
          error: null,
          posterId: null,
          draftId: null,
          imageStoragePath: null,
          draftStatus: null,
          draftError: null,
          draftMetadata: null,
        }}
        onUpdate={onUpdate}
        onNext={vi.fn()}
        onBack={vi.fn()}
        onClose={vi.fn()}
        draftId={null}
        onDraftRemoved={vi.fn()}
      />
    ));

    await vi.advanceTimersByTimeAsync(2000);

    await waitFor(() => {
      expect(onUpdate).toHaveBeenCalledWith(
        expect.objectContaining({
          error: 'Pre-enrichment failed',
          uploading: false,
        })
      );
    });
  });
});
