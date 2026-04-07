import { Show, createSignal } from 'solid-js';
import { useNavigate } from '@solidjs/router';
import { Header, Footer } from '@/components/layout';
import AuthGuard from '@/components/publish/AuthGuard';
import DropZone from '@/components/publish/DropZone';
import MediaThumbnailGallery from '@/components/publish/MediaThumbnailGallery';
import CropDialog from '@/components/publish/CropDialog';
import CreateDraftForm from '@/components/publish/CreateDraftForm';
import CreateDraftFooter from '@/components/publish/CreateDraftFooter';
import { useCreateDraftState } from './useCreateDraftState';

/**
 * "Create draft" page (Phase 3 of "remove enrichment pipeline").
 *
 * Replaces the legacy ``UploadFlowPage`` (vision-driven flow). Users now
 * fill in the full event JSON by hand, save the draft (autosave + explicit
 * Save Draft button), and click Publish to run the synchronous PublishService
 * (text moderation + NSFW image check + dedupe + insert) on the backend.
 */
function CreateDraftPage() {
  const navigate = useNavigate();
  const flow = useCreateDraftState();

  const [cropMediaId, setCropMediaId] = createSignal<string | null>(null);
  const [showCropDialog, setShowCropDialog] = createSignal(false);

  const cropImageUrl = () => {
    const id = cropMediaId();
    if (!id) return '';
    const media = flow.mediaState().media.find((m) => m.id === id);
    return media?.previewUrl ?? '';
  };

  const handleCropRequest = (mediaId: string) => {
    setCropMediaId(mediaId);
    setShowCropDialog(true);
  };

  const handleCropApplied = (blob: Blob) => {
    const id = cropMediaId();
    if (!id) return;
    const oldItem = flow.mediaState().media.find((m) => m.id === id);
    const file = new File([blob], oldItem?.file?.name ?? 'crop.jpg', { type: blob.type });
    flow.handleReplaceMedia(id, file);
  };

  return (
    <AuthGuard>
      <Header
        backLabel="Back to drafts"
        onBack={() => void navigate('/publish')}
      />

      <div class="page-content-shell" style="display: flex; flex-direction: column;">
        <main class="flex-1 flex flex-col max-w-7xl mx-auto w-full">
          <div class="flex flex-col gap-1 px-12 max-md:px-4 pt-6 pb-1">
            <h1 class="text-[28px] font-extrabold tracking-[-0.02em] text-[#1F1814] font-sans">
              Create draft
            </h1>
            <p class="text-[13px] leading-[140%] text-[#857A70] font-mono">
              Fill in the event details and upload at least one poster image.
            </p>
          </div>

          <Show when={flow.flowState().rejection}>
            <div class="mx-12 max-md:mx-4 my-3 rounded-lg border border-[var(--color-accent-red)] bg-[#FFF5F5] p-3 font-mono text-[12px] text-[#5A1F1F]">
              Publish was rejected ({flow.flowState().rejection?.reason}).
              <Show when={flow.flowState().rejection?.explanation}>
                <div class="mt-1 text-[#5A1F1F]">
                  {flow.flowState().rejection?.explanation}
                </div>
              </Show>
            </div>
          </Show>

          <div class="flex-1 flex max-md:flex-col gap-8 px-12 max-md:px-4 pt-4 pb-8">
            <div class="flex-1 flex flex-col gap-5">
              <span class="font-mono text-[11px] font-semibold uppercase tracking-[0.05em] leading-[14px] text-[var(--color-action-primary)]">
                Media
              </span>

              <DropZone
                onAddFiles={flow.handleFilesAdded}
                hasMedia={flow.mediaState().media.length > 0}
              />

              <MediaThumbnailGallery
                media={flow.mediaState().media}
                onSetPrimary={flow.handleSetPrimary}
                onRemove={flow.handleRemoveMedia}
                onAddFiles={flow.handleFilesAdded}
                onReplace={flow.handleReplaceMedia}
                onCrop={handleCropRequest}
              />
            </div>

            <div class="flex-1 flex flex-col gap-6">
              <span class="font-mono text-[11px] font-semibold uppercase tracking-[0.05em] leading-[14px] text-[var(--color-action-primary)]">
                Event details
              </span>
              <CreateDraftForm data={flow.eventData} onUpdate={flow.updateEventData} />
            </div>
          </div>
        </main>

        <CreateDraftFooter
          onCancel={flow.handleCancel}
          onSaveDraft={() => void flow.saveDraft({ force: true })}
          onPublish={() => void flow.handlePublish()}
          publishDisabled={!flow.canPublish()}
          publishing={flow.flowState().publishing}
          saving={flow.saving()}
          hasDraftChanges={flow.hasDraftChanges()}
          hasLastSaved={Boolean(flow.formatLastSaved())}
          formatLastSaved={flow.formatLastSaved}
        />

        <CropDialog
          open={showCropDialog()}
          onOpenChange={setShowCropDialog}
          imageUrl={cropImageUrl()}
          onCropApplied={handleCropApplied}
        />

        <Footer />
      </div>
    </AuthGuard>
  );
}

export default CreateDraftPage;
