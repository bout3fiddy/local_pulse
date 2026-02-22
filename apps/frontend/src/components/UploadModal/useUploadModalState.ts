import { batch, createEffect, createMemo, createSignal, onCleanup } from 'solid-js';
import type { Accessor, Setter } from 'solid-js';
import { useAuth, getAccessToken } from '@/stores/auth';
import { showError, showSuccess, showInfo } from '@/stores/toast';
import type { Draft } from '@/lib/api/drafts';
import {
  fetchDrafts,
  deleteDraft,
  getDraftImageUrl,
  createDraft,
  updateDraft,
  retryDraft,
  fetchDraftMedia,
  uploadDraftMedia,
  syncDraftMedia,
  deleteDraftMedia,
} from '@/lib/api/drafts';
import { deleteUserPoster, type UserPoster } from '@/lib/api/events';
import { ApiError, uploadIngestionMedia } from '@/lib/api';
import {
  clearPosterDeleted,
  getDeletedPosterIds,
  markPosterDeleted,
} from '@/lib/cache/optimisticActions';
import { fetchEventDetailCached, invalidateEventDetailsByEntity } from '@/lib/cache/eventDetails';
import { clearEventListCache } from '@/lib/cache/eventList';
import type { EventSummary } from '@/types/event';
import { useMobile } from '@/hooks/useMobile';
import { revokeObjectUrl } from '@/utils/objectUrl';
import { dispatchPosterDeleted, dispatchPosterPublished } from '@/utils/posterEvents';
import {
  closeEventHash,
  createEventSummaryFromDetail,
  createEventSummaryFallback,
  createEventSummaryFromUserPoster,
  createEventSlug,
  openEventHash,
} from '@/utils/event';
import { getMediaType, validateMediaFile, validateMediaSelection } from '@/utils/fileValidation';
import type { FlowStep, UploadMediaItem, UploadModalProps, UploadState, ViewMode } from './types';
import { buildUploadFormData, resolveUploadMedia } from './uploadHelpers';
import { buildDraftPayload } from './draftHelpers';
import { useFilePicker } from './useFilePicker';
import { useUploadResources } from './useUploadResources';

const FILE_PICKER_DELAY_MS = 100;
const DRAFT_NOT_READY_MESSAGE = 'This draft is still processing. Please try again in a moment.';

const createMediaId = () =>
  typeof crypto !== 'undefined' && 'randomUUID' in crypto
    ? crypto.randomUUID()
    : `media-${Date.now()}-${Math.random().toString(16).slice(2)}`;

const buildMediaItem = (file: File, sortOrder: number): UploadMediaItem => ({
  id: createMediaId(),
  file,
  previewUrl: URL.createObjectURL(file),
  storagePath: null,
  mediaType: getMediaType(file) ?? 'image',
  sortOrder,
  isPrimary: false,
  draftMediaId: null,
});

const revokeMediaPreview = (media: UploadMediaItem) => {
  if (media.previewUrl?.startsWith('blob:')) {
    revokeObjectUrl(media.previewUrl);
  }
};

const resolvePrimaryMedia = (media: UploadMediaItem[], primaryMediaId: string | null) => {
  if (primaryMediaId) {
    const found = media.find((item) => item.id === primaryMediaId);
    if (found) return found;
  }
  return media.find((item) => item.isPrimary) ?? media[0] ?? null;
};

const buildPrimaryState = (
  media: UploadMediaItem[],
  primaryMediaId: string | null
): Pick<UploadState, 'primaryMediaId' | 'file' | 'previewUrl' | 'imageStoragePath'> => {
  const primary = resolvePrimaryMedia(media, primaryMediaId);
  return {
    primaryMediaId: primary?.id ?? null,
    file: primary?.file ?? null,
    previewUrl: primary?.previewUrl ?? null,
    imageStoragePath: primary && primary.mediaType === 'image' ? primary.storagePath : null,
  };
};

/**
 * Parse URLs from unknown input, handling edge cases where backend returns
 * a JSON string instead of an array.
 */
export function parseUrlsFromBackend(urls: unknown): string[] {
  if (!urls) return [];

  if (Array.isArray(urls)) {
    return urls.filter((url): url is string => typeof url === 'string' && url.trim().length > 0);
  }

  if (typeof urls === 'string') {
    const trimmed = urls.trim();
    if (!trimmed || trimmed === '[]') return [];

    try {
      const parsed = JSON.parse(trimmed);
      if (Array.isArray(parsed)) {
        return parsed.filter(
          (url): url is string => typeof url === 'string' && url.trim().length > 0
        );
      }
    } catch {
      // Not valid JSON - could be a single URL
      if (!trimmed.startsWith('[') && trimmed.length > 0) {
        return [trimmed];
      }
    }
  }

  return [];
}

const INITIAL_STATE: UploadState = {
  media: [],
  primaryMediaId: null,
  file: null,
  croppedBlob: null,
  previewUrl: null,
  urls: [],
  ticketUrl: '',
  locationHint: '',
  venuePlaceId: null,
  extraContext: '',
  uploading: false,
  progress: 0,
  error: null,
  posterId: null,
  draftId: null,
  imageStoragePath: null,
  draftStatus: null,
  draftError: null,
  draftMetadata: null,
};

const FLOW_STEPS: FlowStep[] = ['crop', 'metadata', 'progress', 'success'];

interface UploadModalState {
  isAuthenticated: () => boolean;
  isMobile: () => boolean;
  viewMode: () => ViewMode;
  step: () => FlowStep | 'upload';
  state: () => UploadState;
  selectedDraftId: () => string | null;
  sidebarCollapsed: () => boolean;
  draftsExpanded: () => boolean;
  publishedExpanded: () => boolean;
  previewEvent: () => EventSummary | null;
  previewDraftId: () => string | null;
  drafts: Accessor<Draft[]>;
  draftsLoading: Accessor<boolean>;
  publishedPosters: Accessor<UserPoster[]>;
  publishedLoading: Accessor<boolean>;
  showSidebar: () => boolean;
  showContent: () => boolean;
  visiblePublishedPosters: () => UserPoster[];
  registerFileInput: (el: HTMLInputElement) => void;
  handleOpenChange: (open: boolean) => void;
  handleClose: () => void;
  handleFileInputChange: (event: Event) => void;
  handleFilesAdded: (files: File[]) => void;
  handleSetPrimaryMedia: (mediaId: string) => void;
  handleRemoveMedia: (mediaId: string) => void;
  handleMoveMedia: (mediaId: string, direction: 'backward' | 'forward') => void;
  handlePersistDraftMedia: (draftId: string) => Promise<void>;
  handleSelectDraft: (draft: Draft) => Promise<void>;
  handleSelectPublished: (poster: UserPoster) => void;
  handleDeleteDraft: (draftId: string) => Promise<void>;
  handleDeletePublished: (posterId: string) => Promise<void>;
  handleRetryDraft: (draftId: string) => Promise<void>;
  handleNewUpload: () => void;
  handleUpdate: (updates: Partial<UploadState>) => void;
  handleNext: () => void;
  handleBack: () => void;
  handleSkipCrop: () => void;
  handleChangeImage: () => void;
  handleEditImage: () => void;
  handleUploadCancel: () => void;
  handleDraftSaved: () => void;
  handleDraftRemoved: (draftId: string) => void;
  handlePublishSuccess: (posterId: string) => Promise<void>;
  handleViewPoster: () => void;
  handlePreviewClose: () => void;
  handleProcess: () => Promise<void>;
  setSidebarCollapsed: (collapsed: boolean) => void;
  setDraftsExpanded: (expanded: boolean) => void;
  setPublishedExpanded: (expanded: boolean) => void;
}

function buildDraftState(draft: Draft, media: UploadMediaItem[]): UploadState {
  const primaryState = buildPrimaryState(media, null);
  return {
    ...INITIAL_STATE,
    ...primaryState,
    media,
    urls: parseUrlsFromBackend(draft.urls),
    ticketUrl: draft.ticket_url ?? '',
    locationHint: draft.location_hint ?? '',
    venuePlaceId: null,
    extraContext: draft.extra_context ?? '',
    draftId: draft.id,
    draftStatus: draft.status ?? null,
    draftError: draft.error_message ?? null,
    draftMetadata: draft.metadata ?? null,
  };
}

function findNextReviewDraftId(drafts: Draft[], excludedDraftId: string): string | null {
  return drafts.find((draft) => draft.id !== excludedDraftId && draft.status === 'ready')?.id ?? null;
}

function useUploadPreviewState() {
  const [previewEvent, setPreviewEvent] = createSignal<EventSummary | null>(null);
  const [previewDraftId, setPreviewDraftId] = createSignal<string | null>(null);

  const openPreview = (event: EventSummary, draftId?: string | null) => {
    batch(() => {
      setPreviewEvent(event);
      setPreviewDraftId(draftId ?? null);
    });
    openEventHash(createEventSlug(event), event);
  };

  const closePreview = () => {
    batch(() => {
      setPreviewEvent(null);
      setPreviewDraftId(null);
    });
    closeEventHash();
  };

  const resetPreview = () => {
    batch(() => {
      setPreviewEvent(null);
      setPreviewDraftId(null);
    });
  };

  return {
    previewEvent,
    previewDraftId,
    setPreviewEvent,
    setPreviewDraftId,
    openPreview,
    closePreview,
    resetPreview,
  };
}

interface PublishedPostersStateOptions {
  open: () => boolean;
  user: () => { email?: string | null; id?: string | null } | null;
  publishedPosters: Accessor<UserPoster[]>;
  publishedLoading: Accessor<boolean>;
  refetchPublishedPosters: () => void;
}

function usePublishedPostersState(options: PublishedPostersStateOptions) {
  const [optimisticDeletedPosters, setOptimisticDeletedPosters] = createSignal<string[]>([]);
  let knownPublishedPosterIds: Set<string> | null = null;

  createEffect(() => {
    const userData = options.user();
    const userKey = userData?.email ?? userData?.id ?? null;
    if (!options.open() || !userKey) {
      setOptimisticDeletedPosters([]);
      return;
    }
    setOptimisticDeletedPosters(getDeletedPosterIds(userKey));
  });

  const visiblePublishedPosters = createMemo(() => {
    const posters = options.publishedPosters() ?? [];
    const deleted = new Set(optimisticDeletedPosters());
    if (deleted.size === 0) {
      return posters.filter((poster) => poster.published === true);
    }
    return posters
      .filter((poster) => poster.published === true)
      .filter((poster) => !deleted.has(poster.poster_id));
  });

  createEffect(() => {
    if (!options.open()) {
      knownPublishedPosterIds = null;
      return;
    }

    if (options.publishedLoading()) {
      return;
    }

    const currentIds = new Set(visiblePublishedPosters().map((poster) => poster.poster_id));
    const previousIds = knownPublishedPosterIds;

    if (previousIds) {
      currentIds.forEach((posterId) => {
        if (!previousIds.has(posterId)) {
          dispatchPosterPublished(posterId);
        }
      });
    }

    knownPublishedPosterIds = currentIds;
  });

  const handleDeletePublished = async (posterId: string) => {
    const token = getAccessToken();
    const userData = options.user();
    const userKey = userData?.email ?? userData?.id ?? null;
    if (!token || !userKey) {
      showError('Please sign in to manage posters');
      return;
    }

    try {
      setOptimisticDeletedPosters((prev) => (prev.includes(posterId) ? prev : [...prev, posterId]));
      markPosterDeleted(userKey, posterId);
      await deleteUserPoster(posterId, token);
      invalidateEventDetailsByEntity('poster', posterId);
      clearEventListCache();
      await options.refetchPublishedPosters();
      clearPosterDeleted(userKey, posterId);
      setOptimisticDeletedPosters(getDeletedPosterIds(userKey));
      showSuccess('Poster deleted');
      dispatchPosterDeleted(posterId);
    } catch (err) {
      clearPosterDeleted(userKey, posterId);
      setOptimisticDeletedPosters((prev) => prev.filter((id) => id !== posterId));
      const message = err instanceof Error ? err.message : 'Failed to delete poster';
      showError(message);
    }
  };

  const resetOptimisticDeletedPosters = () => {
    setOptimisticDeletedPosters([]);
  };

  return {
    optimisticDeletedPosters,
    visiblePublishedPosters,
    handleDeletePublished,
    resetOptimisticDeletedPosters,
  };
}

interface UploadMediaActionsOptions {
  state: Accessor<UploadState>;
  setState: Setter<UploadState>;
  setStep: Setter<FlowStep | 'upload'>;
  getStep: Accessor<FlowStep | 'upload'>;
  setUploadReturnStep: Setter<FlowStep | null>;
}

function useUploadMediaActions(options: UploadMediaActionsOptions) {
  const getPrimaryMedia = (current?: UploadState) => {
    const snapshot = current ?? options.state();
    return resolvePrimaryMedia(snapshot.media, snapshot.primaryMediaId);
  };

  const syncMediaState = (media: UploadMediaItem[], primaryMediaId: string | null) => {
    const primary = resolvePrimaryMedia(media, primaryMediaId);
    const updatedMedia = media.map((item, index) => ({
      ...item,
      sortOrder: index,
      isPrimary: primary ? item.id === primary.id : false,
    }));
    const nextPrimaryId = primary?.id ?? null;
    const primaryState = buildPrimaryState(updatedMedia, nextPrimaryId);
    return { updatedMedia, primaryState, nextPrimaryId };
  };

  const ensureDraftMediaPrimary = (
    media: UploadMediaItem[],
    primaryMediaId: string | null
  ): {
    updatedMedia: UploadMediaItem[];
    primaryState: Pick<UploadState, 'primaryMediaId' | 'file' | 'previewUrl' | 'imageStoragePath'>;
  } => {
    const syncable = media.filter((item) => item.draftMediaId);
    if (syncable.length === 0 || syncable.some((item) => item.isPrimary)) {
      return { updatedMedia: media, primaryState: buildPrimaryState(media, primaryMediaId) };
    }

    const fallbackId = syncable[0].id;
    const updatedMedia = media.map((item) => ({
      ...item,
      isPrimary: item.id === fallbackId,
    }));
    return { updatedMedia, primaryState: buildPrimaryState(updatedMedia, fallbackId) };
  };

  const handleFilesAdded = (files: File[]) => {
    const current = options.state();
    const selectionError = validateMediaSelection(
      files,
      current.media.length,
      current.media.filter((item) => item.mediaType === 'video').length
    );
    if (selectionError) {
      options.setState((prev) => ({ ...prev, error: selectionError }));
      return;
    }

    for (const file of files) {
      const error = validateMediaFile(file);
      if (error) {
        options.setState((prev) => ({ ...prev, error }));
        return;
      }
    }

    const nextMedia = [
      ...current.media,
      ...files.map((file, index) => buildMediaItem(file, current.media.length + index)),
    ];

    const { updatedMedia, primaryState } = syncMediaState(nextMedia, current.primaryMediaId);
    const primaryChanged = primaryState.primaryMediaId !== current.primaryMediaId;

    options.setState((prev) => ({
      ...prev,
      media: updatedMedia,
      ...primaryState,
      croppedBlob: primaryChanged ? null : prev.croppedBlob,
      error: null,
    }));
  };

  const handleSetPrimaryMedia = (mediaId: string) => {
    const current = options.state();
    const { updatedMedia, primaryState } = syncMediaState(current.media, mediaId);
    options.setState((prev) => ({
      ...prev,
      media: updatedMedia,
      ...primaryState,
      croppedBlob: null,
      error: null,
    }));
  };

  const handleRemoveMedia = (mediaId: string) => {
    const current = options.state();
    const removed = current.media.find((item) => item.id === mediaId);
    if (removed) {
      revokeMediaPreview(removed);
      if (removed.draftMediaId && current.draftId) {
        void deleteDraftMedia(current.draftId, removed.draftMediaId).catch(() => {
          showError('Failed to remove draft media. Please try again.');
        });
      }
    }

    const nextMedia = current.media.filter((item) => item.id !== mediaId);
    const { updatedMedia, primaryState } = syncMediaState(nextMedia, current.primaryMediaId);

    options.setState((prev) => ({
      ...prev,
      media: updatedMedia,
      ...primaryState,
      croppedBlob: primaryState.primaryMediaId === prev.primaryMediaId ? prev.croppedBlob : null,
      error: null,
    }));
  };

  const handleMoveMedia = (mediaId: string, direction: 'backward' | 'forward') => {
    const current = options.state();
    const currentIndex = current.media.findIndex((item) => item.id === mediaId);
    if (currentIndex < 0) return;

    const nextIndex = direction === 'backward' ? currentIndex - 1 : currentIndex + 1;
    if (nextIndex < 0 || nextIndex >= current.media.length) return;

    const nextMedia = [...current.media];
    const [moved] = nextMedia.splice(currentIndex, 1);
    nextMedia.splice(nextIndex, 0, moved);

    const { updatedMedia, primaryState } = syncMediaState(nextMedia, current.primaryMediaId);

    options.setState((prev) => ({
      ...prev,
      media: updatedMedia,
      ...primaryState,
      croppedBlob: primaryState.primaryMediaId === prev.primaryMediaId ? prev.croppedBlob : null,
      error: null,
    }));
  };

  const handleChangeImage = () => {
    options.setUploadReturnStep(options.getStep() as FlowStep);
    options.setStep('upload');
  };

  const handleEditImage = () => {
    const primary = getPrimaryMedia();
    if (primary?.mediaType === 'image' && primary.previewUrl) {
      options.setStep('crop');
      return;
    }
    options.setUploadReturnStep(options.getStep() as FlowStep);
    options.setStep('upload');
  };

  const persistDraftMedia = async (draftId: string) => {
    const current = options.state();
    let updatedMedia = [...current.media];
    let primaryMediaId = current.primaryMediaId;

    const applyMediaState = () => {
      const { updatedMedia: normalizedMedia, primaryState } = syncMediaState(
        updatedMedia,
        primaryMediaId
      );

      const { updatedMedia: syncMedia, primaryState: syncPrimaryState } = ensureDraftMediaPrimary(
        normalizedMedia,
        primaryState.primaryMediaId
      );

      updatedMedia = syncMedia;
      primaryMediaId = syncPrimaryState.primaryMediaId;

      options.setState((prev) => ({
        ...prev,
        media: syncMedia,
        ...syncPrimaryState,
      }));

      return syncMedia;
    };

    for (let i = 0; i < updatedMedia.length; i += 1) {
      const item = updatedMedia[i];
      if (item.draftMediaId || !item.file) {
        continue;
      }

      const uploaded = await uploadDraftMedia(draftId, item.file, {
        media_type: item.mediaType,
        sort_order: item.sortOrder,
        is_primary: item.isPrimary,
      });

      updatedMedia[i] = {
        ...item,
        draftMediaId: uploaded.id,
        storagePath: uploaded.storage_path,
      };

      applyMediaState();
    }

    const syncMedia = applyMediaState();

    const syncPayload = syncMedia
      .filter((item) => item.draftMediaId)
      .map((item) => ({
        id: item.draftMediaId as string,
        sort_order: item.sortOrder,
        is_primary: item.isPrimary,
      }));

    if (syncPayload.length > 0) {
      await syncDraftMedia(draftId, syncPayload);
    }
  };

  return {
    getPrimaryMedia,
    syncMediaState,
    ensureDraftMediaPrimary,
    handleFilesAdded,
    handleSetPrimaryMedia,
    handleRemoveMedia,
    handleMoveMedia,
    handleChangeImage,
    handleEditImage,
    persistDraftMedia,
  };
}

interface UploadProcessActionsOptions {
  state: Accessor<UploadState>;
  setState: Setter<UploadState>;
  persistDraftMedia: (draftId: string) => Promise<void>;
  refetchDrafts: () => void;
  handleClose: () => void;
}

function useUploadProcessActions(options: UploadProcessActionsOptions) {
  const startBackgroundUpload = async (
    draftId: string,
    token: string,
    uploadState: UploadState | null = null
  ) => {
    try {
      const currentState = uploadState ?? options.state();
      const resolvedMedia = await resolveUploadMedia(currentState, {
        previewErrorMessage: 'Failed to fetch draft media',
      });
      const formData = buildUploadFormData(currentState, resolvedMedia, draftId);

      await uploadIngestionMedia(formData, token);
      options.refetchDrafts();
    } catch (err) {
      if (err instanceof ApiError && err.status === 499) {
        return;
      }
      if (err instanceof ApiError && err.status === 408) {
        showInfo('Upload is taking longer than expected. We’ll keep processing in the background.');
        options.refetchDrafts();
        return;
      }
      const message = err instanceof Error ? err.message : 'Background upload failed';
      showError(message);
      try {
        await updateDraft(draftId, { status: 'failed', error_message: message });
        if (options.state().draftId === draftId) {
          options.setState((prev) => ({ ...prev, draftStatus: 'failed', draftError: message }));
        }
      } catch {
        /* ignore secondary failure */
      }
    }
  };

  const handleProcess = async () => {
    const token = getAccessToken();
    if (!token) {
      showError('Please sign in to upload posters');
      return;
    }

    let draftId = options.state().draftId;
    try {
      if (!draftId) {
        const draftData = buildDraftPayload(options.state(), options.state().imageStoragePath);
        const draft = await createDraft({ ...draftData, status: 'processing' });
        draftId = draft.id;
        options.setState((prev) => ({ ...prev, draftId: draft.id, draftStatus: 'processing' }));
      }

      await options.persistDraftMedia(draftId);

      const draftData = buildDraftPayload(options.state(), options.state().imageStoragePath);
      await updateDraft(draftId, { ...draftData, status: 'processing', error_message: null });
      options.setState((prev) => ({ ...prev, draftStatus: 'processing', draftError: null }));

      const uploadState = options.state();
      void startBackgroundUpload(draftId, token, uploadState);

      showInfo("We're extracting event details - we'll let you know when it's ready");
      options.refetchDrafts();
      options.handleClose();
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to start processing';
      showError(message);
      if (draftId) {
        options.setState((prev) => ({ ...prev, draftStatus: 'failed', draftError: message }));
      }
    }
  };

  return {
    handleProcess,
    startBackgroundUpload,
  };
}

interface UploadDraftActionsOptions {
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
}

function useUploadDraftActions(options: UploadDraftActionsOptions) {
  const handleSelectDraft = async (draft: Draft) => {
    batch(() => {
      options.setSelectedDraftId(draft.id);
      options.setViewMode('draft');
      options.setSidebarCollapsed(true);
    });

    let mediaItems: UploadMediaItem[] = [];

    try {
      const draftMedia = await fetchDraftMedia(draft.id);
      mediaItems = draftMedia
        .sort((a, b) => a.sort_order - b.sort_order)
        .map((item, index) => ({
          id: item.id,
          file: null,
          previewUrl: item.preview_url || item.media_url || null,
          storagePath: item.storage_path,
          mediaType: item.media_type,
          sortOrder: item.sort_order ?? index,
          isPrimary: item.is_primary,
          draftMediaId: item.id,
        }));
    } catch {
      // Ignore media fetch errors and fall back to legacy image path.
    }

    if (mediaItems.length === 0 && draft.image_storage_path) {
      try {
        const previewUrl = await getDraftImageUrl(draft.id);
        mediaItems = [
          {
            id: createMediaId(),
            file: null,
            previewUrl,
            storagePath: draft.image_storage_path,
            mediaType: 'image',
            sortOrder: 0,
            isPrimary: true,
            draftMediaId: null,
          },
        ];
      } catch {
        // Failed to get image URL - continue without it.
      }
    }

    const draftState = buildDraftState(draft, mediaItems);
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
      const message = err instanceof Error ? err.message : 'Failed to delete draft';
      showError(message);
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
        try {
          const draftMedia = await fetchDraftMedia(draftId);
          mediaItems = draftMedia
            .sort((a, b) => a.sort_order - b.sort_order)
            .map((item, index) => ({
              id: item.id,
              file: null,
              previewUrl: item.preview_url || item.media_url || null,
              storagePath: item.storage_path,
              mediaType: item.media_type,
              sortOrder: item.sort_order ?? index,
              isPrimary: item.is_primary,
              draftMediaId: item.id,
            }));
        } catch {
          // ignore media fetch errors
        }
      }

      if (mediaItems.length === 0) {
        if (!retriedDraft.image_storage_path) {
          showError('Draft media missing. Please re-upload to retry.');
          return;
        }
        const previewUrl = await getDraftImageUrl(draftId);
        mediaItems = [
          {
            id: createMediaId(),
            file: null,
            previewUrl,
            storagePath: retriedDraft.image_storage_path,
            mediaType: 'image',
            sortOrder: 0,
            isPrimary: true,
            draftMediaId: null,
          },
        ];
      }

      const retryState = buildDraftState(retriedDraft, mediaItems);
      retryState.draftStatus = 'processing';
      retryState.draftError = null;

      void options.startBackgroundUpload(draftId, token, retryState);
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to retry draft';
      showError(message);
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

export function useUploadModalState(props: UploadModalProps): UploadModalState {
  const { isAuthenticated, user } = useAuth();
  const isMobile = useMobile();
  const [viewMode, setViewMode] = createSignal<ViewMode>('empty');
  const [step, setStep] = createSignal<FlowStep | 'upload'>('upload');
  const [uploadReturnStep, setUploadReturnStep] = createSignal<FlowStep | null>(null);
  const [state, setState] = createSignal<UploadState>(INITIAL_STATE);
  const [selectedDraftId, setSelectedDraftId] = createSignal<string | null>(null);
  const [sidebarCollapsed, setSidebarCollapsed] = createSignal(false);
  const [lastPublishedPosterId, setLastPublishedPosterId] = createSignal<string | null>(null);
  const [draftsExpanded, setDraftsExpanded] = createSignal(true);
  const [publishedExpanded, setPublishedExpanded] = createSignal(false);
  const [initialSelectionHandled, setInitialSelectionHandled] = createSignal(false);
  const [postPublishReviewDraftId, setPostPublishReviewDraftId] = createSignal<string | null>(null);
  const [postPublishLookupFailed, setPostPublishLookupFailed] = createSignal(false);
  let modalCloseHashHandled = false;
  let modalHasOpened = props.open;

  const {
    previewEvent,
    previewDraftId,
    setPreviewEvent,
    setPreviewDraftId,
    openPreview,
    closePreview,
    resetPreview,
  } = useUploadPreviewState();

  const {
    drafts,
    draftsLoading,
    publishedPosters,
    publishedLoading,
    refetchDrafts,
    refetchPublishedPosters,
  } = useUploadResources(
    () => props.open,
    isAuthenticated
  );

  const { visiblePublishedPosters, handleDeletePublished, resetOptimisticDeletedPosters } =
    usePublishedPostersState({
      open: () => props.open,
      user,
      publishedPosters,
      publishedLoading,
      refetchPublishedPosters,
    });

  const resetState = (options?: { skipPreviewReset?: boolean }) => {
    state().media.forEach(revokeMediaPreview);
    revokeObjectUrl(state().previewUrl);
    batch(() => {
      setState(INITIAL_STATE);
      setStep('upload');
      setUploadReturnStep(null);
      setViewMode('empty');
      setSelectedDraftId(null);
      setSidebarCollapsed(false);
      setLastPublishedPosterId(null);
      setPostPublishReviewDraftId(null);
      setPostPublishLookupFailed(false);
      resetOptimisticDeletedPosters();
      if (!options?.skipPreviewReset) {
        resetPreview();
      }
    });
  };

  const handleClose = () => {
    resetState();
    props.onOpenChange(false);
  };

  const handleOpenChange = (open: boolean) => {
    if (!open && previewEvent()) {
      return;
    }
    if (!open) {
      resetState();
    }
    props.onOpenChange(open);
  };

  const handleUpdate = (updates: Partial<UploadState>) => {
    setState((prev) => ({ ...prev, ...updates }));
  };

  const handleNext = () => {
    const currentStep = step();
    if (currentStep === 'upload') {
      setUploadReturnStep(null);
      const primary = mediaActions.getPrimaryMedia();
      if (primary?.mediaType === 'video') {
        setStep('metadata');
        return;
      }
      setStep('crop');
      return;
    }
    const currentIndex = FLOW_STEPS.indexOf(currentStep as FlowStep);
    if (currentIndex < FLOW_STEPS.length - 1) {
      setStep(FLOW_STEPS[currentIndex + 1]);
    }
  };

  const handleBack = () => {
    const currentStep = step();
    if (currentStep === 'crop') {
      setStep('upload');
      return;
    }
    const currentIndex = FLOW_STEPS.indexOf(currentStep as FlowStep);
    if (currentIndex > 0) {
      if (currentStep === 'metadata') {
        const primary = mediaActions.getPrimaryMedia();
        if (primary?.mediaType === 'video') {
          setStep('upload');
          return;
        }
      }
      setStep(FLOW_STEPS[currentIndex - 1]);
    } else if (currentIndex === 0) {
      resetState();
    }
  };

  const handleSkipCrop = () => {
    setStep('metadata');
  };

  const mediaActions = useUploadMediaActions({
    state,
    setState,
    setStep,
    getStep: step,
    setUploadReturnStep,
  });

  const { registerFileInput, triggerFilePicker, handleFileInputChange } = useFilePicker(
    mediaActions.handleFilesAdded
  );

  const handleNewUpload = () => {
    resetState();
    batch(() => {
      setViewMode('new');
      setSelectedDraftId(null);
      setSidebarCollapsed(true);
    });
    window.setTimeout(() => triggerFilePicker(), FILE_PICKER_DELAY_MS);
  };

  const processActions = useUploadProcessActions({
    state,
    setState,
    persistDraftMedia: mediaActions.persistDraftMedia,
    refetchDrafts,
    handleClose,
  });

  const handleUploadCancel = () => {
    const returnStep = uploadReturnStep();
    if (returnStep) {
      setStep(returnStep);
      setUploadReturnStep(null);
      return;
    }
    handleClose();
  };

  const draftActions = useUploadDraftActions({
    state,
    setState,
    setStep,
    selectedDraftId,
    setSelectedDraftId,
    setViewMode,
    setSidebarCollapsed,
    openPreview,
    onOpenChange: props.onOpenChange,
    setPreviewEvent,
    previewDraftId,
    setPreviewDraftId,
    refetchDrafts,
    refetchPublishedPosters,
    resetState,
    triggerFilePicker,
    setPostPublishReviewDraftId,
    setPostPublishLookupFailed,
    startBackgroundUpload: processActions.startBackgroundUpload,
  });

  createEffect(() => {
    if (!props.open) {
      setInitialSelectionHandled(false);
      return;
    }
    if (initialSelectionHandled()) return;
    const targetId = props.initialDraftId;
    if (!targetId) return;
    const list = drafts();
    if (!list || list.length === 0) return;
    const target = list.find((draft) => draft.id === targetId);
    if (!target) return;
    setInitialSelectionHandled(true);
    void draftActions.handleSelectDraft(target);
  });

  const handlePreviewClose = () => {
    if (props.open) {
      closePreview();
      return;
    }
    const nextDraftId = postPublishReviewDraftId();
    const shouldReopenReview = !!nextDraftId && !postPublishLookupFailed() && !!props.onRequestReviewDraft;

    batch(() => {
      setPostPublishReviewDraftId(null);
      setPostPublishLookupFailed(false);
      resetPreview();
    });

    if (shouldReopenReview && nextDraftId) {
      props.onRequestReviewDraft?.(nextDraftId);
    }
  };

  createEffect(() => {
    if (props.open) {
      modalHasOpened = true;
      modalCloseHashHandled = false;
      return;
    }
    if (!modalHasOpened) {
      return;
    }
    if (previewEvent() || modalCloseHashHandled) {
      return;
    }
    modalCloseHashHandled = true;
    closeEventHash();
    resetState({ skipPreviewReset: true });
  });

  createEffect(() => {
    if (!props.open) {
      return;
    }

    const posterId = state().posterId;
    if (step() === 'success' && posterId && posterId !== lastPublishedPosterId()) {
      refetchPublishedPosters();
      setLastPublishedPosterId(posterId);
    }
  });

  onCleanup(() => {
    state().media.forEach(revokeMediaPreview);
    revokeObjectUrl(state().previewUrl);
  });

  const showSidebar = createMemo(() => {
    if (isMobile()) {
      if (viewMode() === 'empty') {
        return true;
      }
      return !sidebarCollapsed();
    }
    return true;
  });

  const showContent = createMemo(() => {
    if (isMobile()) {
      return sidebarCollapsed() && viewMode() !== 'empty';
    }
    return viewMode() !== 'empty';
  });

  return {
    isAuthenticated,
    isMobile,
    viewMode,
    step,
    state,
    selectedDraftId,
    sidebarCollapsed,
    draftsExpanded,
    publishedExpanded,
    previewEvent,
    previewDraftId,
    drafts,
    draftsLoading,
    publishedPosters,
    publishedLoading,
    showSidebar,
    showContent,
    visiblePublishedPosters,
    registerFileInput,
    handleOpenChange,
    handleClose,
    handleFileInputChange,
    handleFilesAdded: mediaActions.handleFilesAdded,
    handleSetPrimaryMedia: mediaActions.handleSetPrimaryMedia,
    handleRemoveMedia: mediaActions.handleRemoveMedia,
    handleMoveMedia: mediaActions.handleMoveMedia,
    handlePersistDraftMedia: mediaActions.persistDraftMedia,
    handleSelectDraft: draftActions.handleSelectDraft,
    handleSelectPublished: draftActions.handleSelectPublished,
    handleDeleteDraft: draftActions.handleDeleteDraft,
    handleDeletePublished,
    handleRetryDraft: draftActions.handleRetryDraft,
    handleNewUpload,
    handleUpdate,
    handleNext,
    handleBack,
    handleSkipCrop,
    handleChangeImage: mediaActions.handleChangeImage,
    handleEditImage: mediaActions.handleEditImage,
    handleUploadCancel,
    handleDraftSaved: draftActions.handleDraftSaved,
    handleDraftRemoved: draftActions.handleDraftRemoved,
    handlePublishSuccess: draftActions.handlePublishSuccess,
    handleViewPoster: draftActions.handleViewPoster,
    handlePreviewClose,
    handleProcess: processActions.handleProcess,
    setSidebarCollapsed,
    setDraftsExpanded,
    setPublishedExpanded,
  };
}
