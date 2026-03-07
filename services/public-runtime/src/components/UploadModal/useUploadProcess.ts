import { createSignal, onCleanup, onMount } from 'solid-js';
import type { Accessor, Setter } from 'solid-js';
import { getAccessToken } from '@/stores/auth';
import { showError, showInfo } from '@/lib/toast/runtime';
import { showErrorWithFallback } from '@/lib/toast/showErrorWithFallback';
import { createDraft, deleteDraft, updateDraft } from '@/lib/api/drafts';
import {
  ApiError,
  fetchPosterStatus,
  uploadIngestionMedia,
  type IngestionUploadResponse,
} from '@/lib/api';
import { submitUploadCompletedTelemetry, submitUploadStartedTelemetry } from '@/lib/telemetry';
import { dispatchPosterPublished } from '@/utils/posterEvents';
import { buildUploadFormData, resolveUploadMedia } from './uploadHelpers';
import { buildDraftPayload } from './draftHelpers';
import type { UploadState } from './types';

// --- Process Actions ---

export interface UploadProcessActionsOptions {
  state: Accessor<UploadState>;
  setState: Setter<UploadState>;
  persistDraftMedia: (draftId: string) => Promise<void>;
  refetchDrafts: () => void;
  handleClose: () => void;
}

export function useUploadProcessActions(options: UploadProcessActionsOptions) {
  const startBackgroundUpload = async (
    draftId: string,
    token: string,
    uploadState: UploadState | null = null
  ) => {
    try {
      const currentState = uploadState ?? options.state();
      const resolvedMedia = await resolveUploadMedia(currentState, {
        previewErrorMessage: 'Failed to fetch draft media',
      });
      const formData = buildUploadFormData(currentState, resolvedMedia, draftId);

      await uploadIngestionMedia(formData, token);
      options.refetchDrafts();
    } catch (err) {
      if (err instanceof ApiError && err.status === 499) {
        return;
      }
      if (err instanceof ApiError && err.status === 408) {
        showInfo('Upload is taking longer than expected. We\u2019ll keep processing in the background.');
        options.refetchDrafts();
        return;
      }
      const message = showErrorWithFallback(err, 'Background upload failed', showError);
      try {
        await updateDraft(draftId, { status: 'failed', error_message: message });
        if (options.state().draftId === draftId) {
          options.setState((prev) => ({ ...prev, draftStatus: 'failed', draftError: message }));
        }
      } catch (secondaryErr) {
        console.warn('Failed to update draft status after upload failure:', secondaryErr);
      }
    }
  };

  const handleProcess = async () => {
    const token = getAccessToken();
    if (!token) {
      showError('Please sign in to upload posters');
      return;
    }

    let draftId = options.state().draftId;
    try {
      if (!draftId) {
        const draftData = buildDraftPayload(options.state());
        const draft = await createDraft({ ...draftData, status: 'processing' });
        draftId = draft.id;
        options.setState((prev) => ({ ...prev, draftId: draft.id, draftStatus: 'processing' }));
      }

      await options.persistDraftMedia(draftId);

      const draftData = buildDraftPayload(options.state());
      await updateDraft(draftId, { ...draftData, status: 'processing', error_message: null });
      options.setState((prev) => ({ ...prev, draftStatus: 'processing', draftError: null }));

      const uploadState = options.state();
      void startBackgroundUpload(draftId, token, uploadState);

      showInfo("We're extracting event details - we'll let you know when it's ready");
      options.refetchDrafts();
      options.handleClose();
    } catch (err) {
      const message = showErrorWithFallback(err, 'Failed to start processing', showError);
      if (draftId) {
        options.setState((prev) => ({ ...prev, draftStatus: 'failed', draftError: message }));
      }
    }
  };

  return {
    handleProcess,
    startBackgroundUpload,
  };
}

// --- Progress Flow ---

const ERROR_MESSAGES: Record<string, string> = {
  'Not authenticated': 'Please sign in to upload posters',
  'No media to upload': 'No media selected. Please go back and select a file',
  'Failed to fetch': 'Network error. Please check your connection and try again',
  NetworkError: 'Network error. Please check your connection and try again',
  'Request timeout': 'Upload is taking longer than expected. Please try again shortly.',
  '401': 'Your session has expired. Please sign in again',
  '403': 'You do not have permission to upload posters',
  '413': 'Image is too large. Please use a smaller image (max 20MB)',
  '415': 'Unsupported image format. Please use JPEG or PNG',
  '429': 'Too many uploads. Please wait a moment and try again',
  '500': 'Server error. Our team has been notified. Please try again later',
  '502': 'Server is temporarily unavailable. Please try again in a moment',
  '503': 'Service is temporarily unavailable. Please try again in a moment',
};

const POLL_INTERVAL_MS = 2000;
const MAX_POLL_TIME_MS = 120000;
const UPLOAD_SOURCE_MODAL = 'upload_modal';
const PROCESSING_TIMEOUT_MESSAGE =
  'Processing is taking longer than expected. Your poster will be processed in the background.';

type UploadProgressPhase = 'uploading' | 'processing' | 'complete' | 'rejected';

interface UseUploadProgressFlowOptions {
  getState: Accessor<UploadState>;
  getDraftId: Accessor<string | null>;
  onUpdate: (updates: Partial<UploadState>) => void;
  onNext: () => void;
  onDraftRemoved: (draftId: string) => void;
}

function getFriendlyError(error: string): string {
  if (ERROR_MESSAGES[error]) {
    return ERROR_MESSAGES[error];
  }

  for (const [key, message] of Object.entries(ERROR_MESSAGES)) {
    if (error.includes(key)) {
      return message;
    }
  }

  if (error.toLowerCase().includes('network') || error.toLowerCase().includes('fetch')) {
    return ERROR_MESSAGES['Failed to fetch'];
  }

  return error.length > 100 ? `${error.slice(0, 100)}...` : error;
}

export function useUploadProgressFlow(options: UseUploadProgressFlowOptions): {
  phase: Accessor<UploadProgressPhase>;
  statusMessage: Accessor<string>;
  retryUpload: () => void;
} {
  const [phase, setPhase] = createSignal<UploadProgressPhase>('uploading');
  const [statusMessage, setStatusMessage] = createSignal('');
  let pollTimeout: ReturnType<typeof setTimeout> | null = null;
  let pollStartTime: number | null = null;
  let pollingActive = true;
  let uploadController: AbortController | null = null;

  const clearPollTimeout = (): void => {
    if (!pollTimeout) {
      return;
    }
    clearTimeout(pollTimeout);
    pollTimeout = null;
  };

  const maybeSetProcessingTimeoutError = (): boolean => {
    if (!pollStartTime || Date.now() - pollStartTime <= MAX_POLL_TIME_MS) {
      return false;
    }
    options.onUpdate({
      error: PROCESSING_TIMEOUT_MESSAGE,
      uploading: false,
    });
    return true;
  };

  const scheduleNextPoll = (posterId: string, token: string): void => {
    if (!pollingActive) return;
    clearPollTimeout();
    pollTimeout = setTimeout(() => {
      void pollOnce(posterId, token);
    }, POLL_INTERVAL_MS);
  };

  const pollOnce = async (posterId: string, token: string): Promise<void> => {
    if (!pollingActive) return;

    try {
      const status = await fetchPosterStatus(posterId, token);

      if (!pollingActive) return;

      if (status.status === 'pending_enrichment') {
        options.onUpdate({ progress: 70 });
        setStatusMessage('analyzing and enriching event data...');
      } else if (status.status === 'enriched') {
        options.onUpdate({ progress: 90 });
        setStatusMessage('finalizing poster card...');
      } else if (status.status === 'compiled') {
        setPhase('complete');
        options.onUpdate({ progress: 100, uploading: false });
        dispatchPosterPublished(status.poster_id);
        void submitUploadCompletedTelemetry(status.poster_id);

        const draftId = options.getDraftId();
        if (draftId) {
          try {
            await deleteDraft(draftId);
          } catch {
            // Draft deletion failure is non-critical; refreshed lists reconcile state.
          }
          options.onDraftRemoved(draftId);
        }

        options.onUpdate({ draftId: null });
        options.onNext();
        return;
      } else if (status.is_rejected) {
        setPhase('rejected');
        options.onUpdate({
          error: status.rejection_reason || 'Poster was rejected',
          uploading: false,
        });
        return;
      } else if (status.is_failed || status.status === 'failed') {
        options.onUpdate({
          error: status.failed_reason || 'Upload failed during enrichment.',
          uploading: false,
        });
        return;
      }

      if (maybeSetProcessingTimeoutError()) {
        return;
      }
    } catch {
      // Status check failures are retriable; only surface after timeout.
      if (maybeSetProcessingTimeoutError()) {
        return;
      }
    }

    scheduleNextPoll(posterId, token);
  };

  const startPolling = (posterId: string, token: string): void => {
    pollStartTime = Date.now();
    setPhase('processing');
    options.onUpdate({ progress: 50 });
    scheduleNextPoll(posterId, token);
  };

  const uploadPoster = async (signal?: AbortSignal): Promise<void> => {
    const token = getAccessToken();
    if (!token) {
      options.onUpdate({ error: 'Not authenticated', uploading: false });
      return;
    }

    options.onUpdate({ uploading: true, progress: 0, error: null });
    setPhase('uploading');
    void submitUploadStartedTelemetry(UPLOAD_SOURCE_MODAL);

    try {
      const resolved = await resolveUploadMedia(options.getState(), {
        previewErrorMessage: 'Failed to load draft media. Please try selecting new files.',
      });
      const formData = buildUploadFormData(options.getState(), resolved);

      options.onUpdate({ progress: 10 });

      let result: IngestionUploadResponse;
      try {
        result = await uploadIngestionMedia(formData, token, { signal });
      } finally {
        options.onUpdate({ progress: 40 });
      }

      options.onUpdate({
        posterId: result.poster_id,
      });

      startPolling(result.poster_id, token);
    } catch (err) {
      if (err instanceof ApiError && err.status === 499) {
        return;
      }

      const rawError = err instanceof Error ? err.message : 'Upload failed';
      options.onUpdate({
        error: getFriendlyError(rawError),
        uploading: false,
      });
    }
  };

  onMount(async () => {
    uploadController = new AbortController();
    await uploadPoster(uploadController.signal);
  });

  onCleanup(() => {
    pollingActive = false;
    clearPollTimeout();
    if (uploadController) {
      uploadController.abort();
      uploadController = null;
    }
  });

  return {
    phase,
    statusMessage,
    retryUpload: () => {
      void uploadPoster();
    },
  };
}
