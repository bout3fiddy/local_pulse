import { createSignal, createEffect, createResource, onCleanup, Show, createMemo } from 'solid-js';
import { Dialog } from '@kobalte/core/dialog';
import { useAuth, getAccessToken } from '@stores/auth';
import { showError, showSuccess } from '@stores/toast';
import type { FlowStep, UploadState } from './types';
import type { Draft } from '@lib/api/drafts';
import { fetchDrafts, deleteDraft, getDraftImageUrl } from '@lib/api/drafts';
import type { EventSummary } from '@/types/event';
import { fetchUserPosters, deleteUserPoster, type UserPoster } from '@lib/api/events';
import { getDeletedPosterIds, markPosterDeleted, clearPosterDeleted } from '@lib/cache/optimisticActions';
import { Button } from '@/components/ui';
import { validateImageFile, ACCEPTED_TYPES_STRING } from '@/utils/fileValidation';
import { useMobile } from '@/hooks/useMobile';
import { revokeObjectUrl } from '@/utils/objectUrl';
import {
  createEventSummaryFallback,
  createEventSummaryFromUserPoster,
  createEventSlug,
  updateUrlHash,
} from '@/utils/event';
import DraftsSidebar from './DraftsSidebar';
import UploadFlow from './UploadFlow';
import EventExpansion from '@/components/EventExpansion';

interface UploadModalProps {
  open: boolean;
  onOpenChange: (open: boolean) => void;
}

type ViewMode = 'empty' | 'new' | 'draft';

const INITIAL_STATE: UploadState = {
  file: null,
  croppedBlob: null,
  previewUrl: null,
  urls: [],
  ticketUrl: '',
  locationHint: '',
  extraContext: '',
  uploading: false,
  progress: 0,
  error: null,
  posterId: null,
  draftId: null,
  imageStoragePath: null,
};

const FLOW_STEPS: FlowStep[] = ['crop', 'metadata', 'progress', 'success'];

function UploadModal(props: UploadModalProps) {
  const { isAuthenticated, user } = useAuth();
  const [viewMode, setViewMode] = createSignal<ViewMode>('empty');
  const [step, setStep] = createSignal<FlowStep | 'upload'>('upload');
  const [state, setState] = createSignal<UploadState>(INITIAL_STATE);
  const [selectedDraftId, setSelectedDraftId] = createSignal<string | null>(null);
  const isMobile = useMobile();
  const [sidebarCollapsed, setSidebarCollapsed] = createSignal(false);
  const [lastPublishedPosterId, setLastPublishedPosterId] = createSignal<string | null>(null);
  const [optimisticDeletedPosters, setOptimisticDeletedPosters] = createSignal<string[]>([]);
  const [previewEvent, setPreviewEvent] = createSignal<EventSummary | null>(null);
  const [sidebarExpandedSection, setSidebarExpandedSection] = createSignal<'drafts' | 'published' | null>('drafts');
  let fileInputRef: HTMLInputElement | undefined;

  const [drafts, { refetch: refetchDrafts }] = createResource(
    () => props.open && isAuthenticated(),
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
      return props.open && isAuthenticated() && token ? token : null;
    },
    async (token) => {
      try {
        return await fetchUserPosters(token);
      } catch {
        return [];
      }
    }
  );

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

  const handleChangeImage = () => {
    triggerFilePicker();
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

  const handleFileInputChange = (e: Event) => {
    const input = e.target as HTMLInputElement;
    const file = input.files?.[0];
    if (file) {
      handleFileSelected(file);
    }
    input.value = '';
  };

  const triggerFilePicker = () => {
    fileInputRef?.click();
  };

  const handleNewUpload = () => {
    resetState();
    setViewMode('new');
    setSelectedDraftId(null);
    setSidebarCollapsed(true);
    setTimeout(() => triggerFilePicker(), 100);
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
        // Failed to get image URL - continue without it
      }
    }

    setState({
      file: null,
      croppedBlob: null,
      previewUrl,
      urls: draft.urls ?? [],
      ticketUrl: draft.ticket_url ?? '',
      locationHint: draft.location_hint ?? '',
      extraContext: draft.extra_context ?? '',
      uploading: false,
      progress: 0,
      error: null,
      posterId: null,
      draftId: draft.id,
      imageStoragePath: draft.image_storage_path,
    });

    if (previewUrl) {
      setStep('metadata');
    } else {
      setStep('crop');
      setTimeout(() => triggerFilePicker(), 100);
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

  return (
    <>
      <Show when={props.open && !previewEvent()}>
        <Dialog open={props.open} onOpenChange={handleOpenChange}>
          <input
            ref={fileInputRef}
            type="file"
            accept={ACCEPTED_TYPES_STRING}
            class="hidden"
            onChange={handleFileInputChange}
          />
          <Dialog.Portal>
            <Dialog.Overlay
              class="fixed inset-0 bg-black/80 backdrop-blur-sm"
              style={{ "z-index": "var(--z-modal)" }}
            />

            <div class="fixed inset-0 flex items-center justify-center p-4" style={{ "z-index": "var(--z-modal)" }}>
              <Dialog.Content
                class="w-full max-w-4xl h-[85vh] max-h-[700px] border-2 border-accent-cyan bg-bg-primary shadow-brutal flex flex-col overflow-hidden"
              >
                <div class="flex items-center justify-between px-4 py-3 border-b border-border bg-bg-secondary">
                  <Dialog.Title class="font-mono text-lg font-bold uppercase tracking-wider text-accent-cyan">
                    Publish Poster
                  </Dialog.Title>
                  <Dialog.CloseButton
                    onClick={handleClose}
                    class="close-btn"
                    aria-label="Close"
                  />
                </div>

                <Show
                  when={isAuthenticated()}
                  fallback={
                    <div class="flex-1 flex items-center justify-center p-6">
                      <div class="text-center">
                        <div class="size-16 mx-auto mb-4 border-2 border-fg-tertiary flex items-center justify-center">
                          <svg class="size-8 text-fg-tertiary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                            <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 15v2m-6 4h12a2 2 0 002-2v-6a2 2 0 00-2-2H6a2 2 0 00-2 2v6a2 2 0 002 2zm10-10V7a4 4 0 00-8 0v4h8z" />
                          </svg>
                        </div>
                        <p class="font-mono text-fg-secondary mb-4">
                          Please sign in to upload posters.
                        </p>
                        <Button variant="primary" size="lg" onClick={handleClose}>
                          Close
                        </Button>
                      </div>
                    </div>
                  }
                >
                  <div class="flex-1 flex overflow-hidden">
                    <Show when={isMobile() && sidebarCollapsed() && viewMode() !== 'empty'}>
                      <button
                        type="button"
                        onClick={() => setSidebarCollapsed(false)}
                        class="absolute top-14 left-4 z-10 p-2 bg-bg-secondary border border-border text-fg-secondary hover:text-fg-primary transition-colors"
                      >
                        <svg class="size-5" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                          <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 6h16M4 12h16M4 18h16" />
                        </svg>
                      </button>
                    </Show>

                    <Show when={showSidebar()}>
                      <div
                        class="flex-shrink-0 overflow-hidden"
                        classList={{
                          'w-full': isMobile(),
                          'w-64': !isMobile(),
                        }}
                      >
                        <DraftsSidebar
                          drafts={drafts() ?? []}
                          draftsLoading={drafts.loading}
                          publishedPosters={visiblePublishedPosters()}
                          publishedLoading={publishedPosters.loading}
                          selectedDraftId={selectedDraftId()}
                          onSelectDraft={handleSelectDraft}
                          onSelectPublished={handleSelectPublished}
                          onDeleteDraft={handleDeleteDraft}
                          onDeletePublished={handleDeletePublished}
                          onNewUpload={handleNewUpload}
                          isNewUpload={viewMode() === 'new'}
                          expandedSection={sidebarExpandedSection}
                          onExpandedSectionChange={setSidebarExpandedSection}
                        />
                      </div>
                    </Show>

                    <Show when={showContent()}>
                      <div class="flex-1 overflow-hidden">
                        <UploadFlow
                          step={step()}
                          state={state()}
                          onUpdate={handleUpdate}
                          onNext={handleNext}
                          onBack={handleBack}
                          onClose={handleClose}
                          onSkipCrop={handleSkipCrop}
                          onChangeImage={handleChangeImage}
                          onDraftSaved={handleDraftSaved}
                          onDraftRemoved={handleDraftRemoved}
                          onViewPoster={handleViewPoster}
                          draftId={state().draftId}
                        />
                      </div>
                    </Show>

                    <Show when={!showContent() && !isMobile()}>
                      <div class="flex-1 flex items-center justify-center bg-bg-primary">
                        <div class="text-center p-8">
                          <div class="size-20 mx-auto mb-6 border-2 border-dashed border-fg-tertiary flex items-center justify-center">
                            <svg class="size-10 text-fg-tertiary" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M4 16l4.586-4.586a2 2 0 012.828 0L16 16m-2-2l1.586-1.586a2 2 0 012.828 0L20 14m-6-6h.01M6 20h12a2 2 0 002-2V6a2 2 0 00-2-2H6a2 2 0 00-2 2v12a2 2 0 002 2z" />
                            </svg>
                          </div>
                          <p class="font-mono text-fg-secondary mb-2">
                            Select a draft to continue editing
                          </p>
                          <p class="font-mono text-sm text-fg-tertiary mb-6">
                            or start a new upload
                          </p>
                          <Button variant="primary" onClick={handleNewUpload}>
                            <svg class="size-4" fill="none" stroke="currentColor" viewBox="0 0 24 24">
                              <path stroke-linecap="round" stroke-linejoin="round" stroke-width="2" d="M12 4v16m8-8H4" />
                            </svg>
                            New Upload
                          </Button>
                        </div>
                      </div>
                    </Show>
                  </div>
                </Show>
              </Dialog.Content>
            </div>
          </Dialog.Portal>
        </Dialog>
      </Show>

      <Show when={previewEvent()}>
        <EventExpansion
          event={previewEvent()!}
          onClose={handlePreviewClose}
          detail={null}
        />
      </Show>
    </>
  );
}

export default UploadModal;
