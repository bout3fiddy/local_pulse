import { createSignal } from 'solid-js';
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest';
import type { UploadState } from './types';
import { useUploadProcessActions, type UploadProcessActionsOptions } from './useUploadProcessActions';

const uploadIngestionMediaMock = vi.fn();
const updateDraftMock = vi.fn();
const createDraftMock = vi.fn();
const showErrorMock = vi.fn();
const showInfoMock = vi.fn();

vi.mock('@/lib/api', () => ({
  uploadIngestionMedia: (...args: unknown[]) => uploadIngestionMediaMock(...args),
  ApiError: class ApiError extends Error {
    status: number;
    constructor(message: string, status: number) {
      super(message);
      this.status = status;
    }
  },
}));

vi.mock('@/lib/api/drafts', () => ({
  updateDraft: (...args: unknown[]) => updateDraftMock(...args),
  createDraft: (...args: unknown[]) => createDraftMock(...args),
}));

vi.mock('@/stores/auth', () => ({
  getAccessToken: () => 'mock-token',
}));

vi.mock('@/lib/toast/runtime', () => ({
  showError: (...args: unknown[]) => showErrorMock(...args),
  showInfo: (...args: unknown[]) => showInfoMock(...args),
}));

vi.mock('@/lib/toast/showErrorWithFallback', () => ({
  showErrorWithFallback: vi.fn(() => 'mock error message'),
}));

vi.mock('./uploadHelpers', () => ({
  buildUploadFormData: vi.fn(() => new FormData()),
  resolveUploadMedia: vi.fn(() => Promise.resolve([])),
}));

vi.mock('./draftHelpers', () => ({
  buildDraftPayload: vi.fn(() => ({})),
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
  draftId: 'draft-1',
  imageStoragePath: null,
  draftStatus: null,
  draftError: null,
  draftMetadata: null,
};

function buildOptions(overrides: Partial<UploadProcessActionsOptions> = {}): UploadProcessActionsOptions {
  const [state, setState] = createSignal<UploadState>(INITIAL_STATE);

  return {
    state,
    setState,
    persistDraftMedia: vi.fn().mockResolvedValue(undefined),
    refetchDrafts: vi.fn(),
    handleClose: vi.fn(),
    ...overrides,
  };
}

describe('useUploadProcessActions error handling', () => {
  let warnSpy: ReturnType<typeof vi.spyOn>;

  beforeEach(() => {
    uploadIngestionMediaMock.mockReset();
    updateDraftMock.mockReset();
    createDraftMock.mockReset();
    showErrorMock.mockReset();
    showInfoMock.mockReset();
    warnSpy = vi.spyOn(console, 'warn').mockImplementation(() => {});
  });

  afterEach(() => {
    warnSpy.mockRestore();
  });

  describe('startBackgroundUpload', () => {
    it('warns when draft status update fails after upload failure', async () => {
      const uploadError = new Error('Upload failed');
      const updateError = new Error('Status update failed');
      uploadIngestionMediaMock.mockRejectedValue(uploadError);
      updateDraftMock.mockRejectedValue(updateError);

      const options = buildOptions();
      const { startBackgroundUpload } = useUploadProcessActions(options);

      await startBackgroundUpload('draft-1', 'mock-token');

      expect(warnSpy).toHaveBeenCalledWith(
        'Failed to update draft status after upload failure:',
        updateError
      );
    });

    it('does not warn when draft status update succeeds after upload failure', async () => {
      const uploadError = new Error('Upload failed');
      uploadIngestionMediaMock.mockRejectedValue(uploadError);
      updateDraftMock.mockResolvedValue(undefined);

      const options = buildOptions();
      const { startBackgroundUpload } = useUploadProcessActions(options);

      await startBackgroundUpload('draft-1', 'mock-token');

      expect(warnSpy).not.toHaveBeenCalled();
    });
  });
});
