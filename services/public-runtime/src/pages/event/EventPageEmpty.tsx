import { Show } from 'solid-js';
import CompassIcon from '@/components/ui/CompassIcon';

interface EventPageEmptyProps {
  errorMessage: string | null;
  onRetry: () => void;
  onBack: () => void;
}

export default function EventPageEmpty(props: EventPageEmptyProps) {
  return (
    <div class="event-page-empty">
      <div class="event-page-empty-icon">
        <CompassIcon />
      </div>
      <h1 class="event-page-empty-heading">
        {props.errorMessage ? 'Something went wrong' : 'Event not found'}
      </h1>
      <p class="event-page-empty-body">
        {props.errorMessage
          ? "We couldn't load this event."
          : 'This event may have been removed, renamed, or the link you followed might be outdated.'}
      </p>
      <div class="event-page-empty-actions">
        <Show when={props.errorMessage}>
          <button
            type="button"
            class="event-page-empty-cta event-page-empty-cta--secondary"
            onClick={props.onRetry}
          >
            Try again
          </button>
        </Show>
        <button
          type="button"
          class="event-page-empty-cta"
          onClick={props.onBack}
        >
          Back to events
        </button>
      </div>
    </div>
  );
}
