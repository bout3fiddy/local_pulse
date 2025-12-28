import { createSignal, createEffect, createResource, onCleanup, Show, createMemo } from 'solid-js';
import { Dialog } from '@kobalte/core/dialog';
import { useAuth, getAccessToken } from '@stores/auth';
import { showError, showSuccess } from '@stores/toast';
import type { FlowStep, UploadState } from './types';
import type { Draft } from '@lib/api/drafts';
import { fetchDrafts, deleteDraft, getDraftImageUrl } from '@lib/api/drafts';
import { fetchUserPosters } from '@lib/api/events';
import { Button } from '@/components/ui';
import { CloseIcon } from '@/components/icons';
import DraftsSidebar from './DraftsSidebar';
import UploadFlow from './UploadFlow';

const ACCEPTED_TYPES = ['image/jpeg', 'image/png', 'image/webp'];
const MAX_SIZE_MB = 10;
const MAX_SIZE_BYTES = MAX_SIZE_MB * 1024 * 1024;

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
  const { isAuthenticated } = useAuth();
  const [viewMode, setViewMode] = createSignal<ViewMode>('empty');
  const [step, setStep] = createSignal<FlowStep | 'upload'>('upload');
  const [state, setState] = createSignal<UploadState>(INITIAL_STATE);
  const [selectedDraftId, setSelectedDraftId] = createSignal<string | null>(null);
  const [isMobile, setIsMobile] = createSignal(false);
  const [sidebarCollapsed, setSidebarCollapsed] = createSignal(false);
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

  const [publishedPosters] = createResource(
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

  const checkMobile = () => {
    setIsMobile(window.innerWidth < 768);
  };

  createEffect(() => {
    checkMobile();
    window.addEventListener('resize', checkMobile);
    onCleanup(() => window.removeEventListener('resize', checkMobile));
  });

  const resetState = () => {
    const currentPreview = state().previewUrl;
    if (currentPreview && !currentPreview.startsWith('http')) {
      URL.revokeObjectURL(currentPreview);
    }
    setState(INITIAL_STATE);
    setStep('upload');
    setViewMode('empty');
    setSelectedDraftId(null);
  };

  const handleClose = () => {
    resetState();
    props.onOpenChange(false);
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

  const validateFile = (file: File): string | null => {
    if (!ACCEPTED_TYPES.includes(file.type)) {
      return 'Invalid file type. Please upload a JPG, PNG, or WebP image.';
    }
    if (file.size > MAX_SIZE_BYTES) {
      return `File too large. Maximum size is ${MAX_SIZE_MB}MB.`;
    }
    return null;
  };

  const handleFileSelected = (file: File) => {
    const validationError = validateFile(file);
    if (validationError) {
      setState((prev) => ({ ...prev, error: validationError }));
      return;
    }

    const currentPreview = state().previewUrl;
    if (currentPreview && !currentPreview.startsWith('http')) {
      URL.revokeObjectURL(currentPreview);
    }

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
        previewUrl = await getDraftImageUrl(draft.image_storage_path);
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

  const handleDraftSaved = () => {
    refetchDrafts();
  };

  createEffect(() => {
    if (!props.open) {
      resetState();
    }
  });

  onCleanup(() => {
    const currentPreview = state().previewUrl;
    if (currentPreview && !currentPreview.startsWith('http')) {
      URL.revokeObjectURL(currentPreview);
    }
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

  return (
    <Dialog open={props.open} onOpenChange={props.onOpenChange}>
      <input
        ref={fileInputRef}
        type="file"
        accept={ACCEPTED_TYPES.join(',')}
        class="hidden"
        onChange={handleFileInputChange}
      />
      <Dialog.Portal>
        <Dialog.Overlay class="fixed inset-0 bg-black/80 backdrop-blur-sm" style={{ "z-index": "var(--z-modal)" }} />

        <div class="fixed inset-0 flex items-center justify-center p-4" style={{ "z-index": "var(--z-modal)" }}>
          <Dialog.Content class="w-full max-w-4xl h-[85vh] max-h-[700px] border-2 border-accent-cyan bg-bg-primary shadow-brutal flex flex-col overflow-hidden">
            <div class="flex items-center justify-between px-4 py-3 border-b border-border bg-bg-secondary">
              <Dialog.Title class="font-mono text-lg font-bold uppercase tracking-wider text-accent-cyan">
                Publish Poster
              </Dialog.Title>
              <Dialog.CloseButton
                onClick={handleClose}
                class="text-fg-secondary transition-colors hover:text-accent-magenta"
              >
                <CloseIcon class="size-5" />
              </Dialog.CloseButton>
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
                      publishedPosters={publishedPosters() ?? []}
                      publishedLoading={publishedPosters.loading}
                      selectedDraftId={selectedDraftId()}
                      onSelectDraft={handleSelectDraft}
                      onDeleteDraft={handleDeleteDraft}
                      onNewUpload={handleNewUpload}
                      isNewUpload={viewMode() === 'new'}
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
  );
}

export default UploadModal;
