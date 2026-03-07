import { createSignal } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { Draft } from '@/lib/api/drafts';
import type { UploadState } from './types';
import { useUploadDraftActions, type UploadDraftActionsOptions } from './useUploadDraftActions';

const fetchDraftMediaMock = vi.fn();
const getDraftImageUrlMock = vi.fn();
const fetchDraftsMock = vi.fn();
const deleteDraftMock = vi.fn();
const retryDraftMock = vi.fn();
const fetchEventDetailCachedMock = vi.fn();

vi.mock('@/lib/api/drafts', () => ({
  fetchDraftMedia: (...args: unknown[]) => fetchDraftMediaMock(...args),
  getDraftImageUrl: (...args: unknown[]) => getDraftImageUrlMock(...args),
  fetchDrafts: (...args: unknown[]) => fetchDraftsMock(...args),
  deleteDraft: (...args: unknown[]) => deleteDraftMock(...args),
  retryDraft: (...args: unknown[]) => retryDraftMock(...args),
}));

vi.mock('@/lib/cache/eventDetails', () => ({
  fetchEventDetailCached: (...args: unknown[]) => fetchEventDetailCachedMock(...args),
}));

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => 'mock-token',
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
    image_storage_path: null,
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
    getDraftImageUrlMock.mockReset();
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
    it('warns and falls back when draft media fetch fails', async () => {
      const mediaError = new Error('Network error');
      fetchDraftMediaMock.mockRejectedValue(mediaError);

      const options = buildOptions();
      const { handleSelectDraft } = useUploadDraftActions(options);
      const draft = buildDraft();

      await handleSelectDraft(draft);

      expect(warnSpy).toHaveBeenCalledWith(
        'Draft media fetch failed, falling back to legacy image path:',
        mediaError
      );
    });

    it('warns and continues when legacy image URL fetch fails', async () => {
      const imageError = new Error('Storage unavailable');
      fetchDraftMediaMock.mockRejectedValue(new Error('media fail'));
      getDraftImageUrlMock.mockRejectedValue(imageError);

      const options = buildOptions();
      const { handleSelectDraft } = useUploadDraftActions(options);
      const draft = buildDraft({ image_storage_path: 'path/to/image.jpg' });

      await handleSelectDraft(draft);

      expect(warnSpy).toHaveBeenCalledWith(
        'Draft image URL fetch failed, continuing without preview:',
        imageError
      );
    });

    it('proceeds to upload step with no media when both fetches fail', async () => {
      fetchDraftMediaMock.mockRejectedValue(new Error('media fail'));
      getDraftImageUrlMock.mockRejectedValue(new Error('image fail'));

      const options = buildOptions();
      const { handleSelectDraft } = useUploadDraftActions(options);
      const draft = buildDraft({ image_storage_path: 'path/to/image.jpg' });

      await handleSelectDraft(draft);

      expect(warnSpy).toHaveBeenCalledTimes(2);
    });
  });

  describe('handleRetryDraft', () => {
    it('warns when media fetch fails during retry', async () => {
      const mediaError = new Error('media fetch failed');
      retryDraftMock.mockResolvedValue(
        buildDraft({ image_storage_path: 'path/img.jpg' })
      );
      fetchDraftMediaMock.mockRejectedValue(mediaError);
      getDraftImageUrlMock.mockResolvedValue('https://cdn.example/img.jpg');

      const options = buildOptions();
      const { handleRetryDraft } = useUploadDraftActions(options);

      await handleRetryDraft('draft-1');

      expect(warnSpy).toHaveBeenCalledWith(
        'Draft media fetch failed, falling back to legacy image path:',
        mediaError
      );
    });
  });
});
