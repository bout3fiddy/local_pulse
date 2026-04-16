import { Show, type Accessor } from 'solid-js';
import ContentEditableField from '@/components/editors/ContentEditableField';
import TodayBadge from '@/design-system/primitives/TodayBadge';
import { renderInlineMarkdown } from '../richText';

interface EventPageDescriptionFieldProps {
  isEditing: Accessor<boolean>;
  isToday: Accessor<boolean>;
  aboutParagraphs: Accessor<string[]>;
  descriptionEditorValue: Accessor<string>;
  onInput: (text: string) => void;
  onCommit: (text: string) => void;
}

export default function EventPageDescriptionField(
  props: EventPageDescriptionFieldProps,
) {
  return (
    <Show
      when={props.isEditing()}
      fallback={
        <Show when={props.aboutParagraphs().length > 0 || props.isToday()}>
          <p class="event-page-description">
            <Show when={props.isToday()}>
              <TodayBadge />
            </Show>
            <Show when={props.aboutParagraphs().length > 0}>
              <span
                innerHTML={renderInlineMarkdown(props.aboutParagraphs()[0])}
              />
            </Show>
          </p>
        </Show>
      }
    >
      <ContentEditableField
        ref={(el) => {
          el.innerText = props.descriptionEditorValue();
        }}
        class="event-page-description event-page-editable"
        placeholder="Add event description..."
        escapeReverts
        onInput={props.onInput}
        onCommit={(text) => props.onCommit(text.trim())}
      />
    </Show>
  );
}
