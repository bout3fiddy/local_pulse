import {
  createEffect,
  createMemo,
  createResource,
  createSignal,
  onCleanup,
} from 'solid-js';
import type { Resource } from 'solid-js';
import { useAuth, getAccessToken } from '@stores/auth';
import { showError, showSuccess, showInfo } from '@stores/toast';
import type { Draft } from '@lib/api/drafts';
import { deleteDraft, fetchDrafts, getDraftImageUrl, createDraft, updateDraft, uploadDraftImage, retryDraft } from '@lib/api/drafts';
import { deleteUserPoster, fetchUserPosters, type UserPoster } from '@lib/api/events';
import {
  clearPosterDeleted,
  getDeletedPosterIds,
  markPosterDeleted,
} from '@lib/cache/optimisticActions';
import type { EventSummary } from '@/types/event';
import { useMobile } from '@/hooks/useMobile';
import { revokeObjectUrl } from '@/utils/objectUrl';
import {
  createEventSummaryFallback,
  createEventSummaryFromUserPoster,
  createEventSlug,
  updateUrlHash,
} from '@/utils/event';
import { validateImageFile } from '@/utils/fileValidation';
import type { FlowStep, UploadModalProps, UploadState, ViewMode } from './types';

const FILE_PICKER_DELAY_MS = 100;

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

interface FilePickerControls {
  registerFileInput: (el: HTMLInputElement) => void;
  triggerFilePicker: () => void;
  handleFileInputChange: (event: Event) => void;
}

interface UploadResources {
  drafts: Resource<Draft[]>;
  publishedPosters: Resource<UserPoster[]>;
  refetchDrafts: () => void;
  refetchPublishedPosters: () => void;
}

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
  drafts: Resource<Draft[]>;
  publishedPosters: Resource<UserPoster[]>;
  showSidebar: () => boolean;
  showContent: () => boolean;
  visiblePublishedPosters: () => UserPoster[];
  registerFileInput: (el: HTMLInputElement) => void;
  handleOpenChange: (open: boolean) => void;
  handleClose: () => void;
  handleFileInputChange: (event: Event) => void;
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
  handleDraftSaved: () => void;
  handleDraftRemoved: (draftId: string) => void;
  handleViewPoster: () => void;
  handlePreviewClose: () => void;
  handleProcess: () => Promise<void>;
  setSidebarCollapsed: (collapsed: boolean) => void;
  setDraftsExpanded: (expanded: boolean) => void;
  setPublishedExpanded: (expanded: boolean) => void;
}

function useFilePicker(onFileSelected: (file: File) => void): FilePickerControls {
  let fileInputRef: HTMLInputElement | undefined;

  const registerFileInput = (el: HTMLInputElement) => {
    fileInputRef = el;
  };

  const triggerFilePicker = () => {
    fileInputRef?.click();
  };

  const handleFileInputChange = (event: Event) => {
    const input = event.target as HTMLInputElement;
    const file = input.files?.[0];
    if (file) {
      onFileSelected(file);
    }
    input.value = '';
  };

  return {
    registerFileInput,
    triggerFilePicker,
    handleFileInputChange,
  };
}

function useUploadResources(open: () => boolean, isAuthenticated: () => boolean): UploadResources {
  const [drafts, { refetch: refetchDrafts }] = createResource(
    () => open() && isAuthenticated(),
    async () => {
      try {
        return await fetchDrafts();
      } catch {
        return [];
      }
    }
  );

  const [publishedPosters, { refetch: refetchPublishedPosters }] = createResource(
    () => {
      const token = getAccessToken();
      return open() && isAuthenticated() && token ? token : null;
    },
    async (token) => {
      try {
        return await fetchUserPosters(token);
      } catch {
        return [];
      }
    }
  );

  return {
    drafts,
    publishedPosters,
    refetchDrafts,
    refetchPublishedPosters,
  };
}

function buildDraftState(draft: Draft, previewUrl: string | null): UploadState {
  return {
    ...INITIAL_STATE,
    previewUrl,
    urls: parseUrlsFromBackend(draft.urls),
    ticketUrl: draft.ticket_url ?? '',
    locationHint: draft.location_hint ?? '',
  venuePlaceId: null,
  extraContext: draft.extra_context ?? '',
  draftId: draft.id,
  imageStoragePath: draft.image_storage_path,
  draftStatus: (draft as any).status ?? null,
  draftError: (draft as any).error_message ?? null,
  draftMetadata: (draft as any).metadata ?? null,
};
}

export function useUploadModalState(props: UploadModalProps): UploadModalState {
  const { isAuthenticated, user } = useAuth();
  const isMobile = useMobile();
  const [viewMode, setViewMode] = createSignal<ViewMode>('empty');
  const [step, setStep] = createSignal<FlowStep | 'upload'>('upload');
  const [state, setState] = createSignal<UploadState>(INITIAL_STATE);
  const [selectedDraftId, setSelectedDraftId] = createSignal<string | null>(null);
  const [sidebarCollapsed, setSidebarCollapsed] = createSignal(false);
  const [lastPublishedPosterId, setLastPublishedPosterId] = createSignal<string | null>(null);
  const [optimisticDeletedPosters, setOptimisticDeletedPosters] = createSignal<string[]>([]);
  const [previewEvent, setPreviewEvent] = createSignal<EventSummary | null>(null);
  const [draftsExpanded, setDraftsExpanded] = createSignal(true);
  const [publishedExpanded, setPublishedExpanded] = createSignal(false);

  const {
    drafts,
    publishedPosters,
    refetchDrafts,
    refetchPublishedPosters,
  } = useUploadResources(() => props.open, isAuthenticated);

  const resetState = () => {
    revokeObjectUrl(state().previewUrl);
    setState(INITIAL_STATE);
    setStep('upload');
    setViewMode('empty');
    setSelectedDraftId(null);
    setLastPublishedPosterId(null);
    setOptimisticDeletedPosters([]);
    setPreviewEvent(null);
  };

  const handleClose = () => {
    resetState();
    props.onOpenChange(false);
  };

  const handleOpenChange = (open: boolean) => {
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
    const currentIndex = FLOW_STEPS.indexOf(currentStep as FlowStep);
    if (currentIndex < FLOW_STEPS.length - 1) {
      setStep(FLOW_STEPS[currentIndex + 1]);
    }
  };

  const handleBack = () => {
    const currentStep = step();
    if (currentStep === 'crop') {
      resetState();
      return;
    }
    const currentIndex = FLOW_STEPS.indexOf(currentStep as FlowStep);
    if (currentIndex > 0) {
      setStep(FLOW_STEPS[currentIndex - 1]);
    } else if (currentIndex === 0) {
      resetState();
    }
  };

  const handleSkipCrop = () => {
    setStep('metadata');
  };

  const handleFileSelected = (file: File) => {
    const validationError = validateImageFile(file);
    if (validationError) {
      setState((prev) => ({ ...prev, error: validationError }));
      return;
    }

    revokeObjectUrl(state().previewUrl);

    const previewUrl = URL.createObjectURL(file);
    setState((prev) => ({
      ...prev,
      file,
      previewUrl,
      croppedBlob: null,
      imageStoragePath: null,
      error: null,
    }));
    setStep('crop');
  };

  const { registerFileInput, triggerFilePicker, handleFileInputChange } = useFilePicker(handleFileSelected);

  const handleChangeImage = () => {
    triggerFilePicker();
  };

  const handleEditImage = () => {
    if (state().previewUrl) {
      setStep('crop');
    }
  };

  const handleNewUpload = () => {
    resetState();
    setViewMode('new');
    setSelectedDraftId(null);
    setSidebarCollapsed(true);
    window.setTimeout(() => triggerFilePicker(), FILE_PICKER_DELAY_MS);
  };

  const handleSelectDraft = async (draft: Draft) => {
    setSelectedDraftId(draft.id);
    setViewMode('draft');
    setSidebarCollapsed(true);

    let previewUrl: string | null = null;
    if (draft.image_storage_path) {
      try {
        previewUrl = await getDraftImageUrl(draft.id);
      } catch {
        // Failed to get image URL - continue without it.
      }
    }

    const draftState = buildDraftState(draft, previewUrl);
    setState(draftState);

    // If draft is ready, open in editor view (Pulse Editor) instead of metadata form
    if ((draft as any).status === 'ready') {
      const meta = (draft as any).metadata as Record<string, unknown> | null;
      const posterId = (meta?.poster_id as string) || draft.id;
      const posterUrl =
        (meta?.poster_url as string | undefined) ||
        previewUrl ||
        draft.image_storage_path ||
        null;
      const readyEvent = createEventSummaryFallback({
        posterId,
        posterUrl,
        title: (meta?.event_title as string | undefined) || draft.location_hint || 'Draft',
        venueName: (meta?.venue_name as string | undefined) || null,
        published: false,
      });
      setPreviewEvent(readyEvent);
      updateUrlHash(createEventSlug(readyEvent));
      // Close modal content while editor is open
      props.onOpenChange(false);
      return;
    }

    if (previewUrl) {
      setStep('metadata');
    } else {
      setStep('crop');
      window.setTimeout(() => triggerFilePicker(), FILE_PICKER_DELAY_MS);
    }
  };

  const handleDeleteDraft = async (draftId: string) => {
    try {
      await deleteDraft(draftId);
      if (selectedDraftId() === draftId) {
        resetState();
      }
      refetchDrafts();
      showSuccess('Draft deleted');
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to delete draft';
      showError(message);
    }
  };

  const handleDeletePublished = async (posterId: string) => {
    const token = getAccessToken();
    const userData = user();
    const userKey = userData?.email ?? userData?.id ?? null;
    if (!token || !userKey) {
      showError('Please sign in to manage posters');
      return;
    }

    try {
      setOptimisticDeletedPosters((prev) =>
        prev.includes(posterId) ? prev : [...prev, posterId]
      );
      markPosterDeleted(userKey, posterId);
      await deleteUserPoster(posterId, token);
      await refetchPublishedPosters();
      clearPosterDeleted(userKey, posterId);
      setOptimisticDeletedPosters(getDeletedPosterIds(userKey));
      showSuccess('Poster deleted');
    } catch (err) {
      clearPosterDeleted(userKey, posterId);
      setOptimisticDeletedPosters((prev) => prev.filter((id) => id !== posterId));
      const message = err instanceof Error ? err.message : 'Failed to delete poster';
      showError(message);
    }
  };

  const handleDraftSaved = () => {
    refetchDrafts();
  };

  const handleDraftRemoved = (draftId: string) => {
    if (selectedDraftId() === draftId) {
      setSelectedDraftId(null);
    }
    refetchDrafts();
  };

  const handleRetryDraft = async (draftId: string) => {
    try {
      await retryDraft(draftId);
      if (state().draftId === draftId) {
        setState((prev) => ({ ...prev, draftStatus: 'processing', draftError: null }));
      }
      refetchDrafts();
      showInfo('Retrying draft processing');
    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to retry draft';
      showError(message);
    }
  };

  const handleSelectPublished = (poster: UserPoster) => {
    const event = createEventSummaryFromUserPoster(poster);
    setPreviewEvent(event);
    updateUrlHash(createEventSlug(event));
  };

  const handlePreviewClose = () => {
    setPreviewEvent(null);
    updateUrlHash(null);
  };

  const handleViewPoster = () => {
    const posterId = state().posterId;
    if (!posterId) return;

    setPreviewEvent(
      createEventSummaryFallback({
        posterId,
        posterUrl: state().previewUrl,
      })
    );
  };

  /**
   * Handle "Process" button click:
   * 1. Ensure draft is saved with image
   * 2. Start background upload (fire and forget)
   * 3. Show toast notification
   * 4. Close modal
   */
  const handleProcess = async () => {
    const token = getAccessToken();
    if (!token) {
      showError('Please sign in to upload posters');
      return;
    }

    let draftId = state().draftId;
    let imagePath = state().imageStoragePath;

    try {
      // First, ensure we have a saved draft with image
      // Upload image if needed
      const currentFile = state().file;
      if (!imagePath && currentFile) {
        const imageBlob = state().croppedBlob || currentFile;
        imagePath = await uploadDraftImage(imageBlob, currentFile.name);
        setState((prev) => ({ ...prev, imageStoragePath: imagePath }));
      }

      // Create or update draft
      const draftData = {
        urls: state().urls,
        ticket_url: state().ticketUrl || null,
        location_hint: state().locationHint || null,
        extra_context: state().extraContext || null,
        image_storage_path: imagePath,
      };

      if (draftId) {
        await updateDraft(draftId, { ...draftData, status: 'processing', error_message: null });
        setState((prev) => ({ ...prev, draftStatus: 'processing', draftError: null }));
      } else {
        const draft = await createDraft({
          ...draftData,
          image_storage_path: imagePath,
          status: 'processing',
        });
        draftId = draft.id;
        setState((prev) => ({ ...prev, draftId: draft.id, draftStatus: 'processing' }));
      }

      // Start background upload (fire and forget)
      // The upload will happen in background and update draft status
      void startBackgroundUpload(draftId, token);

      // Show toast and close modal
      showInfo("We're extracting event details - we'll let you know when it's ready");
      refetchDrafts();
      handleClose();

    } catch (err) {
      const message = err instanceof Error ? err.message : 'Failed to start processing';
      showError(message);
      if (draftId) {
        setState((prev) => ({ ...prev, draftStatus: 'failed', draftError: message }));
      }
    }
  };

  /**
   * Start background upload without blocking.
   * This uploads the poster and polls for status updates.
   * Since we're not waiting, the user can close the modal.
   */
  const startBackgroundUpload = async (draftId: string, token: string) => {
    try {
      // Get image blob
      let imageBlob: Blob | File | null = state().croppedBlob || state().file;

      // For drafts: fetch from storage if needed
      const previewUrl = state().previewUrl;
      if (!imageBlob && previewUrl && state().imageStoragePath) {
        const response = await fetch(previewUrl);
        if (!response.ok) {
          throw new Error('Failed to fetch draft image');
        }
        imageBlob = await response.blob();
      }

      if (!imageBlob) {
        throw new Error('No image to upload');
      }

      const formData = new FormData();
      formData.append('file', imageBlob, state().file?.name || 'poster.jpg');

      if (state().urls.length > 0) {
        formData.append('user_provided_urls', JSON.stringify(state().urls));
      }
      if (state().ticketUrl) {
        formData.append('ticketing_url', state().ticketUrl);
      }
      if (state().locationHint) {
        formData.append('location_hint', state().locationHint);
      }
      const venuePlaceId = state().venuePlaceId;
      if (venuePlaceId) {
        formData.append('venue_place_id', venuePlaceId);
      }
      if (state().extraContext) {
        formData.append('extra_context', state().extraContext);
      }
      formData.append('draft_id', draftId);

      // Upload to backend
      const response = await fetch('/ingestion/api/v1/upload', {
        method: 'POST',
        headers: {
          Authorization: `Bearer ${token}`,
        },
        body: formData,
      });

      if (!response.ok) {
        const text = await response.text();
        let errorDetail = 'Upload failed';
        try {
          const error = JSON.parse(text);
          errorDetail = error.detail || errorDetail;
        } catch {
          // Ignore parse error
        }
        throw new Error(errorDetail);
      }

      // Upload started successfully - backend will process draft in background
      // Refetch drafts to update status
      refetchDrafts();

    } catch (err) {
      const message = err instanceof Error ? err.message : 'Background upload failed';
      showError(message);
      // Best effort status update
      try {
        await updateDraft(draftId, { status: 'failed', error_message: message });
        setState((prev) => ({ ...prev, draftStatus: 'failed', draftError: message }));
      } catch {
        /* ignore secondary failure */
      }
    }
  };

  createEffect(() => {
    if (!props.open) {
      if (previewEvent()) {
        updateUrlHash(null);
      }
      resetState();
    }
  });

  createEffect(() => {
    const userData = user();
    const userKey = userData?.email ?? userData?.id ?? null;
    if (!props.open || !userKey) {
      setOptimisticDeletedPosters([]);
      return;
    }
    setOptimisticDeletedPosters(getDeletedPosterIds(userKey));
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
    revokeObjectUrl(state().previewUrl);
  });

  const showSidebar = createMemo(() => {
    if (isMobile()) {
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

  const visiblePublishedPosters = createMemo(() => {
    const posters = publishedPosters() ?? [];
    const deleted = new Set(optimisticDeletedPosters());
    if (deleted.size === 0) {
      return posters.filter((poster) => poster.published !== false);
    }
    return posters
      .filter((poster) => poster.published !== false)
      .filter((poster) => !deleted.has(poster.poster_id));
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
    drafts,
    publishedPosters,
    showSidebar,
    showContent,
    visiblePublishedPosters,
    registerFileInput,
    handleOpenChange,
    handleClose,
    handleFileInputChange,
    handleSelectDraft,
    handleSelectPublished,
    handleDeleteDraft,
    handleDeletePublished,
    handleRetryDraft,
    handleNewUpload,
    handleUpdate,
    handleNext,
    handleBack,
    handleSkipCrop,
    handleChangeImage,
    handleEditImage,
    handleDraftSaved,
    handleDraftRemoved,
    handleViewPoster,
    handlePreviewClose,
    handleProcess,
    setSidebarCollapsed,
    setDraftsExpanded,
    setPublishedExpanded,
  };
}
