import { onMount, onCleanup, createSignal } from 'solid-js';
import { getAccessToken } from '@stores/auth';
import type { StepProps } from './types';
import { Button } from '@/components/ui';
import EnrichmentProgress from './EnrichmentProgress';
import { deleteDraft } from '@lib/api/drafts';
import { dispatchPosterPublished } from '@/utils/posterEvents';
import { submitUploadCompletedTelemetry, submitUploadStartedTelemetry } from '@/lib/telemetry';

interface StepProgressProps extends StepProps {
  draftId: string | null;
  onDraftRemoved: (draftId: string) => void;
}

const ERROR_MESSAGES: Record<string, string> = {
  'Not authenticated': 'Please sign in to upload posters',
  'No image to upload': 'No image selected. Please go back and select an image',
  'Failed to fetch': 'Network error. Please check your connection and try again',
  'NetworkError': 'Network error. Please check your connection and try again',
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
const MAX_POLL_TIME_MS = 120000; // 2 minutes max
const UPLOAD_SOURCE_MODAL = 'upload_modal';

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

interface PosterStatus {
  poster_id: string;
  status: string;
  is_ready: boolean;
  is_processing: boolean;
  is_rejected: boolean;
  rejection_reason: string | null;
  is_failed: boolean;
  failed_reason: string | null;
  title: string | null;
}

async function checkPosterStatus(posterId: string, token: string): Promise<PosterStatus> {
  const response = await fetch(`/api/poster/${posterId}/status`, {
    headers: {
      Authorization: `Bearer ${token}`,
    },
  });

  if (!response.ok) {
    throw new Error(`Status check failed: ${response.status}`);
  }

  return response.json();
}

function StepProgress(props: StepProgressProps) {
  const [phase, setPhase] = createSignal<'uploading' | 'processing' | 'complete' | 'rejected'>('uploading');
  const [statusMessage, setStatusMessage] = createSignal('');
  let pollTimeout: ReturnType<typeof setTimeout> | null = null;
  let pollStartTime: number | null = null;
  let pollingActive = true;

  onMount(async () => {
    await uploadPoster();
  });

  onCleanup(() => {
    pollingActive = false;
    if (pollTimeout) {
      clearTimeout(pollTimeout);
    }
  });

  const scheduleNextPoll = (posterId: string, token: string) => {
    if (!pollingActive) return;
    if (pollTimeout) {
      clearTimeout(pollTimeout);
    }
    pollTimeout = setTimeout(() => {
      void pollOnce(posterId, token);
    }, POLL_INTERVAL_MS);
  };

  const pollOnce = async (posterId: string, token: string) => {
    if (!pollingActive) return;

    try {
      const status = await checkPosterStatus(posterId, token);

      if (!pollingActive) return;

      if (status.status === 'pending_enrichment') {
        props.onUpdate({ progress: 70 });
        setStatusMessage('analyzing and enriching event data...');
      } else if (status.status === 'enriched') {
        props.onUpdate({ progress: 90 });
        setStatusMessage('finalizing poster card...');
      } else if (status.status === 'compiled') {
        // Success!
        setPhase('complete');
        props.onUpdate({ progress: 100, uploading: false });
        dispatchPosterPublished(status.poster_id);
        void submitUploadCompletedTelemetry(status.poster_id);

        // Delete draft on successful upload
        if (props.draftId) {
          try {
            await deleteDraft(props.draftId);
          } catch {
            // Draft deletion failed - not critical
          }
          props.onDraftRemoved(props.draftId);
        }

        props.onUpdate({ draftId: null });
        props.onNext();
        return;
      } else if (status.is_rejected) {
        // Poster was rejected
        setPhase('rejected');
        props.onUpdate({
          error: status.rejection_reason || 'Poster was rejected',
          uploading: false,
        });
        return;
      } else if (status.is_failed || status.status === 'failed') {
        props.onUpdate({
          error: status.failed_reason || 'Upload failed during enrichment.',
          uploading: false,
        });
        return;
      }

      if (pollStartTime && Date.now() - pollStartTime > MAX_POLL_TIME_MS) {
        props.onUpdate({
          error: 'Processing is taking longer than expected. Your poster will be processed in the background.',
          uploading: false,
        });
        return;
      }
    } catch {
      // Status check failed - retrying is safe because uploads can be transiently unavailable.
      if (pollStartTime && Date.now() - pollStartTime > MAX_POLL_TIME_MS) {
        props.onUpdate({
          error: 'Processing is taking longer than expected. Your poster will be processed in the background.',
          uploading: false,
        });
        return;
      }
    }

    scheduleNextPoll(posterId, token);
  };

  const startPolling = (posterId: string, token: string) => {
    pollStartTime = Date.now();
    setPhase('processing');
    props.onUpdate({ progress: 50 });
    scheduleNextPoll(posterId, token);
  };

  const uploadPoster = async () => {
    const token = getAccessToken();
    if (!token) {
      props.onUpdate({ error: 'Not authenticated', uploading: false });
      return;
    }

    props.onUpdate({ uploading: true, progress: 0, error: null });
    setPhase('uploading');
    void submitUploadStartedTelemetry(UPLOAD_SOURCE_MODAL);

    try {
      const formData = new FormData();

      // Get image blob - either from crop, file selection, or fetch from storage (drafts)
      let imageBlob: Blob | File | null = props.state.croppedBlob || props.state.file;

      // For drafts: if no blob/file but we have a previewUrl (signed storage URL), fetch it
      if (!imageBlob && props.state.previewUrl && props.state.imageStoragePath) {
        try {
          const response = await fetch(props.state.previewUrl);
          if (!response.ok) {
            throw new Error('Failed to fetch draft image');
          }
          imageBlob = await response.blob();
        } catch {
          throw new Error('Failed to load draft image. Please try selecting a new image.');
        }
      }

      if (!imageBlob) {
        throw new Error('No image to upload');
      }

      formData.append('file', imageBlob, props.state.file?.name || 'poster.jpg');

      if (props.state.urls.length > 0) {
        formData.append('user_provided_urls', JSON.stringify(props.state.urls));
      }
      if (props.state.ticketUrl) {
        formData.append('ticketing_url', props.state.ticketUrl);
      }
      if (props.state.locationHint) {
        formData.append('location_hint', props.state.locationHint);
      }
      if (props.state.venuePlaceId) {
        formData.append('venue_place_id', props.state.venuePlaceId);
      }
      if (props.state.extraContext) {
        formData.append('extra_context', props.state.extraContext);
      }

      props.onUpdate({ progress: 10 });

      const response = await fetch('/ingestion/api/v1/upload', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
        },
        body: formData,
      });

      props.onUpdate({ progress: 40 });

      if (!response.ok) {
        const text = await response.text();
        let errorDetail = 'Upload failed';
        try {
          const error = JSON.parse(text);
          errorDetail = error.detail || errorDetail;
        } catch {}
        throw new Error(errorDetail);
      }

      const result = await response.json();

      props.onUpdate({
        posterId: result.poster_id,
      });

      // Start polling for enrichment completion
      startPolling(result.poster_id, token);

    } catch (err) {
      const rawError = err instanceof Error ? err.message : 'Upload failed';
      props.onUpdate({
        error: getFriendlyError(rawError),
        uploading: false,
      });
    }
  };

  const progressWidth = () => `${props.state.progress}%`;

  return (
    <div class="p-6">
      <div class="flex flex-col items-center justify-center py-8">
        {props.state.error ? (
          <div class="text-center">
            <div class="size-16 mx-auto mb-4 border-2 border-accent-red flex items-center justify-center">
              <svg class="size-8 text-accent-red" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M6 18L18 6M6 6l12 12" />
              </svg>
            </div>
            <p class="font-mono text-accent-red font-bold mb-2">
              {phase() === 'rejected' ? 'Poster Rejected' : 'Upload Failed'}
            </p>
            <p class="font-mono text-sm text-fg-secondary mb-6">{props.state.error}</p>
            {phase() !== 'rejected' && (
              <Button variant="primary" onClick={() => uploadPoster()}>
                Retry
              </Button>
            )}
          </div>
        ) : (
          <div class="w-full text-center">
            <div class="size-16 mx-auto mb-4 border-2 border-accent-green flex items-center justify-center animate-pulse">
              <svg class="size-8 text-accent-green" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12" />
              </svg>
            </div>

            <EnrichmentProgress />

            {statusMessage() && (
              <p class="mt-2 font-mono text-xs text-fg-tertiary">{statusMessage()}</p>
            )}

            <div class="mt-4 w-full h-2 bg-bg-secondary border border-border">
              <div
                class="h-full bg-accent-green transition-all duration-300"
                style={{ width: progressWidth() }}
              />
            </div>
            <p class="mt-2 font-mono text-sm text-fg-tertiary">
              {phase() === 'uploading' && 'uploading...'}
              {phase() === 'processing' && 'processing...'}
              {' '}{props.state.progress}%
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

export default StepProgress;
