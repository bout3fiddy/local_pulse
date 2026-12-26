import { Show, type Accessor } from 'solid-js';
import type { EventDetail, EventSummary } from '@localpulse/api-contracts';
import CalendarModal from '@/components/CalendarModal';
import MediaLightbox from '@/components/ui/MediaLightbox';
import type { useLightbox } from '@/hooks/useLightbox';

interface EventPageModalsProps {
  eventSummary: Accessor<EventSummary | null>;
  detail: Accessor<EventDetail | null>;
  title: Accessor<string>;
  showCalendar: Accessor<boolean>;
  setShowCalendar: (v: boolean) => void;
  lightbox: ReturnType<typeof useLightbox>;
}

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

      <MediaLightbox
        src={props.lightbox.lightboxSrc() ?? null}
        alt={props.title()}
        closing={props.lightbox.lightboxClosing()}
        onClose={props.lightbox.closeLightbox}
      />
    </>
  );
}
