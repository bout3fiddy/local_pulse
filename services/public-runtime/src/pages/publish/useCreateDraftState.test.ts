import { createRoot } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import { ApiError } from '@/lib/api/client';
import type { ApiErrorBody } from '@/lib/api/clientRequestUtils';
import { resetMockToastStore, toastStoreMock } from '@/test-utils/mockToast';
import type { FlowState } from './useCreateDraftState';

const mockNavigate = vi.fn();
const mockUseParams = vi.fn<() => { draftId?: string }>(() => ({}));
const mockUseAuth = vi.fn(() => ({
  initialized: () => true,
  isAuthenticated: () => true,
}));

vi.mock('@solidjs/router', () => ({
  useNavigate: () => mockNavigate,
  useParams: () => mockUseParams(),
}));

vi.mock('@/stores/auth', () => ({
  useAuth: () => mockUseAuth(),
}));

vi.mock('@/lib/toast/runtime', async () => (await import('@/test-utils/mockToast')).mockToastStore());

const mockShowErrorWithFallback = vi.fn();
vi.mock('@/lib/toast/showErrorWithFallback', () => ({
  showErrorWithFallback: (err: unknown, fallback: string, onError: (m: string) => void) => {
    mockShowErrorWithFallback(err, fallback, onError);
    onError(fallback);
    return fallback;
  },
}));

const mockCreateDraft = vi.fn();
const mockUpdateDraft = vi.fn();
const mockFetchDraft = vi.fn();
const mockPublishDraft = vi.fn();
const mockUploadDraftMedia = vi.fn();
const mockSyncDraftMedia = vi.fn();
const mockDeleteDraftMedia = vi.fn();

vi.mock('@/lib/api/drafts', () => ({
  createDraft: (...a: unknown[]) => mockCreateDraft(...a),
  updateDraft: (...a: unknown[]) => mockUpdateDraft(...a),
  fetchDraft: (...a: unknown[]) => mockFetchDraft(...a),
  publishDraft: (...a: unknown[]) => mockPublishDraft(...a),
  uploadDraftMedia: (...a: unknown[]) => mockUploadDraftMedia(...a),
  syncDraftMedia: (...a: unknown[]) => mockSyncDraftMedia(...a),
  deleteDraftMedia: (...a: unknown[]) => mockDeleteDraftMedia(...a),
}));

vi.mock('@/components/UploadModal/uploadStateUtils', () => ({
  loadDraftMedia: vi.fn().mockResolvedValue([]),
  buildMediaItem: vi.fn((file: File, sortOrder: number) => ({
    id: `mock-${sortOrder}`,
    file,
    sortOrder,
    isPrimary: sortOrder === 0,
    mediaType: 'image' as const,
    previewUrl: 'blob:mock',
    draftMediaId: null,
    storagePath: null,
    cropData: null,
  })),
  revokeMediaPreview: vi.fn(),
  syncMediaState: vi.fn(
    (media: Array<{ id: string; isPrimary: boolean }>, primaryId: string | null) => ({
      updatedMedia: media,
      nextPrimaryId: primaryId ?? media[0]?.id ?? null,
    }),
  ),
}));

vi.mock('@/utils/fileValidation', () => ({
  validateMediaSelection: vi.fn(() => null),
  validateMediaFile: vi.fn(() => null),
}));

// Imported AFTER mocks are registered
import { useCreateDraftState } from './useCreateDraftState';

type HookApi = ReturnType<typeof useCreateDraftState>;

const flushPromises = async () => {
  for (let i = 0; i < 6; i += 1) {
    await Promise.resolve();
  }
};

// Roots are tracked so afterEach disposes them even when a test throws mid-assertion.
const liveDisposers: Array<() => void> = [];

const makeHook = (): { api: HookApi; flow: () => FlowState } => {
  let api!: HookApi;
  createRoot((dispose) => {
    liveDisposers.push(dispose);
    api = useCreateDraftState();
  });
  return { api, flow: () => api.flowState() };
};

const seedPublishableDraft = (api: HookApi) => {
  api.updateEventData({
    title: 'My Event',
    venue_name: 'Paradiso',
    event_datetime_ranges: [{ start: '2030-01-01T20:00:00+01:00', stop: null }],
  });
  api.handleFilesAdded([new File(['x'], 'poster.png', { type: 'image/png' })]);
};

let uploadSeq = 0;

describe('useCreateDraftState.handlePublish', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    resetMockToastStore();
    vi.clearAllTimers();
    uploadSeq = 0;
    mockUseParams.mockReturnValue({});
    mockCreateDraft.mockResolvedValue({ id: 'draft-1' });
    mockUpdateDraft.mockResolvedValue({});
    mockSyncDraftMedia.mockResolvedValue({});
    mockUploadDraftMedia.mockImplementation(async () => {
      uploadSeq += 1;
      return { id: `media-${uploadSeq}`, storage_path: `path/${uploadSeq}` };
    });
    mockPublishDraft.mockReset();
  });

  afterEach(() => {
    while (liveDisposers.length > 0) liveDisposers.pop()?.();
  });

  it('blocks publish and toasts when required fields are missing', async () => {
    const { api, flow } = makeHook();
    expect(api.canPublish()).toBe(false);

    await api.handlePublish();

    expect(toastStoreMock.showError).toHaveBeenCalledWith(
      expect.stringMatching(/title|venue|date|poster/i),
    );
    expect(mockPublishDraft).not.toHaveBeenCalled();
    expect(flow().publishing).toBe(false);
  });

  it('navigates to the event url on successful publish', async () => {
    mockPublishDraft.mockResolvedValue({ event_url: '/e/my-event-slug' });
    const { api, flow } = makeHook();
    seedPublishableDraft(api);

    await api.handlePublish();
    await flushPromises();

    expect(mockCreateDraft).toHaveBeenCalledTimes(1);
    expect(mockPublishDraft).toHaveBeenCalledWith('draft-1');
    expect(toastStoreMock.showSuccess).toHaveBeenCalledWith('Published');
    expect(mockNavigate).toHaveBeenCalledWith('/e/my-event-slug');
    expect(flow().rejection).toBeNull();
    expect(flow().publishError).toBeNull();
  });

  it('maps safety_rejected ApiError to a structured rejection on flowState', async () => {
    mockPublishDraft.mockRejectedValue(
      new ApiError('rejected', 422, {
        detail: {
          error: 'safety_rejected',
          details: {
            field: 'title',
            reason: 'nsfw_title',
            explanation: 'Title contains disallowed content.',
          },
        },
      } as unknown as ApiErrorBody),
    );
    const { api, flow } = makeHook();
    seedPublishableDraft(api);

    await api.handlePublish();
    await flushPromises();

    const snapshot = flow();
    expect(snapshot.publishing).toBe(false);
    expect(snapshot.rejection).toEqual({
      field: 'title',
      reason: 'nsfw_title',
      explanation: 'Title contains disallowed content.',
    });
    expect(toastStoreMock.showError).toHaveBeenCalledWith(
      expect.stringMatching(/nsfw_title|rejected/i),
    );
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it('surfaces duplicate_event poster_id in the toast', async () => {
    mockPublishDraft.mockRejectedValue(
      new ApiError('duplicate', 409, {
        detail: {
          error: 'duplicate_event',
          details: { poster_id: 'poster-xyz' },
        },
      } as unknown as ApiErrorBody),
    );
    const { api, flow } = makeHook();
    seedPublishableDraft(api);

    await api.handlePublish();
    await flushPromises();

    expect(flow().publishing).toBe(false);
    expect(flow().rejection).toBeNull();
    expect(toastStoreMock.showError).toHaveBeenCalledWith(
      expect.stringContaining('poster-xyz'),
    );
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it('falls back to generic publishError + showErrorWithFallback on unknown error', async () => {
    const boom = new Error('kaboom');
    mockPublishDraft.mockRejectedValue(boom);
    const { api, flow } = makeHook();
    seedPublishableDraft(api);

    await api.handlePublish();
    await flushPromises();

    expect(flow().publishing).toBe(false);
    expect(flow().publishError).toBe('Publish failed');
    expect(mockShowErrorWithFallback).toHaveBeenCalledWith(boom, 'Publish failed', expect.any(Function));
    expect(mockNavigate).not.toHaveBeenCalled();
  });

  it('aborts publish when initial saveDraft resolves to null (e.g. network failure)', async () => {
    mockCreateDraft.mockRejectedValue(new Error('offline'));
    const { api, flow } = makeHook();
    seedPublishableDraft(api);

    await api.handlePublish();
    await flushPromises();

    expect(mockPublishDraft).not.toHaveBeenCalled();
    expect(flow().publishing).toBe(false);
  });
});
