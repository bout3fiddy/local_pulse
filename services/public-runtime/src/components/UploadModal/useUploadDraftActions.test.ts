import { createSignal } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Draft } from '@/lib/api/drafts';
import type { UploadState } from './types';
import { useUploadDraftActions, type UploadDraftActionsOptions } from './useUploadDraftActions';

const fetchDraftMediaMock = vi.fn();
const fetchDraftsMock = vi.fn();
const deleteDraftMock = vi.fn();
const retryDraftMock = vi.fn();
const fetchEventDetailCachedMock = vi.fn();

vi.mock('@/lib/api/drafts', () => ({
  fetchDraftMedia: (...args: unknown[]) => fetchDraftMediaMock(...args),
  fetchDrafts: (...args: unknown[]) => fetchDraftsMock(...args),
  deleteDraft: (...args: unknown[]) => deleteDraftMock(...args),
  retryDraft: (...args: unknown[]) => retryDraftMock(...args),
}));

vi.mock('@/lib/cache/eventDetails', () => ({
  fetchEventDetailCached: (...args: unknown[]) => fetchEventDetailCachedMock(...args),
}));

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => 'mock-token',
  isAuthBypassed: () => false,
}));

vi.mock('@/lib/toast/runtime', () => ({
  showError: vi.fn(),
  showInfo: vi.fn(),
  showSuccess: vi.fn(),
}));

vi.mock('@/lib/toast/showErrorWithFallback', () => ({
  showErrorWithFallback: vi.fn(() => 'mock error message'),
}));

vi.mock('@/utils/event', () => ({
  createEventSummaryFallback: vi.fn(),
  createEventSummaryFromDetail: vi.fn(),
}));

const INITIAL_STATE: UploadState = {
  media: [],
  primaryMediaId: null,
  file: null,
  croppedBlob: null,
  previewUrl: null,
  urls: [],
  ticketUrl: '',
  locationHint: '',
  venuePlaceId: null,
  extraContext: '',
  uploading: false,
  progress: 0,
  error: null,
  posterId: null,
  draftId: null,
  imageStoragePath: null,
  draftStatus: null,
  draftError: null,
  draftMetadata: null,
};

function buildOptions(overrides: Partial<UploadDraftActionsOptions> = {}): UploadDraftActionsOptions {
  const [state, setState] = createSignal<UploadState>(INITIAL_STATE);
  const [selectedDraftId, setSelectedDraftId] = createSignal<string | null>(null);
  const [, setStep] = createSignal<string>('upload');
  const [, setViewMode] = createSignal<string>('empty');
  const [, setSidebarCollapsed] = createSignal(false);
  const [, setPreviewEvent] = createSignal(null);
  const [previewDraftId, setPreviewDraftId] = createSignal<string | null>(null);
  const [, setPostPublishReviewDraftId] = createSignal<string | null>(null);
  const [, setPostPublishLookupFailed] = createSignal(false);

  return {
    state,
    setState,
    setStep: setStep as never,
    selectedDraftId,
    setSelectedDraftId,
    setViewMode: setViewMode as never,
    setSidebarCollapsed,
    openPreview: vi.fn(),
    onOpenChange: vi.fn(),
    setPreviewEvent: setPreviewEvent as never,
    previewDraftId,
    setPreviewDraftId,
    refetchDrafts: vi.fn(),
    refetchPublishedPosters: vi.fn(),
    resetState: vi.fn(),
    triggerFilePicker: vi.fn(),
    setPostPublishReviewDraftId,
    setPostPublishLookupFailed,
    startBackgroundUpload: vi.fn(),
    initialState: INITIAL_STATE,
    ...overrides,
  };
}

function buildDraft(overrides: Partial<Draft> = {}): Draft {
  return {
    id: 'draft-1',
    user_email: 'test@example.com',
    urls: [],
    ticket_url: null,
    location_hint: null,
    extra_context: null,
    status: 'processing',
    error_message: null,
    metadata: null,
    created_at: '2024-01-01T00:00:00Z',
    updated_at: '2024-01-02T00:00:00Z',
    ...overrides,
  };
}

describe('useUploadDraftActions error handling', () => {
  let warnSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    fetchDraftMediaMock.mockReset();
    fetchDraftsMock.mockReset();
    deleteDraftMock.mockReset();
    retryDraftMock.mockReset();
    fetchEventDetailCachedMock.mockReset();
    warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => {});
  });

  afterEach(() => {
    warnSpy.mockRestore();
  });

  describe('handleSelectDraft', () => {
    it('warns when draft media fetch fails', async () => {
      const mediaError = new Error('Network error');
      fetchDraftMediaMock.mockRejectedValue(mediaError);

      const options = buildOptions();
      const { handleSelectDraft } = useUploadDraftActions(options);
      const draft = buildDraft();

      await handleSelectDraft(draft);

      expect(warnSpy).toHaveBeenCalledWith(
        'Draft media fetch failed:',
        mediaError
      );
    });

    it('proceeds to upload step with no media when fetch fails', async () => {
      fetchDraftMediaMock.mockRejectedValue(new Error('media fail'));

      const options = buildOptions();
      const { handleSelectDraft } = useUploadDraftActions(options);
      const draft = buildDraft();

      await handleSelectDraft(draft);

      expect(warnSpy).toHaveBeenCalledTimes(1);
    });
  });

  describe('handleRetryDraft', () => {
    it('warns when media fetch fails during retry', async () => {
      const mediaError = new Error('media fetch failed');
      retryDraftMock.mockResolvedValue(buildDraft());
      fetchDraftMediaMock.mockRejectedValue(mediaError);

      const options = buildOptions();
      const { handleRetryDraft } = useUploadDraftActions(options);

      await handleRetryDraft('draft-1');

      expect(warnSpy).toHaveBeenCalledWith(
        'Draft media fetch failed:',
        mediaError
      );
    });
  });

  describe('handleDeleteDraft', () => {
    it('treats 404 as already-gone and refetches drafts', async () => {
      const { ApiError } = await import('@/lib/api/client');
      deleteDraftMock.mockRejectedValue(new ApiError('Not found', 404));

      const refetchDrafts = vi.fn();
      const resetState = vi.fn();
      const options = buildOptions({ refetchDrafts, resetState });
      options.setState((s) => ({ ...s, draftId: 'draft-1' }));
      const { handleDeleteDraft } = useUploadDraftActions(options);

      await handleDeleteDraft('draft-1');

      expect(refetchDrafts).toHaveBeenCalled();
      expect(resetState).toHaveBeenCalled();
    });

    it('does not reset state when deleting a different draft on 404', async () => {
      const { ApiError } = await import('@/lib/api/client');
      deleteDraftMock.mockRejectedValue(new ApiError('Not found', 404));

      const refetchDrafts = vi.fn();
      const resetState = vi.fn();
      const options = buildOptions({ refetchDrafts, resetState });
      options.setState((s) => ({ ...s, draftId: 'other-draft' }));
      const { handleDeleteDraft } = useUploadDraftActions(options);

      await handleDeleteDraft('draft-1');

      expect(refetchDrafts).toHaveBeenCalled();
      expect(resetState).not.toHaveBeenCalled();
    });
  });
});
