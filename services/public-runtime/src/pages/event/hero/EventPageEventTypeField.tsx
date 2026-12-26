import { Show, type Accessor } from 'solid-js';
import { formatEventType } from '@/utils/event';

interface EventPageEventTypeFieldProps {
  currentEventType: Accessor<string | null>;
}

export default function EventPageEventTypeField(
  props: EventPageEventTypeFieldProps,
) {
  return (
    <Show when={props.currentEventType()}>
      <p class="event-page-event-type">
        {formatEventType(props.currentEventType())}
      </p>
    </Show>
  );
}
