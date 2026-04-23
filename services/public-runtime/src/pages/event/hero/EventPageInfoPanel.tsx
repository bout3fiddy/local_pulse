import { Show, type Accessor, type Resource } from 'solid-js';
import type { EventDateRange, EventDetail } from '@localpulse/api-contracts';
import { editorValueToPricing } from '@/components/editors/PricingEditor';
import type { PricingPayload } from '@/utils/pricing';
import type { EventPageEditSession } from '../useEditSession';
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
import EventPageTicketingInput from './EventPageTicketingInput';
import EventPageActionsRow from './EventPageActionsRow';

interface EventPageInfoPanelProps {
  detail: Resource<EventDetail | null>;
  detailValue: Accessor<EventDetail | null>;
  editSession: EventPageEditSession;
  canEdit: Accessor<boolean>;
  views: EventDraftViews;
  isToday: Accessor<boolean>;
  ticketingDraftValue: Accessor<string>;
  onOpenCalendar: () => void;
  onShare: () => void;
  onEnterEdit: () => void;
  onSave: () => void;
  onCancel: () => void;
}

export default function EventPageInfoPanel(props: EventPageInfoPanelProps) {
  const { editSession, views } = props;

  return (
    <div class="event-page-info">
      <Show when={props.detail()} fallback={<InfoSkeleton />}>
        <EventPageDateRow
          isEditing={editSession.isEditing}
          datetime={views.datetime}
          datetimes={views.datetimes}
          effectiveDatetime={views.effectiveDatetime}
          effectiveDatetimes={views.effectiveDatetimes}
          effectiveRanges={views.effectiveRanges}
          onOpenCalendar={props.onOpenCalendar}
          onChangeRanges={(ranges: EventDateRange[]) =>
            editSession.updateDraft('event_datetime_ranges', ranges)
          }
        />

        <EventPageStatusFlagsRow
          detail={props.detailValue}
          hasStatusFlags={views.hasStatusFlags}
          editSession={editSession}
        />

        <EventPageTitleField
          title={views.title}
          isEditing={editSession.isEditing}
          onCommit={(t) => editSession.updateDraft('title', t)}
        />

        <EventPageVenueRow
          isEditing={editSession.isEditing}
          venueName={views.venueName}
          venueCity={views.venueCity}
          venueMapsUrl={views.venueMapsUrl}
          onVenueNameChange={(v) => editSession.updateDraft('venue_name', v)}
          onVenueCityChange={(v) => editSession.updateDraft('venue_city', v)}
        />

        <EventPageEventTypeField
          isEditing={editSession.isEditing}
          currentEventType={views.currentEventType}
          onChange={(v) => editSession.updateDraft('event_type', v)}
        />

        <EventPageTagsField
          isEditing={editSession.isEditing}
          tags={views.tags}
          editableTags={views.editableTags}
          onChange={(t) => editSession.updateDraft('tags', t)}
        />

        <EventPageDescriptionField
          isEditing={editSession.isEditing}
          isToday={props.isToday}
          aboutParagraphs={views.aboutParagraphs}
          descriptionEditorValue={views.descriptionEditorValue}
          onInput={(t) => editSession.updateDraft('description', t)}
          onCommit={(t) => editSession.updateDraft('description', t)}
        />

        <EventPagePricingField
          isEditing={editSession.isEditing}
          pricingLabel={views.pricingLabel}
          pricingDraft={views.pricingDraft as Accessor<PricingPayload>}
          onUpdate={(p) => editSession.updateDraft('pricing', editorValueToPricing(p))}
        />

        <EventPageTicketingInput
          isEditing={editSession.isEditing}
          value={props.ticketingDraftValue}
          onChange={(v) => editSession.updateDraft('ticketing_url', v)}
        />

        <EventPageActionsRow
          isEditing={editSession.isEditing}
          canEdit={props.canEdit}
          ticketingUrl={views.ticketingUrl}
          detail={props.detailValue}
          editSession={editSession}
          onShare={props.onShare}
          onEnterEdit={props.onEnterEdit}
          onSave={props.onSave}
          onCancel={props.onCancel}
        />
      </Show>
    </div>
  );
}
