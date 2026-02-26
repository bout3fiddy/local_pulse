import { createEffect, createSignal } from 'solid-js';
import { consumeAuthIntent, setAuthIntent, clearAuthIntent } from '@/utils/authIntent';

interface PublishFlowState {
  showLoginModal: () => boolean;
  showUploadModal: () => boolean;
  setShowUploadModal: (open: boolean) => void;
  openUploadModalForDraft: (draftId: string | null) => void;
  handlePublishClick: () => void;
  handleLoginModalChange: (open: boolean) => void;
  initialDraftId: () => string | null;
}

export function usePublishFlow(user: () => { id: string } | null): PublishFlowState {
  const [showLoginModal, setShowLoginModal] = createSignal(false);
  const [showUploadModal, setUploadModalVisible] = createSignal(false);
  const [initialDraftId, setInitialDraftId] = createSignal<string | null>(null);
  const [pendingDeepLink, setPendingDeepLink] = createSignal(false);
  let deepLinkHandled = false;

  const setShowUploadModal = (open: boolean) => {
    setUploadModalVisible(open);
    if (!open) {
      setInitialDraftId(null);
    }
  };

  const openUploadModalForDraft = (draftId: string | null) => {
    setInitialDraftId(draftId);
    setUploadModalVisible(true);
  };

  const handlePublishClick = () => {
    if (user()) {
      setInitialDraftId(null);
      setUploadModalVisible(true);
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
      setInitialDraftId(null);
      setUploadModalVisible(true);
    }
  });

  createEffect(() => {
    if (deepLinkHandled || typeof window === 'undefined') return;
    deepLinkHandled = true;
    const params = new URLSearchParams(window.location.search);
    const uploadIntent = params.get('upload');
    const draftId = params.get('draftId');
    if (uploadIntent === '1' || draftId) {
      if (draftId) setInitialDraftId(draftId);
      setPendingDeepLink(true);
      params.delete('upload');
      params.delete('draftId');
      const nextQuery = params.toString();
      const nextUrl = `${window.location.pathname}${nextQuery ? `?${nextQuery}` : ''}${window.location.hash}`;
      window.history.replaceState({}, '', nextUrl);
    }
  });

  createEffect(() => {
    if (!pendingDeepLink()) return;
    if (user()) {
      setUploadModalVisible(true);
    } else {
      setAuthIntent('upload');
      setShowLoginModal(true);
    }
  });

  return {
    showLoginModal,
    showUploadModal,
    setShowUploadModal,
    openUploadModalForDraft,
    handlePublishClick,
    handleLoginModalChange,
    initialDraftId,
  };
}
