import { For, Show, type Accessor } from 'solid-js';

interface EventPageTagsFieldProps {
  tags: Accessor<string[]>;
}

export default function EventPageTagsField(props: EventPageTagsFieldProps) {
  return (
    <Show when={props.tags().length > 0}>
      <div class="event-page-tags">
        <For each={props.tags()}>
          {(tag) => <span class="event-page-tag">{tag}</span>}
        </For>
      </div>
    </Show>
  );
}
