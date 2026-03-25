import { createSignal } from 'solid-js';
import { useNavigate } from '@solidjs/router';
import { Header, Footer } from '@/components/layout';
import AuthGuard from '@/components/publish/AuthGuard';
import DropZone from '@/components/publish/DropZone';
import MediaThumbnailGallery from '@/components/publish/MediaThumbnailGallery';
import EventDetailsForm from '@/components/publish/EventDetailsForm';
import UploadFlowFooter from '@/components/publish/UploadFlowFooter';
import CropDialog from '@/components/publish/CropDialog';
import { ErrorMessage } from '@/components/ui';
import { useUploadFlowState } from './useUploadFlowState';

function UploadFlowPage() {
  const navigate = useNavigate();
  const flow = useUploadFlowState();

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
    flow.updateField('croppedBlob', blob);
    const id = cropMediaId();
    if (id) {
      const oldItem = flow.mediaState().media.find((m) => m.id === id);
      if (oldItem?.previewUrl?.startsWith('blob:')) {
        URL.revokeObjectURL(oldItem.previewUrl);
      }
      const croppedUrl = URL.createObjectURL(blob);
      const updated = flow.mediaState().media.map((m) =>
        m.id === id ? { ...m, previewUrl: croppedUrl } : m
      );
      flow.updateField('media', updated);
    }
  };

  return (
    <AuthGuard>
      <Header
        backLabel="Back to posters"
        onBack={() => void navigate('/publish')}
      />

      <div style="background-color: var(--color-bg-secondary); min-height: calc(100vh - 64px); display: flex; flex-direction: column;">
      <main class="flex-1 flex flex-col max-w-7xl mx-auto w-full">
        <div class="flex flex-col gap-1 px-12 max-md:px-4 pt-6 pb-1">
          <h1 class="text-[28px] font-extrabold tracking-[-0.02em] text-[#1F1814] font-sans">
            New Upload
          </h1>
          <p class="text-[13px] leading-[140%] text-[#857A70] font-mono">
            Select your poster media and add event details
          </p>
        </div>

        <div class="flex-1 flex max-md:flex-col gap-8 px-12 max-md:px-4 pt-4 pb-8">
          <div class="flex-1 flex flex-col gap-5">
            <span class="font-mono text-[11px] font-semibold uppercase tracking-[0.05em] leading-[14px] text-[var(--color-action-primary)]">
              Select Media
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

            <ErrorMessage message={flow.flowState().error} />
          </div>

          <div class="flex-1 flex flex-col gap-6">
            <span class="font-mono text-[11px] font-semibold uppercase tracking-[0.05em] leading-[14px] text-[var(--color-action-primary)]">
              Event Details
            </span>

            <EventDetailsForm
              locationHint={flow.formState().locationHint}
              extraContext={flow.formState().extraContext}
              urls={flow.formState().urls}
              ticketUrl={flow.formState().ticketUrl}
              onLocationChange={flow.updateLocation}
              onExtraContextChange={(v) => flow.updateField('extraContext', v)}
              onAddUrl={flow.addUrl}
              onRemoveUrl={flow.removeUrl}
              onTicketUrlChange={(v) => flow.updateField('ticketUrl', v)}
            />
          </div>
        </div>
      </main>

      <UploadFlowFooter
        onCancel={flow.handleCancel}
        onProcess={() => void flow.handleProcess()}
        processDisabled={flow.mediaState().media.length === 0 || flow.flowState().uploading}
        saving={flow.draftState.saving()}
        hasDraftChanges={flow.draftState.hasDraftChanges()}
        hasLastSaved={flow.draftState.hasLastSaved()}
        formatLastSaved={flow.draftState.formatLastSaved}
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

export default UploadFlowPage;
