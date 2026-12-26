import { Show, type Accessor, type Resource } from 'solid-js';
import type { EventDetail, PosterMedia } from '@localpulse/api-contracts';
import type { EventDraftViews } from '../useEventDraftViews';
import EventPagePosterPanel from './EventPagePosterPanel';
import EventPageInfoPanel from './EventPageInfoPanel';

interface EventPageHeroProps {
  detail: Resource<EventDetail | null>;
  detailValue: Accessor<EventDetail | null>;
  views: EventDraftViews;
  isToday: Accessor<boolean>;
  posterMedia: Accessor<PosterMedia[]>;
  onLightboxOpen: (src: string) => void;
  onOpenCalendar: () => void;
  onShare: () => void;
}

export default function EventPageHero(props: EventPageHeroProps) {
  return (
    <Show when={props.detail() || props.detail.loading}>
      <div class="event-page-hero">
        <div class="event-page-bound event-page-hero-inner">
          <EventPagePosterPanel
            detail={props.detail}
            title={props.views.title}
            posterUrl={props.views.posterUrl}
            posterMedia={props.posterMedia}
            onLightboxOpen={props.onLightboxOpen}
          />
          <EventPageInfoPanel
            detail={props.detail}
            detailValue={props.detailValue}
            views={props.views}
            isToday={props.isToday}
            onOpenCalendar={props.onOpenCalendar}
            onShare={props.onShare}
          />
        </div>
      </div>
    </Show>
  );
}
