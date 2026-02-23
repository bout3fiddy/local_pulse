import type { StepProps } from './types';
import { UPLOAD_SUCCESS_COPY } from '@/content/upload/successContent';
import { Button } from '@/components/ui';

interface StepSuccessProps extends StepProps {
  onViewPoster: () => void;
}

function StepSuccess(props: StepSuccessProps) {
  return (
    <div class="p-6">
      <div class="flex flex-col items-center justify-center py-8 text-center">
        <div class="size-16 mx-auto mb-4 border-2 border-accent-green flex items-center justify-center">
          <svg class="size-8 text-accent-green" fill="none" stroke="currentColor" viewBox="0 0 24 24">
            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M5 13l4 4L19 7" />
          </svg>
        </div>

        <p class="font-mono text-lg font-bold text-accent-green mb-2">{UPLOAD_SUCCESS_COPY.title}</p>

        <p class="font-mono text-sm text-fg-secondary mb-6 max-w-xs">
          {UPLOAD_SUCCESS_COPY.description}
        </p>

        <div class="flex gap-3">
          <Button variant="ghost" onClick={props.onClose}>
            {UPLOAD_SUCCESS_COPY.closeButton}
          </Button>

          {props.state.posterId && (
            <Button variant="primary" onClick={props.onViewPoster}>
              {UPLOAD_SUCCESS_COPY.viewPosterButton}
            </Button>
          )}
        </div>

        <p class="font-mono text-2xs text-fg-tertiary mt-6 max-w-sm">
          {UPLOAD_SUCCESS_COPY.valueStatement}
        </p>
      </div>
    </div>
  );
}

export default StepSuccess;
