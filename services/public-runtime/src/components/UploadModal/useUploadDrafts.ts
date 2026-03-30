import { batch, createEffect, createMemo, createSignal, onCleanup, on } from 'solid-js';
import type { Accessor, Setter } from 'solid-js';
import { getAccessToken } from '@/stores/auth';
import { showError, showInfo, showSuccess } from '@/lib/toast/runtime';
import { showErrorWithFallback } from '@/lib/toast/showErrorWithFallback';
import { ApiError } from '@/lib/api/client';
import { handleAuthError } from '@/lib/api/authErrors';
import type { Draft } from '@/lib/api/drafts';
import {
  createDraft,
  deleteDraft,
  fetchDrafts,
  retryDraft,
  updateDraft,
} from '@/lib/api/drafts';
import { loadDraftMedia } from './uploadStateUtils';
import { type UserPoster } from '@/lib/api/events';
import { fetchEventDetailCached } from '@/lib/cache/eventDetails';
import type { EventSummary } from '@/types/event';
import {
  createEventSummaryFallback,
  createEventSummaryFromDetail,
  createEventSummaryFromUserPoster,
} from '@/utils/event';
import { buildDraftPayload } from './draftHelpers';
import type { FlowStep, UploadMediaItem, UploadState, ViewMode } from './types';
import {
  buildDraftState,
  findNextReviewDraftId,
} from './uploadStateUtils';

// --- Draft Actions ---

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

      const token = getAccessToken();
      if (!token) {
        showError('Please sign in to review this draft');
        return;
      }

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
    const token = getAccessToken();
    if (!token) {
      showError('Please sign in to retry this draft');
      return;
    }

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

      const retryState = buildDraftState(retriedDraft, mediaItems, options.initialState);
      retryState.draftStatus = 'processing';
      retryState.draftError = null;

      void options.startBackgroundUpload(draftId, token, retryState);
    } catch (err) {
      showErrorWithFallback(err, 'Failed to retry draft', showError);
    }
  };

  const handleSelectPublished = (poster: UserPoster) => {
    const event = createEventSummaryFromUserPoster(poster);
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

// --- Metadata Draft State ---

const AUTOSAVE_DELAY_MS = 1500;

const buildMediaSignature = (item: UploadMediaItem) => ({
  id: item.id,
  draftMediaId: item.draftMediaId,
  storagePath: item.storagePath,
  mediaType: item.mediaType,
  sortOrder: item.sortOrder,
  isPrimary: item.isPrimary,
  fileKey: item.file ? `${item.file.name}:${item.file.size}:${item.file.lastModified}` : null,
});

const buildDraftSignature = (state: UploadState) =>
  JSON.stringify({
    urls: state.urls,
    ticketUrl: state.ticketUrl.trim(),
    locationHint: state.locationHint.trim(),
    extraContext: state.extraContext.trim(),
    imageStoragePath: state.imageStoragePath,
    media: state.media.map(buildMediaSignature),
  });

const hasDraftContent = (state: UploadState) =>
  state.media.length > 0 ||
  state.urls.length > 0 ||
  state.ticketUrl.trim().length > 0 ||
  state.locationHint.trim().length > 0 ||
  state.extraContext.trim().length > 0;

interface UseUploadMetadataDraftStateOptions {
  state: Accessor<UploadState>;
  draftId: Accessor<string | null>;
  onUpdate: (updates: Partial<UploadState>) => void;
  onDraftSaved: () => void;
  onPersistMedia: (draftId: string) => Promise<void>;
}

export function useUploadMetadataDraftState(options: UseUploadMetadataDraftStateOptions): {
  saving: Accessor<boolean>;
  hasDraftChanges: Accessor<boolean>;
  hasLastSaved: Accessor<boolean>;
  canSave: Accessor<boolean>;
  saveDraft: (saveOptions?: { refetch?: boolean }) => Promise<void>;
  formatLastSaved: () => string;
} {
  const [saving, setSaving] = createSignal(false);
  const [authBlocked, setAuthBlocked] = createSignal(false);
  const [lastSaved, setLastSaved] = createSignal<Date | null>(null);
  const [lastSavedSignature, setLastSavedSignature] = createSignal<string | null>(null);
  const currentSignature = createMemo(() => buildDraftSignature(options.state()));
  const hasContent = createMemo(() => hasDraftContent(options.state()));
  const hasDraftChanges = createMemo(() => {
    const lastSignature = lastSavedSignature();
    if (!lastSignature) {
      return hasContent();
    }
    return currentSignature() !== lastSignature;
  });

  let previousDraftId: string | null = null;
  let saveTimeout: ReturnType<typeof setTimeout> | undefined;

  const saveDraft = async (saveOptions: { refetch?: boolean } = {}): Promise<void> => {
    if (authBlocked() || saving() || !hasDraftChanges()) return;

    const currentDraftId = options.draftId();
    const isNewDraft = !currentDraftId;
    setSaving(true);

    try {
      let resolvedDraftId = currentDraftId;
      if (!resolvedDraftId) {
        const draftData = buildDraftPayload(options.state());
        const draft = await createDraft(draftData);
        resolvedDraftId = draft.id;
        options.onUpdate({ draftId: draft.id });
      }

      await options.onPersistMedia(resolvedDraftId);
      const draftData = buildDraftPayload(options.state());
      await updateDraft(resolvedDraftId, draftData);

      setLastSaved(new Date());
      setLastSavedSignature(currentSignature());
      if (saveOptions.refetch !== false || isNewDraft) {
        options.onDraftSaved();
      }
    } catch (err) {
      if (handleAuthError(err)) {
        setAuthBlocked(true);
        return;
      }
      showErrorWithFallback(err, 'Failed to save draft', showError);
    } finally {
      setSaving(false);
    }
  };

  const canSave = createMemo(() => {
    if (saving() || authBlocked()) return false;
    return hasDraftChanges();
  });

  const scheduleSave = (): void => {
    if (saveTimeout) {
      clearTimeout(saveTimeout);
    }
    saveTimeout = setTimeout(() => {
      void saveDraft({ refetch: false });
    }, AUTOSAVE_DELAY_MS);
  };

  createEffect(() => {
    if (authBlocked() || saving() || !hasDraftChanges() || !hasContent()) return;
    scheduleSave();
  });

  createEffect(
    on(
      () => options.draftId(),
      (draftId) => {
        if (draftId === previousDraftId) return;

        if (!draftId) {
          setLastSaved(null);
          setLastSavedSignature(null);
          previousDraftId = draftId;
          return;
        }

        if (previousDraftId && previousDraftId !== draftId) {
          setLastSaved(null);
        }

        setLastSavedSignature(currentSignature());
        previousDraftId = draftId;
      }
    )
  );

  onCleanup(() => {
    if (saveTimeout) {
      clearTimeout(saveTimeout);
    }
  });

  const formatLastSaved = (): string => {
    const saved = lastSaved();
    if (!saved) return '';
    return saved.toLocaleTimeString('en-US', { hour: 'numeric', minute: '2-digit' });
  };

  return {
    saving,
    hasDraftChanges,
    hasLastSaved: () => !!lastSaved(),
    canSave,
    saveDraft,
    formatLastSaved,
  };
}
