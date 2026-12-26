import { Show, type Accessor, type Resource } from 'solid-js';
import type { EventDetail } from '@localpulse/api-contracts';
import type { EventDraftViews } from '../useEventDraftViews';
import { InfoSkeleton } from '../EventPageEmpty';
import EventPageDateRow from './EventPageDateRow';
import EventPageStatusFlagsRow from './EventPageStatusFlagsRow';
import EventPageTitleField from './EventPageTitleField';
import EventPageVenueRow from './EventPageVenueRow';
import EventPageEventTypeField from './EventPageEventTypeField';
import EventPageTagsField from './EventPageTagsField';
import EventPageDescriptionField from './EventPageDescriptionField';
import EventPagePricingField from './EventPagePricingField';
import EventPageActionsRow from './EventPageActionsRow';

interface EventPageInfoPanelProps {
  detail: Resource<EventDetail | null>;
  detailValue: Accessor<EventDetail | null>;
  views: EventDraftViews;
  isToday: Accessor<boolean>;
  onOpenCalendar: () => void;
  onShare: () => void;
}

export default function EventPageInfoPanel(props: EventPageInfoPanelProps) {
  const { views } = props;

  return (
    <div class="event-page-info">
      <Show when={props.detail()} fallback={<InfoSkeleton />}>
        <EventPageDateRow
          datetime={views.datetime}
          datetimes={views.datetimes}
          effectiveRanges={views.effectiveRanges}
          onOpenCalendar={props.onOpenCalendar}
        />

        <EventPageStatusFlagsRow
          detail={props.detailValue}
          hasStatusFlags={views.hasStatusFlags}
        />

        <EventPageTitleField title={views.title} />

        <EventPageVenueRow
          venueName={views.venueName}
          venueCity={views.venueCity}
          venueMapsUrl={views.venueMapsUrl}
        />

        <EventPageEventTypeField currentEventType={views.currentEventType} />

        <EventPageTagsField tags={views.tags} />

        <EventPageDescriptionField
          isToday={props.isToday}
          aboutParagraphs={views.aboutParagraphs}
        />

        <EventPagePricingField pricingLabel={views.pricingLabel} />

        <EventPageActionsRow
          ticketingUrl={views.ticketingUrl}
          onShare={props.onShare}
        />
      </Show>
    </div>
  );
}
