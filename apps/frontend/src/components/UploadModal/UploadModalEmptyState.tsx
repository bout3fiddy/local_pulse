import type { Component } from 'solid-js';
import { Button } from '@/components/ui';

interface UploadModalEmptyStateProps {
  onNewUpload: () => void;
}

const UploadModalEmptyState: Component<UploadModalEmptyStateProps> = (props) => (
  <div class="flex-1 flex items-center justify-center bg-bg-primary">
    <div class="text-center p-8">
      <div class="size-20 mx-auto mb-6 border-2 border-dashed border-fg-tertiary flex items-center justify-center">
        <svg class="size-10 text-fg-tertiary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
        </svg>
      </div>
      <p class="font-mono text-fg-secondary mb-2">
        Select a draft to continue editing
      </p>
      <p class="font-mono text-sm text-fg-tertiary mb-6">
        or start a new upload
      </p>
      <Button variant="primary" onClick={props.onNewUpload}>
        <svg class="size-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" />
        </svg>
        New Upload
      </Button>
    </div>
  </div>
);

export default UploadModalEmptyState;
