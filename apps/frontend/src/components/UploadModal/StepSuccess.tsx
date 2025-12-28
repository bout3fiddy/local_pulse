import type { StepProps } from './types';
import { Button } from '@/components/ui';

function StepSuccess(props: StepProps) {
  const viewPoster = () => {
    if (props.state.posterId) {
      window.location.href = `/event/${props.state.posterId}`;
    }
  };

  return (
    <div class="p-6">
      <div class="flex flex-col items-center justify-center py-8 text-center">
        <div class="size-16 mx-auto mb-4 border-2 border-accent-green flex items-center justify-center">
          <svg class="size-8 text-accent-green" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" />
          </svg>
        </div>

        <p class="font-mono text-lg font-bold text-accent-green mb-2">
          Poster Uploaded!
        </p>

        <p class="font-mono text-sm text-fg-secondary mb-6 max-w-xs">
          Your poster is being processed. Event details will be extracted automatically.
        </p>

        <div class="flex gap-3">
          <Button variant="ghost" onClick={props.onClose}>
            Close
          </Button>

          {props.state.posterId && (
            <Button variant="primary" onClick={viewPoster}>
              View Poster
            </Button>
          )}
        </div>
      </div>
    </div>
  );
}

export default StepSuccess;
