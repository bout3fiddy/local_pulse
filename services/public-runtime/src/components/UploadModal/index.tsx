import { Show, Suspense, lazy } from 'solid-js';
import { ACCEPTED_TYPES_STRING } from '@/utils/fileValidation';
import { ModalShell, Spinner } from '@/components/ui';
import { MODAL_SURFACE_BASE_CLASS } from '@/components/ui/modalPrimitives';
import DraftsSidebar from './DraftsSidebar';
import UploadFlow from './UploadFlow';
import UploadModalAuthFallback from './UploadModalAuthFallback';
import UploadModalEmptyState from './UploadModalEmptyState';
import UploadModalHeader from './UploadModalHeader';
import type { UploadModalProps } from './types';
import { useUploadModalState } from './useUploadModalState';

const EventExpansion = lazy(() => import('@/components/EventExpansion'));

function UploadModal(props: UploadModalProps) {
  const modal = useUploadModalState(props);

  return (
    <>
      <Show when={props.open && !modal.previewEvent()}>
        <>
          <input
            ref={modal.registerFileInput}
            type="file"
            accept={ACCEPTED_TYPES_STRING}
            multiple
            class="hidden"
            onChange={modal.handleFileInputChange}
          />
          <ModalShell
            open={props.open}
            onOpenChange={modal.handleOpenChange}
            overlayClass="modal-overlay modal-overlay--dark"
            contentClass={`${MODAL_SURFACE_BASE_CLASS} max-w-4xl h-[85vh] max-h-[700px] flex flex-col overflow-hidden`}
          >
            <UploadModalHeader onClose={modal.handleClose} />

            <Show
              when={modal.isAuthenticated()}
              fallback={<UploadModalAuthFallback onClose={modal.handleClose} />}
            >
              <Suspense fallback={<div class="flex-1 flex overflow-hidden relative" />}>
                <div class="flex-1 flex overflow-hidden relative">
                  <Show
                    when={
                      modal.isMobile() &&
                      modal.sidebarCollapsed() &&
                      modal.viewMode() !== 'empty'
                    }
                  >
                    <button
                      type="button"
                      onClick={() => modal.setSidebarCollapsed(false)}
                      class="absolute top-14 left-4 z-10 p-2 bg-bg-secondary border border-border text-fg-secondary hover:text-fg-primary transition-colors"
                    >
                      <svg
                        class="size-5"
                        fill="none"
                        stroke="currentColor"
                        viewBox="0 0 24 24"
                      >
                        <path
                          stroke-linecap="round"
                          stroke-linejoin="round"
                          stroke-width="2"
                          d="M4 6h16M4 12h16M4 18h16"
                        />
                      </svg>
                    </button>
                  </Show>

                  <Show when={modal.showSidebar()}>
                    <div
                      class="flex-shrink-0 overflow-hidden"
                      classList={{
                        'w-full': modal.isMobile(),
                        'w-64': !modal.isMobile(),
                      }}
                    >
                      <DraftsSidebar
                        drafts={modal.drafts() ?? []}
                        draftsLoading={modal.draftsLoading()}
                        publishedPosters={modal.visiblePublishedPosters()}
                        publishedLoading={modal.publishedLoading()}
                        selectedDraftId={modal.selectedDraftId()}
                        onSelectDraft={modal.handleSelectDraft}
                        onSelectPublished={modal.handleSelectPublished}
                        onDeleteDraft={modal.handleDeleteDraft}
                        onRetryDraft={modal.handleRetryDraft}
                        onDeletePublished={modal.handleDeletePublished}
                        onNewUpload={modal.handleNewUpload}
                        isNewUpload={modal.viewMode() === 'new'}
                        draftsExpanded={modal.draftsExpanded}
                        publishedExpanded={modal.publishedExpanded}
                        onDraftsExpandedChange={modal.setDraftsExpanded}
                        onPublishedExpandedChange={modal.setPublishedExpanded}
                      />
                    </div>
                  </Show>

                  <Show when={modal.showContent()}>
                    <div class="flex-1 overflow-hidden min-w-0">
                      <UploadFlow
                        step={modal.step()}
                        state={modal.state()}
                        onUpdate={modal.handleUpdate}
                        onNext={modal.handleNext}
                        onBack={modal.handleBack}
                        onClose={modal.handleClose}
                        onCancelUpload={modal.handleUploadCancel}
                        onAddMedia={modal.handleFilesAdded}
                        onSetPrimaryMedia={modal.handleSetPrimaryMedia}
                        onRemoveMedia={modal.handleRemoveMedia}
                        onMoveMedia={modal.handleMoveMedia}
                        onSkipCrop={modal.handleSkipCrop}
                        onChangeImage={modal.handleChangeImage}
                        onEditImage={modal.handleEditImage}
                        onDraftSaved={modal.handleDraftSaved}
                        onDraftRemoved={modal.handleDraftRemoved}
                        onViewPoster={modal.handleViewPoster}
                        onProcess={modal.handleProcess}
                        onPersistDraftMedia={modal.handlePersistDraftMedia}
                        onRetryDraft={() => {
                          const id = modal.state().draftId;
                          if (id) void modal.handleRetryDraft(id);
                        }}
                        draftId={modal.state().draftId}
                      />
                    </div>
                  </Show>

                  <Show when={!modal.showContent() && !modal.isMobile()}>
                    <UploadModalEmptyState onNewUpload={modal.handleNewUpload} />
                  </Show>
                </div>
              </Suspense>
            </Show>
          </ModalShell>
        </>
      </Show>

      <Show when={modal.previewEvent()}>
        <Suspense
          fallback={(
            <div class="fixed inset-0 flex items-center justify-center bg-black/70">
              <Spinner size="md" />
            </div>
          )}
        >
          <EventExpansion
            event={modal.previewEvent()!}
            onClose={modal.handlePreviewClose}
            detail={null}
            onPublishSuccess={modal.handlePublishSuccess}
          />
        </Suspense>
      </Show>
    </>
  );
}

export default UploadModal;
