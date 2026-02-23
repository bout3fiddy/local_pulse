import type { StepProps } from './types';
import { Button } from '@/components/ui';
import EnrichmentProgress from './EnrichmentProgress';
import { useUploadProgressFlow } from './useUploadProgressFlow';

interface StepProgressProps extends StepProps {
  draftId: string | null;
  onDraftRemoved: (draftId: string) => void;
}

function StepProgress(props: StepProgressProps) {
  const { phase, statusMessage, retryUpload } = useUploadProgressFlow({
    getState: () => props.state,
    getDraftId: () => props.draftId,
    onUpdate: props.onUpdate,
    onNext: props.onNext,
    onDraftRemoved: props.onDraftRemoved,
  });

  const progressWidth = () => `${props.state.progress}%`;

  return (
    <div class="p-6">
      <div class="flex flex-col items-center justify-center py-8">
        {props.state.error ? (
          <div class="text-center">
            <div class="size-16 mx-auto mb-4 border-2 border-accent-red flex items-center justify-center">
              <svg
                class="size-8 text-accent-red"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M6 18L18 6M6 6l12 12"
                />
              </svg>
            </div>
            <p class="font-mono text-accent-red font-bold mb-2">
              {phase() === 'rejected' ? 'Poster Rejected' : 'Upload Failed'}
            </p>
            <p class="font-mono text-sm text-fg-secondary mb-6">{props.state.error}</p>
            {phase() !== 'rejected' && (
              <Button variant="primary" onClick={retryUpload}>
                Retry
              </Button>
            )}
          </div>
        ) : (
          <div class="w-full text-center">
            <div class="size-16 mx-auto mb-4 border-2 border-accent-green flex items-center justify-center animate-pulse">
              <svg
                class="size-8 text-accent-green"
                fill="none"
                stroke="currentColor"
                viewBox="0 0 24 24"
              >
                <path
                  stroke-linecap="round"
                  stroke-linejoin="round"
                  stroke-width="2"
                  d="M7 16a4 4 0 01-.88-7.903A5 5 0 1115.9 6L16 6a5 5 0 011 9.9M15 13l-3-3m0 0l-3 3m3-3v12"
                />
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
              {phase() === 'processing' && 'processing...'} {props.state.progress}%
            </p>
          </div>
        )}
      </div>
    </div>
  );
}

export default StepProgress;
