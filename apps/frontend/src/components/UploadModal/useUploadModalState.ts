import { batch, createEffect, createMemo, createSignal, onCleanup } from 'solid-js';
import type { Accessor } from 'solid-js';
import { useAuth } from '@/stores/auth';
import type { Draft } from '@/lib/api/drafts';
import { type UserPoster } from '@/lib/api/events';
import type { EventSummary } from '@/types/event';
import { useMobile } from '@/hooks/useMobile';
import { revokeObjectUrl } from '@/utils/objectUrl';
import {
  closeEventHash,
} from '@/utils/event';
import type { FlowStep, UploadModalProps, UploadState, ViewMode } from './types';
import { useFilePicker } from './useFilePicker';
import { useUploadResources } from './useUploadResources';
import { useUploadPreviewState } from './useUploadPreviewState';
import { usePublishedPostersState } from './usePublishedPostersState';
import { useUploadMediaActions } from './useUploadMediaActions';
import { useUploadProcessActions } from './useUploadProcessActions';
import { useUploadDraftActions } from './useUploadDraftActions';
import {
  revokeMediaPreview,
} from './uploadStateUtils';

const FILE_PICKER_DELAY_MS = 100;
export { parseUrlsFromBackend } from './uploadStateUtils';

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
    initialState: INITIAL_STATE,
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
