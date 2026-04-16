import { Show, type Accessor } from 'solid-js';

interface EventPageTicketingInputProps {
  isEditing: Accessor<boolean>;
  value: Accessor<string>;
  onChange: (value: string) => void;
}

export default function EventPageTicketingInput(
  props: EventPageTicketingInputProps,
) {
  return (
    <Show when={props.isEditing()}>
      <input
        type="url"
        class="event-page-ticketing-underline"
        placeholder="Ticketing URL (e.g. eventbrite.com)"
        value={props.value()}
        onInput={(e) => props.onChange(e.currentTarget.value)}
      />
    </Show>
  );
}
