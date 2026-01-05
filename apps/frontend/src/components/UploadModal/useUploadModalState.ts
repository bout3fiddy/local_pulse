import {
  createEffect,
  createMemo,
  createResource,
  createSignal,
  onCleanup,
} from 'solid-js';
import type { Resource } from 'solid-js';
import { useAuth, getAccessToken } from '@stores/auth';
import { showError, showSuccess } from '@stores/toast';
import type { Draft } from '@lib/api/drafts';
import { deleteDraft, fetchDrafts, getDraftImageUrl } from '@lib/api/drafts';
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

    setState(buildDraftState(draft, previewUrl));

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
      return posters;
    }
    return posters.filter((poster) => !deleted.has(poster.poster_id));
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
    setSidebarCollapsed,
    setDraftsExpanded,
    setPublishedExpanded,
  };
}
