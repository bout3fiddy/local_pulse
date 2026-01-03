import { createEffect, createSignal } from 'solid-js';
import { consumeAuthIntent, setAuthIntent, clearAuthIntent } from '@/utils/authIntent';

interface PublishFlowState {
  showLoginModal: () => boolean;
  showUploadModal: () => boolean;
  setShowUploadModal: (open: boolean) => void;
  handlePublishClick: () => void;
  handleLoginModalChange: (open: boolean) => void;
}

export function usePublishFlow(user: () => { id: string } | null): PublishFlowState {
  const [showLoginModal, setShowLoginModal] = createSignal(false);
  const [showUploadModal, setShowUploadModal] = createSignal(false);

  const handlePublishClick = () => {
    if (user()) {
      setShowUploadModal(true);
    } else {
      setAuthIntent('upload');
      setShowLoginModal(true);
    }
  };

  const handleLoginModalChange = (open: boolean) => {
    setShowLoginModal(open);
    if (!open && !user()) {
      clearAuthIntent();
    }
  };

  createEffect(() => {
    if (!user()) return;
    const intent = consumeAuthIntent();
    if (intent === 'upload') {
      setShowUploadModal(true);
    }
  });

  return {
    showLoginModal,
    showUploadModal,
    setShowUploadModal,
    handlePublishClick,
    handleLoginModalChange,
  };
}
