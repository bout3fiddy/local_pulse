import { Show, type Accessor } from 'solid-js';
import TodayBadge from '@/design-system/primitives/TodayBadge';
import { renderInlineMarkdown } from '../richText';

interface EventPageDescriptionFieldProps {
  isToday: Accessor<boolean>;
  aboutParagraphs: Accessor<string[]>;
}

export default function EventPageDescriptionField(
  props: EventPageDescriptionFieldProps,
) {
  return (
    <Show when={props.aboutParagraphs().length > 0 || props.isToday()}>
      <p class="event-page-description">
        <Show when={props.isToday()}>
          <TodayBadge />
        </Show>
        <Show when={props.aboutParagraphs().length > 0}>
          <span innerHTML={renderInlineMarkdown(props.aboutParagraphs()[0])} />
        </Show>
      </p>
    </Show>
  );
}
