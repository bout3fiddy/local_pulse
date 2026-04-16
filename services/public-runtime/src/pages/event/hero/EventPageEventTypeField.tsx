import { Show, type Accessor } from 'solid-js';
import { formatEventType } from '@/utils/event';

interface EventPageEventTypeFieldProps {
  isEditing: Accessor<boolean>;
  currentEventType: Accessor<string | null>;
  onChange: (value: string | null) => void;
}

export default function EventPageEventTypeField(
  props: EventPageEventTypeFieldProps,
) {
  return (
    <Show when={props.currentEventType() || props.isEditing()}>
      <Show
        when={props.isEditing()}
        fallback={
          <p class="event-page-event-type">
            {formatEventType(props.currentEventType())}
          </p>
        }
      >
        <input
          ref={(el) => {
            el.value = props.currentEventType() ?? '';
          }}
          type="text"
          class="event-page-event-type-input"
          style={{
            width: `${Math.max((props.currentEventType()?.length ?? 10) + 2, 10)}ch`,
          }}
          placeholder="Event type"
          onInput={(e) => props.onChange(e.currentTarget.value || null)}
        />
      </Show>
    </Show>
  );
}
