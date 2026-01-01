import type { Component } from 'solid-js';
import { Button } from '@/components/ui';

interface UploadModalAuthFallbackProps {
  onClose: () => void;
}

const UploadModalAuthFallback: Component<UploadModalAuthFallbackProps> = (props) => (
  <div class="flex-1 flex items-center justify-center p-6">
    <div class="text-center">
      <div class="size-16 mx-auto mb-4 border-2 border-fg-tertiary flex items-center justify-center">
        <svg class="size-8 text-fg-tertiary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
        </svg>
      </div>
      <p class="font-mono text-fg-secondary mb-4">
        Please sign in to upload posters.
      </p>
      <Button variant="primary" size="lg" onClick={props.onClose}>
        Close
      </Button>
    </div>
  </div>
);

export default UploadModalAuthFallback;
