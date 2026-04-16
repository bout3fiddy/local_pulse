import { Show, type Accessor } from 'solid-js';
import type { EventDetail, EventSummary } from '@/types/event';
import type { CropData } from '@/components/UploadModal/types';
import CalendarModal from '@/components/CalendarModal';
import CropDialog from '@/components/publish/CropDialog';
import MediaLightbox from '@/components/ui/MediaLightbox';
import EventPagePreviewBar from './EventPagePreviewBar';

interface EventPageModalsProps {
  eventSummary: Accessor<EventSummary | null>;
  detail: Accessor<EventDetail | null>;
  title: Accessor<string>;
  showCalendar: Accessor<boolean>;
  setShowCalendar: (v: boolean) => void;
  crop: {
    showCropDialog: Accessor<boolean>;
    setShowCropDialog: (v: boolean) => void;
    pendingCropUrl: Accessor<string>;
    handleCropApplied: (data: CropData) => void;
  };
  lightbox: {
    lightboxSrc: Accessor<string | null>;
    lightboxClosing: Accessor<boolean>;
    closeLightbox: () => void;
  };
  previewMode: Accessor<boolean>;
  previewPosterId: Accessor<string | null>;
  onPreviewBack: () => void;
  onPublishComplete: () => void;
}

/**
 * Grab-bag of EventPage's modal/overlay children. They are not semantically
 * cohesive — each is gated on its own signal — but collecting them here
 * keeps the page shell readable. Any genuinely unrelated modal belongs
 * outside this component.
 */
export default function EventPageModals(props: EventPageModalsProps) {
  return (
    <>
      <Show when={props.eventSummary()}>
        <CalendarModal
          open={props.showCalendar()}
          onOpenChange={props.setShowCalendar}
          event={props.eventSummary()!}
          detail={props.detail()}
        />
      </Show>

      <CropDialog
        open={props.crop.showCropDialog()}
        onOpenChange={props.crop.setShowCropDialog}
        imageUrl={props.crop.pendingCropUrl()}
        onCropApplied={props.crop.handleCropApplied}
      />

      <MediaLightbox
        src={props.lightbox.lightboxSrc() ?? null}
        alt={props.title()}
        closing={props.lightbox.lightboxClosing()}
        onClose={props.lightbox.closeLightbox}
      />

      <Show when={props.previewMode() && props.previewPosterId()}>
        <EventPagePreviewBar
          posterId={props.previewPosterId()!}
          onBack={props.onPreviewBack}
          onPublishComplete={props.onPublishComplete}
        />
      </Show>
    </>
  );
}
