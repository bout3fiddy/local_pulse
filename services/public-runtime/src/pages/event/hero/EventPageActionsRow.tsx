import { Show, type Accessor } from 'solid-js';
import type { EventDetail } from '@/types/event';
import LikeButton from '@/components/LikeButton';
import ShareIcon from '@/components/icons/ShareIcon';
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
          <svg
            viewBox="0 0 24 24"
            fill="none"
            stroke="currentColor"
            stroke-width="1.5"
            stroke-linecap="round"
            stroke-linejoin="round"
          >
            <path d="M16.5 6v.75m0 3v.75m0 3v.75m0 3V18m-9-5.25h5.25M7.5 15h3M3.375 5.25c-.621 0-1.125.504-1.125 1.125v3.026a2.999 2.999 0 010 5.198v3.026c0 .621.504 1.125 1.125 1.125h17.25c.621 0 1.125-.504 1.125-1.125v-3.026a2.999 2.999 0 010-5.198V6.375c0-.621-.504-1.125-1.125-1.125H3.375z" />
          </svg>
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
            <svg
              viewBox="0 0 24 24"
              fill="none"
              stroke="currentColor"
              stroke-width="1.5"
              stroke-linecap="round"
              stroke-linejoin="round"
            >
              <path d="m16.862 4.487 1.687-1.688a1.875 1.875 0 112.652 2.652L10.582 16.07a4.5 4.5 0 01-1.897 1.13L6 18l.8-2.685a4.5 4.5 0 011.13-1.897l8.932-8.931z" />
              <path d="M19.5 7.125 16.862 4.487" />
            </svg>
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
