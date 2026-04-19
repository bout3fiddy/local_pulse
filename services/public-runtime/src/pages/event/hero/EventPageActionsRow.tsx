import { Show, type Accessor } from 'solid-js';
import type { EventDetail } from '@localpulse/api-contracts';
import LikeButton from '@/components/LikeButton';
import ShareIcon from '@/components/icons/ShareIcon';
import { EditIcon, TicketIcon } from '@/components/icons';
import EditActionBar from '@/components/publish/EditActionBar';
import type { EventPageEditSession } from '../useEditSession';

interface EventPageActionsRowProps {
  isEditing: Accessor<boolean>;
  canEdit: Accessor<boolean>;
  ticketingUrl: Accessor<string | null>;
  detail: Accessor<EventDetail | null>;
  editSession: EventPageEditSession;
  onShare: () => void;
  onEnterEdit: () => void;
  onSave: () => void;
  onCancel: () => void;
}

export default function EventPageActionsRow(props: EventPageActionsRowProps) {
  return (
    <div class="event-page-actions">
      <Show when={!props.isEditing() && props.ticketingUrl()}>
        <a
          class="event-page-btn-primary"
          href={props.ticketingUrl()!}
          target="_blank"
          rel="noopener noreferrer"
        >
          <TicketIcon />
          Score Tickets
        </a>
      </Show>
      <Show when={!props.isEditing()}>
        <Show when={props.detail()}>
          <LikeButton
            posterId={props.detail()!.poster.poster_id}
            class="event-page-btn-secondary"
          />
        </Show>
        <button
          type="button"
          class="event-page-btn-secondary"
          onClick={props.onShare}
        >
          <ShareIcon />
          <span>Share</span>
        </button>
        <Show when={props.canEdit()}>
          <button
            type="button"
            class="event-page-btn-secondary"
            onClick={props.onEnterEdit}
          >
            <EditIcon />
            <span>Edit</span>
          </button>
        </Show>
      </Show>
      <Show when={props.isEditing()}>
        <EditActionBar
          primaryLabel="Save"
          pendingLabel="Saving..."
          pending={props.editSession.status() === 'saving'}
          disabled={!props.editSession.dirty()}
          onPrimary={props.onSave}
          onCancel={props.onCancel}
          errorMessage={props.editSession.errorMessage()}
        />
      </Show>
    </div>
  );
}
