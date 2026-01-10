import type { Component } from 'solid-js';
import { Dialog } from '@kobalte/core/dialog';

interface UploadModalHeaderProps {
  onClose: () => void;
}

const UploadModalHeader: Component<UploadModalHeaderProps> = (props) => (
  <div class="flex items-center justify-between px-4 py-3 border-b border-border bg-bg-secondary">
    <Dialog.Title class="font-mono text-lg font-bold uppercase tracking-wider text-accent-blue">
      Publish Poster
    </Dialog.Title>
    <Dialog.CloseButton
      onClick={props.onClose}
      class="close-btn"
      aria-label="Close"
    />
  </div>
);

export default UploadModalHeader;
