import { Show, type Accessor } from 'solid-js';
import ShareIcon from '@/components/icons/ShareIcon';
import { TicketIcon } from '@/components/icons';

interface EventPageActionsRowProps {
  ticketingUrl: Accessor<string | null>;
  onShare: () => void;
}

export default function EventPageActionsRow(props: EventPageActionsRowProps) {
  return (
    <div class="event-page-actions">
      <Show when={props.ticketingUrl()}>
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
      <button
        type="button"
        class="event-page-btn-secondary"
        onClick={props.onShare}
      >
        <ShareIcon />
        <span>Share</span>
      </button>
    </div>
  );
}
