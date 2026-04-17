import { Show, type Accessor, type Resource } from 'solid-js';
import type { EventDetail, PosterMedia } from '@localpulse/api-contracts';
import type { UploadMediaItem } from '@/components/UploadModal/types';
import type { MediaItem } from '@/components/MediaEditModal/useMediaEditState';
import type { EventPageEditSession } from '../useEditSession';
import type { EventDraftViews } from '../useEventDraftViews';
import EventPagePosterPanel from './EventPagePosterPanel';
import EventPageInfoPanel from './EventPageInfoPanel';

interface EventPageHeroProps {
  detail: Resource<EventDetail | null>;
  detailValue: Accessor<EventDetail | null>;
  editSession: EventPageEditSession;
  canEdit: Accessor<boolean>;
  views: EventDraftViews;
  isToday: Accessor<boolean>;
  ticketingDraftValue: Accessor<string>;
  editPrimaryMedia: Accessor<MediaItem | null>;
  inlineMediaItems: Accessor<UploadMediaItem[]>;
  posterMedia: Accessor<PosterMedia[]>;
  onLightboxOpen: (src: string) => void;
  onAddFiles: (files: File[]) => void;
  onSetPrimary: (id: string) => void;
  onRemoveItem: (id: string) => void;
  onReplaceItem: (id: string, file: File) => void;
  onOpenCalendar: () => void;
  onShare: () => void;
  onEnterEdit: () => void;
  onSave: () => void;
  onCancel: () => void;
}

export default function EventPageHero(props: EventPageHeroProps) {
  return (
    <Show when={props.detail() || props.detail.loading}>
      <div class="event-page-hero">
        <div class="event-page-bound event-page-hero-inner">
          <EventPagePosterPanel
            detail={props.detail}
            isEditing={props.editSession.isEditing}
            title={props.views.title}
            posterUrl={props.views.posterUrl}
            posterMedia={props.posterMedia}
            editPrimaryMedia={props.editPrimaryMedia}
            inlineMediaItems={props.inlineMediaItems}
            onLightboxOpen={props.onLightboxOpen}
            onAddFiles={props.onAddFiles}
            onSetPrimary={props.onSetPrimary}
            onRemoveItem={props.onRemoveItem}
            onReplaceItem={props.onReplaceItem}
          />
          <EventPageInfoPanel
            detail={props.detail}
            detailValue={props.detailValue}
            editSession={props.editSession}
            canEdit={props.canEdit}
            views={props.views}
            isToday={props.isToday}
            ticketingDraftValue={props.ticketingDraftValue}
            onOpenCalendar={props.onOpenCalendar}
            onShare={props.onShare}
            onEnterEdit={props.onEnterEdit}
            onSave={props.onSave}
            onCancel={props.onCancel}
          />
        </div>
      </div>
    </Show>
  );
}
