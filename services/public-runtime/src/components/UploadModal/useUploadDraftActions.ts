import { batch } from 'solid-js';
import type { Accessor, Setter } from 'solid-js';
import { showError, showInfo, showSuccess } from '@/lib/toast/runtime';
import { requireTokenOrToast } from '@/lib/api/session';
import { showErrorWithFallback } from '@/lib/toast/showErrorWithFallback';
import { ApiError } from '@/lib/api/client';
import type { Draft } from '@/lib/api/drafts';
import {
  deleteDraft,
  fetchDrafts,
  retryDraft,
} from '@/lib/api/drafts';
import { type UserPoster } from '@/lib/api/events';
import { fetchEventDetailCached } from '@/lib/cache/eventDetails';
import type { EventSummary } from '@/types/event';
import {
  createEventSummaryFallback,
  createEventSummaryFromDetail,
} from '@/utils/event';
import type { FlowStep, UploadState, ViewMode } from './types';
import {
  buildDraftState,
  findNextReviewDraftId,
  loadDraftMedia,
} from './uploadStateUtils';

const FILE_PICKER_DELAY_MS = 100;
const DRAFT_NOT_READY_MESSAGE = 'This draft is still processing. Please try again in a moment.';

export interface UploadDraftActionsOptions {
  state: Accessor<UploadState>;
  setState: Setter<UploadState>;
  setStep: Setter<FlowStep | 'upload'>;
  selectedDraftId: Accessor<string | null>;
  setSelectedDraftId: Setter<string | null>;
  setViewMode: Setter<ViewMode>;
  setSidebarCollapsed: Setter<boolean>;
  openPreview: (event: EventSummary, draftId?: string | null) => void;
  onOpenChange: (open: boolean) => void;
  setPreviewEvent: Setter<EventSummary | null>;
  previewDraftId: Accessor<string | null>;
  setPreviewDraftId: Setter<string | null>;
  refetchDrafts: () => void;
  refetchPublishedPosters: () => void;
  resetState: () => void;
  triggerFilePicker: () => void;
  setPostPublishReviewDraftId: Setter<string | null>;
  setPostPublishLookupFailed: Setter<boolean>;
  startBackgroundUpload: (
    draftId: string,
    token: string,
    uploadState?: UploadState | null
  ) => Promise<void>;
  initialState: UploadState;
}

export function useUploadDraftActions(options: UploadDraftActionsOptions) {
  const handleSelectDraft = async (draft: Draft) => {
    batch(() => {
      options.setSelectedDraftId(draft.id);
      options.setViewMode('draft');
      options.setSidebarCollapsed(true);
    });

    const mediaItems = await loadDraftMedia(draft.id);

    const draftState = buildDraftState(draft, mediaItems, options.initialState);
    options.setState(draftState);

    if (draft.status === 'ready') {
      const meta = draft.metadata ?? null;
      const posterId = typeof meta?.poster_id === 'string' ? meta.poster_id : null;
      if (!posterId) {
        showInfo(DRAFT_NOT_READY_MESSAGE);
        return;
      }

      const token = requireTokenOrToast('review this draft');
      if (!token) return;

      try {
        const detail = await fetchEventDetailCached(posterId, token);
        if (!detail) {
          showInfo(DRAFT_NOT_READY_MESSAGE);
          return;
        }

        const readyEvent = createEventSummaryFromDetail(detail, { published: false });
        options.openPreview(readyEvent, draft.id);
        options.onOpenChange(false);
        return;
      } catch {
        showInfo(DRAFT_NOT_READY_MESSAGE);
        return;
      }
    }

    if (mediaItems.length > 0) {
      options.setStep('metadata');
    } else {
      options.setStep('upload');
      window.setTimeout(() => options.triggerFilePicker(), FILE_PICKER_DELAY_MS);
    }
  };

  const handleDeleteDraft = async (draftId: string) => {
    try {
      await deleteDraft(draftId);
      if (options.state().draftId === draftId) {
        options.resetState();
      }
      options.refetchDrafts();
      showSuccess('Draft deleted');
    } catch (err) {
      if (err instanceof ApiError && err.status === 404) {
        if (options.state().draftId === draftId) {
          options.resetState();
        }
        options.refetchDrafts();
        showInfo('Draft already removed');
        return;
      }
      showErrorWithFallback(err, 'Failed to delete draft', showError);
    }
  };

  const handleDraftSaved = () => {
    options.refetchDrafts();
  };

  const handleDraftRemoved = (draftId: string) => {
    if (options.selectedDraftId() === draftId) {
      options.setSelectedDraftId(null);
    }
    options.refetchDrafts();
  };

  const handleRetryDraft = async (draftId: string) => {
    const token = requireTokenOrToast('retry this draft');
    if (!token) return;

    try {
      const retriedDraft = await retryDraft(draftId);
      const currentState = options.state();

      if (currentState.draftId === draftId) {
        options.setState((prev) => ({ ...prev, draftStatus: 'processing', draftError: null }));
      }

      options.refetchDrafts();
      showInfo('Retrying draft processing');

      let mediaItems = currentState.draftId === draftId ? currentState.media : [];

      if (mediaItems.length === 0) {
        mediaItems = await loadDraftMedia(draftId);
      }

      if (mediaItems.length === 0) {
        showError('Draft media missing. Please re-upload to retry.');
        return;
      }

      const retryState = buildDraftState(retriedDraft, mediaItems, options.initialState);
      retryState.draftStatus = 'processing';
      retryState.draftError = null;

      void options.startBackgroundUpload(draftId, token, retryState);
    } catch (err) {
      showErrorWithFallback(err, 'Failed to retry draft', showError);
    }
  };

  const handleSelectPublished = (poster: UserPoster) => {
    const event = createEventSummaryFallback({
      posterId: poster.poster_id,
      title: poster.title,
      posterUrl: poster.poster_url,
      eventDate: poster.event_date,
      venueName: poster.venue_name,
      venueCity: poster.venue_city,
      published: poster.published ?? true,
    });
    options.openPreview(event);
  };

  const handlePublishSuccess = async (_posterId: string) => {
    const draftId = options.previewDraftId();
    if (!draftId) {
      return;
    }

    let nextReviewDraftId: string | null = null;
    try {
      await deleteDraft(draftId);
    } catch {
      // Draft deletion is best effort; refetch below will reconcile.
    }

    try {
      const remainingDrafts = await fetchDrafts();
      nextReviewDraftId = findNextReviewDraftId(remainingDrafts, draftId);
      options.setPostPublishLookupFailed(false);
    } catch {
      options.setPostPublishLookupFailed(true);
      showError('Unable to load remaining drafts. Returning to home.');
    }

    handleDraftRemoved(draftId);
    options.refetchPublishedPosters();
    options.setPreviewDraftId(null);
    options.setPostPublishReviewDraftId(nextReviewDraftId);
  };

  const handleViewPoster = () => {
    const posterId = options.state().posterId;
    if (!posterId) return;

    options.setPreviewEvent(
      createEventSummaryFallback({
        posterId,
        posterUrl: options.state().previewUrl,
        published: false,
      })
    );
  };

  return {
    handleSelectDraft,
    handleDeleteDraft,
    handleRetryDraft,
    handleSelectPublished,
    handleDraftSaved,
    handleDraftRemoved,
    handlePublishSuccess,
    handleViewPoster,
  };
}
