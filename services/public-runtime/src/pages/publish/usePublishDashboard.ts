import { createMemo, createSignal } from 'solid-js';
import { useAuth } from '@/stores/auth';
import { showError } from '@/lib/toast/runtime';
import { showErrorWithFallback } from '@/lib/toast/showErrorWithFallback';
import { deleteDraft, retryDraft } from '@/lib/api/drafts';
import { useUploadResources } from '@/components/UploadModal/useUploadResources';
import { usePublishedPostersState } from '@/components/UploadModal/usePublishedPostersState';
import {
  draftToPublishItem,
  posterToPublishItem,
  type PublishFilter,
  type PublishItem,
  type PublishItemStatus,
} from './publishTypes';

const FILTER_TO_STATUS: Record<PublishFilter, PublishItemStatus | null> = {
  all: null,
  drafts: 'draft',
  processing: 'processing',
  published: 'published',
  failed: 'failed',
};

export function usePublishDashboard() {
  const { user, isAuthenticated } = useAuth();
  const [activeFilter, setActiveFilter] = createSignal<PublishFilter>('all');

  const resources = useUploadResources(() => true, isAuthenticated);

  const publishedPostersState = usePublishedPostersState({
    open: () => true,
    user,
    publishedPosters: resources.publishedPosters,
    publishedLoading: resources.publishedLoading,
    refetchPublishedPosters: resources.refetchPublishedPosters,
  });

  const allItems = createMemo<PublishItem[]>(() => {
    const draftItems = resources.drafts().map(draftToPublishItem);
    const publishedItems = publishedPostersState.visiblePublishedPosters().map(posterToPublishItem);
    return [...draftItems, ...publishedItems];
  });

  const filteredItems = createMemo(() => {
    const status = FILTER_TO_STATUS[activeFilter()];
    if (!status) return allItems();
    return allItems().filter((item) => item.status === status);
  });

  const counts = createMemo(() => {
    const items = allItems();
    const c = { all: items.length, drafts: 0, processing: 0, published: 0, failed: 0 };
    for (const item of items) {
      if (item.status === 'draft') c.drafts++;
      else if (item.status === 'processing') c.processing++;
      else if (item.status === 'published') c.published++;
      else if (item.status === 'failed') c.failed++;
    }
    return c;
  });

  const loading = createMemo(() => resources.draftsLoading() || resources.publishedLoading());

  const handleDeleteDraft = async (draftId: string) => {
    try {
      await deleteDraft(draftId);
      resources.refetchDrafts();
    } catch (err) {
      showErrorWithFallback(err, 'Failed to delete draft', showError);
    }
  };

  const handleRetryDraft = async (draftId: string) => {
    try {
      await retryDraft(draftId);
      resources.refetchDrafts();
    } catch (err) {
      showErrorWithFallback(err, 'Failed to retry draft', showError);
    }
  };

  return {
    activeFilter,
    setActiveFilter,
    filteredItems,
    counts,
    loading,
    handleDeleteDraft,
    handleRetryDraft,
    handleDeletePublished: publishedPostersState.handleDeletePublished,
    refetchDrafts: resources.refetchDrafts,
  };
}
