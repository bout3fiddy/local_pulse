import { Show, type Accessor } from 'solid-js';
import type { EventDetail } from '@localpulse/api-contracts';
import { renderInlineMarkdown } from '../richText';

interface EventPageProgramSectionProps {
  detail: Accessor<EventDetail | null>;
  venueName: Accessor<string | null>;
}

export default function EventPageProgramSection(
  props: EventPageProgramSectionProps,
) {
  const shouldShow = () => {
    const d = props.detail();
    return !!d?.event.lineup_text || (d?.event.performers?.length ?? 0) > 0;
  };

  const viewText = () => {
    const d = props.detail();
    return (
      d?.event.lineup_text ??
      `Featuring ${(d?.event.performers ?? []).join(', ')}${
        props.venueName() ? ` at ${props.venueName()}.` : '.'
      }`
    );
  };

  return (
    <Show when={shouldShow()}>
      <div class="event-page-section">
        <span class="event-page-section-label">Program</span>
        <div class="event-page-section-body">
          <p innerHTML={renderInlineMarkdown(viewText())} />
        </div>
      </div>
    </Show>
  );
}
