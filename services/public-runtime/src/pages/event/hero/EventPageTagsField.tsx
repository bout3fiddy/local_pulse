import { For, Show, type Accessor } from 'solid-js';
import TagEditor from '@/components/editors/TagEditor';

interface EventPageTagsFieldProps {
  isEditing: Accessor<boolean>;
  tags: Accessor<string[]>;
  editableTags: Accessor<string[]>;
  onChange: (tags: string[]) => void;
}

export default function EventPageTagsField(props: EventPageTagsFieldProps) {
  return (
    <Show when={props.tags().length > 0 || props.isEditing()}>
      <div class="event-page-tags">
        <Show
          when={props.isEditing()}
          fallback={
            <For each={props.tags()}>
              {(tag) => <span class="event-page-tag">{tag}</span>}
            </For>
          }
        >
          <TagEditor
            tags={props.editableTags}
            onAdd={(tag) => props.onChange([...props.editableTags(), tag])}
            onRemove={(tag) =>
              props.onChange(props.editableTags().filter((t) => t !== tag))
            }
          />
        </Show>
      </div>
    </Show>
  );
}
